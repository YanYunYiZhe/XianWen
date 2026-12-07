"""Web 路由：开始页、游戏页、结算页与结局页。

路由只调用核心公开接口，不直接构造或修改游戏状态。
新流程：start_new_game → prepare_turn → submit_choice → prepare_turn。
"""

import dataclasses
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import FormData

from xianwen.core import (
    BASE_LOCATIONS,
    ENDING_INITIATED,
    ENDING_MUNDANE,
    GameEndedError,
    InvalidSeedTurnError,
    SeedTurnResult,
    submit_choice,
)
from xianwen.core.state.game_state import GameState
from xianwen.plugins import (
    MapMoveError,
    MapMoveRequest,
    MapPanel,
    PersonActionRequest,
    PluginActionError,
    PluginPanelError,
    PluginUI,
    SeedPluginRegistry,
    execute_map_move,
    execute_person_action,
    read_map_panel,
    read_person_panel,
)
from xianwen.web.model import (
    describe_model_session,
    describe_model_status,
    normalize_client_id,
    prepare_web_turn,
    set_model_key,
    start_web_game,
    usage_snapshot,
)
from xianwen.web.panel import PanelViewError, build_panel_view
from xianwen.web.plugins import (
    collect_turn_seeds,
    compatible_ids,
    current_meta,
    effective_plugins,
    load_registry,
    locked_plugin_error,
    plugin_config_error,
    plugin_options,
    register_available_characters,
    visible_entries,
)
from xianwen.web.save import (
    PluginMeta,
    SaveFormatError,
    dump_save,
    load_save_document,
)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter()

_LOCATION_NAMES = {record.id: record.name for record in BASE_LOCATIONS}
_MAX_API_KEY_LENGTH = 4096

_ENDING_TEXTS = {
    ENDING_INITIATED: ("十年入门", "十年风雨，你终于摸到了道的门槛。"),
    ENDING_MUNDANE: ("十年碌碌", "十年过去，你仍是青石村口那个无名散修。"),
}

_PANEL_REASONS = {
    "not_enabled": "本局未启用该插件。",
    "missing": "插件目录缺失，已跳过。",
    "incompatible": "插件版本不兼容，已跳过。",
    "runtime_error": "插件运行时出错。",
}

_ACTION_STATUS = {
    "invalid_request": 400,
    "invalid_save": 400,
    "plugin_unavailable": 404,
    "invalid_panel": 404,
    "invalid_action": 404,
    "invalid_target": 404,
    "stale_version": 409,
    "condition_not_met": 409,
    "game_ended": 409,
    "action_failed": 503,
}

_MAP_ACTION_STATUS = {
    "stale_version": 409,
    "invalid_action": 404,
    "invalid_target": 404,
    "already_there": 409,
    "turn_pending": 409,
    "game_ended": 409,
    "map_unavailable": 503,
    "move_failed": 503,
}


@router.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    """渲染开始页；勾选项只作用于新游戏。"""
    return _render_start(request)


@router.post("/game/start", response_class=HTMLResponse)
async def start_game(
    request: Request,
    client_id: Annotated[str | None, Form()] = None,
    api_key: Annotated[str, Form()] = "",
) -> HTMLResponse:
    """创建新游戏并准备第一回合；开局勾选即本局锁定名单。"""
    form = await request.form()
    selected = _selected_plugins(form)
    key = api_key.strip()
    if len(key) > _MAX_API_KEY_LENGTH:
        return _render_start(
            request,
            error="API Key 过长，请重新填写。",
            selected=selected,
            status_code=400,
        )
    registry = load_registry(enabled=selected)
    plugins = _plugin_meta(registry)
    client = normalize_client_id(client_id) or ""
    state = register_available_characters(start_web_game(client, key or None), plugins)
    seeds = collect_turn_seeds(state, plugins)
    state = await run_in_threadpool(prepare_web_turn, state, seeds, client)
    usage = usage_snapshot(state, client)
    return _render_turn(
        request,
        state,
        plugins,
        fresh=True,
        client_id=client,
        usage=usage,
    )


@router.post("/game/choice", response_class=HTMLResponse)
def play_choice(
    request: Request,
    save: Annotated[str, Form()],
    event_id: Annotated[str, Form()],
    choice_id: Annotated[str, Form()],
    expected_version: Annotated[str, Form()],
    client_id: Annotated[str | None, Form()] = None,
) -> HTMLResponse:
    """提交玩家选择；非法输入失败关闭，不修改状态。"""
    try:
        loaded = load_save_document(save)
    except SaveFormatError:
        return _render_broken_save(request)
    state = loaded.state
    client = normalize_client_id(client_id) or ""

    try:
        version = int(expected_version)
    except ValueError:
        return _render_turn(
            request,
            state,
            loaded.plugins,
            error="该选项无效，请重新选择。",
            status_code=400,
            client_id=client,
            usage=loaded.usage,
        )

    seeds = collect_turn_seeds(state, loaded.plugins)
    locked_error = locked_plugin_error(state, loaded.plugins, seeds)
    if locked_error:
        return _render_turn(
            request,
            state,
            loaded.plugins,
            error=locked_error,
            status_code=409,
            client_id=client,
            usage=loaded.usage,
        )
    try:
        result = submit_choice(
            state,
            event_id,
            choice_id,
            version,
            seeds=seeds,
        )
    except (InvalidSeedTurnError, GameEndedError):
        return _render_turn(
            request,
            state,
            loaded.plugins,
            error="该选项无效，请重新选择。",
            status_code=400,
            client_id=client,
            usage=loaded.usage,
        )
    return _render_result(
        request,
        result,
        loaded.plugins,
        cultivation_change=result.state.player.cultivation - state.player.cultivation,
        usage=loaded.usage,
    )


@router.post("/game/next", response_class=HTMLResponse)
@router.post("/game/resume", response_class=HTMLResponse)
def next_turn(
    request: Request,
    save: Annotated[str, Form()],
    client_id: Annotated[str | None, Form()] = None,
) -> HTMLResponse:
    """进入下一回合；已有锁定事件时原样显示，不重抽。

    `/game/resume` 与 `/game/next` 共用同一逻辑：继续游戏时若存档停在结算
    之后（pending 为空），会先准备下一回合。
    """
    try:
        loaded = load_save_document(save)
    except SaveFormatError:
        return _render_broken_save(request)
    state = loaded.state
    client = normalize_client_id(client_id) or ""

    if state.ended:
        return _render_ending(request, state)

    usage = loaded.usage
    try:
        seeds = collect_turn_seeds(state, loaded.plugins)
        locked_error = locked_plugin_error(state, loaded.plugins, seeds)
        if locked_error:
            return _render_turn(
                request,
                state,
                loaded.plugins,
                error=locked_error,
                status_code=409,
                client_id=client,
                usage=usage,
            )
        state = register_available_characters(state, loaded.plugins)
        state = prepare_web_turn(state, seeds, client, usage=loaded.usage)
        usage = usage_snapshot(state, client, loaded.usage)
    except GameEndedError:
        return _render_ending(request, state)
    return _render_turn(request, state, loaded.plugins, client_id=client, usage=usage)


@router.post("/game/model/status")
def model_status(
    save: Annotated[str, Form()] = "",
    client_id: Annotated[str | None, Form()] = None,
) -> JSONResponse:
    """查询本局模型会话与用量；只返回安全投影，不建立会话。"""
    client = normalize_client_id(client_id)
    if client is None:
        return _model_error("invalid_request", "缺少合法的浏览器会话标识。")
    if not save:
        return _model_error("invalid_request", "缺少存档。")
    try:
        loaded = load_save_document(save)
    except SaveFormatError:
        return _model_error("invalid_save", "存档格式无效，请重新打开页面。")
    status = describe_model_status(loaded.state, client, loaded.usage)
    return JSONResponse({"ok": True, "status": dataclasses.asdict(status)})


@router.post("/game/model/key")
def model_key(
    save: Annotated[str, Form()] = "",
    client_id: Annotated[str | None, Form()] = None,
    api_key: Annotated[str, Form()] = "",
) -> JSONResponse:
    """为当前存档的槽建立或替换 Key；Key 只保存在进程内存。"""
    client = normalize_client_id(client_id)
    if client is None:
        return _model_error("invalid_request", "缺少合法的浏览器会话标识。")
    if not save:
        return _model_error("invalid_request", "缺少存档。")
    key = api_key.strip()
    if not key:
        return _model_error("invalid_request", "缺少 API Key。")
    if len(key) > _MAX_API_KEY_LENGTH:
        return _model_error("invalid_request", "API Key 过长。")
    try:
        loaded = load_save_document(save)
    except SaveFormatError:
        return _model_error("invalid_save", "存档格式无效，请重新打开页面。")
    set_model_key(loaded.state, client, key, loaded.usage)
    status = describe_model_status(loaded.state, client, loaded.usage)
    return JSONResponse({"ok": True, "status": dataclasses.asdict(status)})


@router.post("/game/panel", response_class=HTMLResponse)
def show_panel(
    request: Request,
    save: Annotated[str, Form()],
    plugin_id: Annotated[str, Form()],
    panel_id: Annotated[str, Form()],
) -> HTMLResponse:
    """查询人物面板；查询只读，非法插件或面板失败关闭。

    存档随表单提交而不是放进 URL：存档 JSON 可能很长，塞进查询串会触发
    长度限制，也容易在日志里留下整份游戏状态。
    """
    try:
        loaded = load_save_document(save)
    except SaveFormatError:
        return _render_broken_save(request)
    state = loaded.state

    registry = load_registry(enabled=loaded.plugins)
    declaration = None
    try:
        _ensure_compatible(registry, plugin_id, loaded.plugins, state)
        declaration = _find_ui(registry, plugin_id)
        if isinstance(declaration.panel, MapPanel):
            map_view = read_map_panel(registry, state, plugin_id, panel_id)
            return _render_map_panel(
                request,
                state,
                loaded.plugins,
                registry,
                _map_web_view(map_view, declaration.panel),
                usage=loaded.usage,
            )
        snapshot = read_person_panel(registry, state, plugin_id, panel_id)
        view = build_panel_view(declaration.model_dump(), snapshot)
    except PluginPanelError as exc:
        status_code = 400 if exc.code == "action_failed" else 404
        if declaration is not None and isinstance(declaration.panel, MapPanel):
            return _render_map_panel(
                request,
                state,
                loaded.plugins,
                registry,
                None,
                usage=loaded.usage,
                panel_error=str(exc),
                panel_reason=getattr(exc, "reason", ""),
                status_code=status_code,
            )
        return _render_panel_error(
            request,
            state,
            loaded.plugins,
            registry,
            exc,
            status_code,
            usage=loaded.usage,
        )
    except PanelViewError:
        return _render_panel_error(
            request,
            state,
            loaded.plugins,
            registry,
            PluginPanelError("action_failed", "面板数据无效，请联系插件作者。"),
            400,
            usage=loaded.usage,
        )
    return templates.TemplateResponse(
        request,
        "panel.html",
        {
            "state": state,
            "view": view,
            "save_json": dump_save(
                state,
                effective_plugins(registry, loaded.plugins, state),
                usage=loaded.usage,
            ),
            "location_name": _location_name(state),
            "seen_locations": _seen_locations(state),
            "seen_characters": _seen_characters(state, registry),
            "plugin_entries": visible_entries(registry, loaded.plugins, state),
            "panel_error": None,
        },
    )


@router.post("/game/plugins/actions")
async def person_action(request: Request) -> JSONResponse:
    """提交人物行动：校验、原子提交、返回新面板与新存档。

    请求体是 JSON：`{"save": "<存档字符串>", "request": {...}}`。
    任何失败都不提交新状态，按统一错误信封返回。
    """
    try:
        payload: Any = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _action_error("invalid_request", "请求不是合法 JSON。", 400)
    if not isinstance(payload, dict):
        return _action_error("invalid_request", "请求必须是 JSON 对象。", 400)

    save_text = payload.get("save")
    body = payload.get("request")
    if not isinstance(save_text, str) or not isinstance(body, dict):
        return _action_error("invalid_request", "请求缺少存档或行动字段。", 400)

    try:
        loaded = load_save_document(save_text)
    except SaveFormatError:
        return _action_error("invalid_save", "存档格式无效，请重新打开页面。", 400)
    state = loaded.state

    registry = load_registry(enabled=loaded.plugins)
    try:
        plugin_id = body.get("plugin_id")
        if not isinstance(plugin_id, str):
            return _action_error("invalid_request", "行动请求字段不合法。", 400)
        _ensure_compatible(registry, plugin_id, loaded.plugins, state)
        declaration = _find_ui(registry, plugin_id)

        if isinstance(declaration.panel, MapPanel):
            panel_id = body.get("panel_id")
            action_id = body.get("action_id")
            target_id = body.get("target_id")
            expected_version = body.get("expected_version")
            if (
                not isinstance(panel_id, str)
                or not isinstance(action_id, str)
                or not isinstance(target_id, str)
                or type(expected_version) is not int
            ):
                return _action_error("invalid_request", "行动请求字段不合法。", 400)
            try:
                map_request = MapMoveRequest(
                    plugin_id=plugin_id,
                    panel_id=panel_id,
                    action_id=action_id,
                    target_location_id=target_id,
                    expected_version=expected_version,
                )
            except (ValidationError, TypeError, ValueError):
                return _action_error("invalid_request", "行动请求字段不合法。", 400)
            try:
                move_result = execute_map_move(registry, state, map_request)
            except MapMoveError as exc:
                return _action_error(
                    exc.code,
                    str(exc),
                    _MAP_ACTION_STATUS.get(exc.code, 400),
                )
            try:
                web_view = _map_web_view(move_result.view, declaration.panel)
            except PanelViewError:
                return _action_error(
                    "action_failed", "面板数据无效，请联系插件作者。", 503
                )
            return _action_success(
                move_result.state,
                web_view,
                move_result.message,
                registry,
                loaded,
            )

        try:
            action_request = PersonActionRequest.model_validate(body)
        except (ValidationError, TypeError, ValueError):
            return _action_error("invalid_request", "行动请求字段不合法。", 400)
        person_result = execute_person_action(registry, state, action_request)
        view = build_panel_view(declaration.model_dump(), person_result.view)
    except (PluginActionError, PluginPanelError) as exc:
        return _action_failure(exc)
    except PanelViewError:
        return _action_error("action_failed", "面板数据无效，请联系插件作者。", 503)

    return _action_success(
        person_result.state,
        view,
        person_result.result_text,
        registry,
        loaded,
    )


def _action_success(
    updated: GameState,
    view: Any,
    message: str,
    registry: SeedPluginRegistry,
    loaded: Any,
) -> JSONResponse:
    """人物与地图行动共用的成功响应；view 可以是 dataclass 或投影 dict。"""
    pending = updated.pending
    payload_view = view if isinstance(view, dict) else dataclasses.asdict(view)
    return JSONResponse(
        {
            "ok": True,
            "message": message,
            "state_version": updated.world.core.state_version,
            "prepared_version": None if pending is None else pending.prepared_version,
            "view": payload_view,
            "summary": {
                "year": updated.world.core.year,
                "cultivation": updated.player.cultivation,
                "realm": updated.player.realm,
                "location_name": _location_name(updated),
            },
            "save": dump_save(
                updated,
                effective_plugins(registry, loaded.plugins, updated),
                usage=loaded.usage,
            ),
        }
    )


def _action_failure(exc: PluginActionError | PluginPanelError) -> JSONResponse:
    """把插件异常映射成统一错误信封与 HTTP 状态。"""
    code = exc.code
    status_code = _ACTION_STATUS.get(code, 400)
    extra: dict[str, Any] = {}
    reason = getattr(exc, "reason", None)
    if reason:
        extra["reason"] = reason
    return _action_error(code, str(exc), status_code, **extra)


def _action_error(
    code: str, message: str, status_code: int, **extra: Any
) -> JSONResponse:
    return JSONResponse(
        {"ok": False, "code": code, "message": message, **extra},
        status_code=status_code,
    )


def _find_ui(registry: SeedPluginRegistry, plugin_id: str) -> PluginUI:
    """返回已加载插件的界面声明，人物与地图共用。"""
    for plugin in registry.plugins:
        if plugin.id != plugin_id:
            continue
        if plugin.person is not None:
            return plugin.person.ui
        if plugin.map_plugin is not None:
            return plugin.map_plugin.ui
    raise PluginPanelError("plugin_unavailable", "本局的插件不可用。")


def _ensure_compatible(
    registry: SeedPluginRegistry,
    plugin_id: str,
    plugins: Mapping[str, PluginMeta],
    state: GameState,
) -> None:
    """存档条目与当前安装的接口、版本或人物进度不一致时拒绝面板和行动。

    目录缺失和加载失败先按平台层语义定级，避免被统一标成 incompatible；
    名单外插件不拦截，交给平台层给出 not_enabled。
    """
    if plugin_id not in plugins:
        raise PluginPanelError(
            "plugin_unavailable",
            "本局未启用该插件。",
            reason="not_enabled",
        )
    if plugin_id in registry.missing:
        raise PluginPanelError(
            "plugin_unavailable",
            "插件目录缺失，已跳过。",
            reason="missing",
        )
    if any(error.plugin_id == plugin_id for error in registry.errors):
        raise PluginPanelError(
            "plugin_unavailable",
            "插件版本不兼容，已跳过。",
            reason="incompatible",
        )
    if plugin_id in plugins and plugin_id not in compatible_ids(
        registry, plugins, state
    ):
        raise PluginPanelError(
            "plugin_unavailable",
            "插件版本不兼容，已跳过。",
            reason="incompatible",
        )


def _selected_plugins(form: FormData) -> frozenset[str] | None:
    """开工勾选名单；没有勾选控件时回退到静态默认名单。"""
    if "plugin_choice" not in form:
        return None
    return frozenset(
        value for value in form.getlist("plugins") if isinstance(value, str) and value
    )


def _render_start(
    request: Request,
    *,
    error: str | None = None,
    selected: frozenset[str] | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    """开始页；失败时保留插件勾选，但不回填 API Key。"""
    options = plugin_options()
    if selected is not None:
        for option in options:
            option["checked"] = option["id"] in selected
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "plugin_options": options,
            "plugin_error": plugin_config_error(),
            "error": error,
        },
        status_code=status_code,
    )


def _model_error(code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"ok": False, "code": code, "message": message},
        status_code=400,
    )


def _render_panel_error(
    request: Request,
    state: GameState,
    plugins: Mapping[str, PluginMeta],
    registry: SeedPluginRegistry,
    exc: PluginPanelError,
    status_code: int,
    *,
    usage: Mapping[str, int] | None = None,
) -> HTMLResponse:
    """面板不可用时给出明确原因，不渲染空白页。"""
    reason = _PANEL_REASONS.get(exc.reason or "", "")
    return templates.TemplateResponse(
        request,
        "panel.html",
        {
            "state": state,
            "view": None,
            "save_json": dump_save(
                state, effective_plugins(registry, plugins, state), usage=usage
            ),
            "location_name": _location_name(state),
            "seen_locations": _seen_locations(state),
            "seen_characters": _seen_characters(state, registry),
            "plugin_entries": visible_entries(registry, plugins, state),
            "panel_error": str(exc),
            "panel_reason": reason,
        },
        status_code=status_code,
    )


def _render_map_panel(
    request: Request,
    state: GameState,
    plugins: Mapping[str, PluginMeta],
    registry: SeedPluginRegistry,
    view: dict[str, object] | None,
    *,
    usage: Mapping[str, int] | None = None,
    panel_error: str | None = None,
    panel_reason: str = "",
    status_code: int = 200,
) -> HTMLResponse:
    """渲染地图面板；view 为 None 时展示不可用原因。"""
    return templates.TemplateResponse(
        request,
        "map_panel.html",
        {
            "state": state,
            "view": view,
            "current_name": _map_current_name(view),
            "save_json": dump_save(
                state, effective_plugins(registry, plugins, state), usage=usage
            ),
            "location_name": _location_name(state),
            "seen_locations": _seen_locations(state),
            "seen_characters": _seen_characters(state, registry),
            "plugin_entries": visible_entries(registry, plugins, state),
            "panel_error": panel_error,
            "panel_reason": panel_reason,
        },
        status_code=status_code,
    )


def _map_web_view(view: dict[str, object], panel: MapPanel) -> dict[str, object]:
    """按插件声明的自定义键读取投影，再统一成 Web 字段。"""
    locations = view.get(panel.locations_key)
    current = view.get(panel.current_key)
    blocked = view.get(panel.blocked_key)
    move = view.get("move")
    if not isinstance(locations, list) or not all(
        isinstance(row, dict) for row in locations
    ):
        raise PanelViewError("地图地点列表无效。")
    if not isinstance(current, str) or not isinstance(blocked, str):
        raise PanelViewError("地图当前位置或封锁原因无效。")
    if not isinstance(move, dict):
        raise PanelViewError("地图移动声明无效。")
    move_id = move.get("id")
    move_label = move.get("label")
    if (
        not isinstance(move_id, str)
        or not move_id
        or not isinstance(move_label, str)
        or not move_label
    ):
        raise PanelViewError("地图移动声明缺少 id 或 label。")
    for row in locations:
        if (
            not isinstance(row.get("id"), str)
            or not isinstance(row.get("name"), str)
            or not isinstance(row.get("is_current"), bool)
            or not isinstance(row.get("can_move_to"), bool)
            or not isinstance(row.get("reason"), str)
        ):
            raise PanelViewError("地图地点行无效。")
    normalized = dict(view)
    normalized["locations"] = locations
    normalized["current_location_id"] = current
    normalized["blocked_reason"] = blocked
    normalized["move"] = move
    return normalized


def _map_current_name(view: dict[str, object] | None) -> str:
    if not view:
        return "未知地点"
    locations = view.get("locations")
    if not isinstance(locations, list):
        return "未知地点"
    for place in locations:
        if isinstance(place, dict) and place.get("is_current"):
            name = place.get("name")
            return name if isinstance(name, str) else "未知地点"
    return "未知地点"


def _render_turn(
    request: Request,
    state: GameState,
    plugins: Mapping[str, PluginMeta],
    *,
    error: str | None = None,
    status_code: int = 200,
    fresh: bool = False,
    client_id: str = "",
    usage: Mapping[str, int] | None = None,
) -> HTMLResponse:
    """渲染当前锁定回合；save_json 是唯一随页面流转的状态载体。

    fresh 表示刚刚开新局：浏览器里的旧存档必须被这次更低的版本号覆盖。
    """
    pending = state.pending
    if pending is None:
        return _render_broken_save(request)
    registry = load_registry(enabled=plugins)
    return templates.TemplateResponse(
        request,
        "game.html",
        {
            "state": state,
            "pending": pending,
            "model_status": describe_model_session(state, client_id),
            "location_name": _location_name(state),
            "seen_locations": _seen_locations(state),
            "seen_characters": _seen_characters(state, registry),
            "save_json": dump_save(
                state,
                effective_plugins(registry, plugins, state),
                usage=usage,
            ),
            "plugin_entries": visible_entries(registry, plugins, state),
            "error": error,
            "fresh_game": fresh,
        },
        status_code=status_code,
    )


def _render_result(
    request: Request,
    result: SeedTurnResult,
    plugins: Mapping[str, PluginMeta],
    *,
    cultivation_change: int,
    usage: Mapping[str, int] | None = None,
) -> HTMLResponse:
    """渲染本回合结算；结束后直接进入结局页。"""
    state = result.state
    if state.ended:
        return _render_ending(request, state)
    registry = load_registry(enabled=plugins)
    return templates.TemplateResponse(
        request,
        "result.html",
        {
            "state": state,
            "location_name": _location_name(state),
            "seen_locations": _seen_locations(state),
            "seen_characters": _seen_characters(state, registry),
            "save_json": dump_save(
                state,
                effective_plugins(registry, plugins, state),
                usage=usage,
            ),
            "plugin_entries": visible_entries(registry, plugins, state),
            "cultivation_change": cultivation_change,
            "result_text": result.result_text,
            "event_id": result.event_id,
            "choice_id": result.choice_id,
        },
    )


def _render_ending(request: Request, state: GameState) -> HTMLResponse:
    """渲染结局页；结局标题和文字由核心给出的 ending_id 决定。"""
    title, text = _ENDING_TEXTS.get(
        state.ending_id or "",
        ("旅途止步", "这一世的修行到此为止。"),
    )
    return templates.TemplateResponse(
        request,
        "ending.html",
        {
            "state": state,
            "ending_title": title,
            "ending_text": text,
            "journey_memories": _journey_memories(state),
        },
    )


def _render_broken_save(request: Request) -> HTMLResponse:
    """存档损坏时回到开始页并给出明确提示。"""
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "error": "存档格式无效，请重新开始游戏。",
            "plugin_options": plugin_options(),
            "plugin_error": plugin_config_error(),
        },
        status_code=400,
    )


def _plugin_meta(registry: SeedPluginRegistry) -> dict[str, PluginMeta]:
    """把当前启用的插件装配成写档所需的安装信息。"""
    return {plugin.id: current_meta(plugin) for plugin in registry.plugins}


def _location_name(state: GameState) -> str:
    """把地点 ID 投影为可展示名称；未登记地点回退为 ID。"""
    location_id = state.player.location_id
    if location_id is None:
        return "未知之地"
    return next(
        (item.name for item in state.world.dynamic.locations if item.id == location_id),
        _LOCATION_NAMES.get(location_id, location_id),
    )


def _journey_memories(state: GameState) -> list[str]:
    """从实际事件簿生成结局回顾，不推断未发生的成就。"""
    memories = []
    locations = {entry.location_id for entry in state.chronicle if entry.location_id}
    if len(locations) > 1:
        memories.append(f"这十年，你在 {len(locations)} 处地方留下了足迹。")
    else:
        memories.append("这十年的际遇，已一笔笔留在你的事件簿中。")
    rewards = sum(
        effect.amount or 0
        for entry in state.chronicle
        if entry.event_id.startswith("plugin-action.")
        for effect in entry.applied_effects
        if effect.effect_type == "cultivation_delta"
    )
    if rewards:
        memories.append(f"旅途中的奖励，为你积累了 {rewards} 点修为。")
    tides = sum(entry.event_id.startswith("base.tide.") for entry in state.chronicle)
    if tides:
        memories.append(f"你曾亲历 {tides} 次灵潮际遇，山中的变迁也成为你的记忆。")
    memories.append(f"十年终了，修为定格在 {state.player.cultivation}。")
    return memories


def _seen_locations(state: GameState) -> tuple[str, ...]:
    """已到地点：事件簿记录过的地点加当前所在地，按首次到访顺序。"""
    ids: list[str] = []
    for entry in state.chronicle:
        if entry.location_id and entry.location_id not in ids:
            ids.append(entry.location_id)
    current = state.player.location_id
    if current and current not in ids:
        ids.append(current)
    names = {item.id: item.name for item in state.world.dynamic.locations}
    return tuple(
        names.get(location_id, _LOCATION_NAMES.get(location_id, location_id))
        for location_id in ids
    )


def _seen_characters(state: GameState, registry: SeedPluginRegistry) -> tuple[str, ...]:
    """已见人物：事件簿出场人物与旧档互动证据，名称优先取核心与插件声明。"""
    ids: list[str] = []
    for entry in state.chronicle:
        for character_id in entry.involved_character_ids:
            if character_id not in ids:
                ids.append(character_id)
    names = {
        character.id: character.name for character in state.world.dynamic.characters
    }
    for plugin in registry.plugins:
        if plugin.person is None:
            continue
        for person in plugin.person.people.characters:
            names.setdefault(person.id, person.name)
            prefix = person.id + "."
            if person.id in ids:
                continue
            if any(
                record.key.startswith(prefix)
                for record in state.world.dynamic.plugin_states
            ):
                ids.append(person.id)
    return tuple(names.get(character_id, character_id) for character_id in ids)
