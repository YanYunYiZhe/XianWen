"""Web 路由：开始页、游戏页、结算页与结局页。

路由只调用核心公开接口，不直接构造或修改游戏状态。
新流程：start_new_game → prepare_turn → submit_choice → prepare_turn。
"""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from xianwen.core import (
    BASE_LOCATIONS,
    ENDING_INITIATED,
    ENDING_MUNDANE,
    GameEndedError,
    InvalidSeedTurnError,
    SeedTurnResult,
    make_turn_rng,
    prepare_turn,
    start_new_game,
    submit_choice,
)
from xianwen.core.state.game_state import GameState
from xianwen.web.save import SaveFormatError, dump_save, load_save

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter()

_LOCATION_NAMES = {record.id: record.name for record in BASE_LOCATIONS}

_ENDING_TEXTS = {
    ENDING_INITIATED: ("十年入门", "十年风雨，你终于摸到了道的门槛。"),
    ENDING_MUNDANE: ("十年碌碌", "十年过去，你仍是青石村口那个无名散修。"),
}


@router.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    """渲染开始页。"""
    return templates.TemplateResponse(request, "index.html")


@router.post("/game/start", response_class=HTMLResponse)
def start_game(request: Request) -> HTMLResponse:
    """创建新游戏并准备第一回合。"""
    state = start_new_game()
    state = prepare_turn(state, make_turn_rng(state))
    return _render_turn(request, state)


@router.post("/game/choice", response_class=HTMLResponse)
def play_choice(
    request: Request,
    save: Annotated[str, Form()],
    event_id: Annotated[str, Form()],
    choice_id: Annotated[str, Form()],
    expected_version: Annotated[str, Form()],
) -> HTMLResponse:
    """提交玩家选择；非法输入失败关闭，不修改状态。"""
    try:
        state = load_save(save)
    except SaveFormatError:
        return _render_broken_save(request)

    try:
        version = int(expected_version)
    except ValueError:
        return _render_turn(
            request,
            state,
            error="该选项无效，请重新选择。",
            status_code=400,
        )

    try:
        result = submit_choice(state, event_id, choice_id, version)
    except (InvalidSeedTurnError, GameEndedError):
        return _render_turn(
            request,
            state,
            error="该选项无效，请重新选择。",
            status_code=400,
        )
    return _render_result(request, result)


@router.post("/game/next", response_class=HTMLResponse)
@router.post("/game/resume", response_class=HTMLResponse)
def next_turn(request: Request, save: Annotated[str, Form()]) -> HTMLResponse:
    """进入下一回合；已有锁定事件时原样显示，不重抽。

    `/game/resume` 与 `/game/next` 共用同一逻辑：继续游戏时若存档停在结算
    之后（pending 为空），会先准备下一回合。
    """
    try:
        state = load_save(save)
    except SaveFormatError:
        return _render_broken_save(request)

    if state.ended:
        return _render_ending(request, state)

    try:
        state = prepare_turn(state, make_turn_rng(state))
    except GameEndedError:
        return _render_ending(request, state)
    return _render_turn(request, state)


def _render_turn(
    request: Request,
    state: GameState,
    *,
    error: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    """渲染当前锁定回合；save_json 是唯一随页面流转的状态载体。"""
    pending = state.pending
    if pending is None:
        return _render_broken_save(request)
    return templates.TemplateResponse(
        request,
        "game.html",
        {
            "state": state,
            "pending": pending,
            "location_name": _location_name(state),
            "save_json": dump_save(state),
            "error": error,
        },
        status_code=status_code,
    )


def _render_result(request: Request, result: SeedTurnResult) -> HTMLResponse:
    """渲染本回合结算；结束后直接进入结局页。"""
    state = result.state
    if state.ended:
        return _render_ending(request, state)
    return templates.TemplateResponse(
        request,
        "result.html",
        {
            "state": state,
            "location_name": _location_name(state),
            "save_json": dump_save(state),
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
        },
    )


def _render_broken_save(request: Request) -> HTMLResponse:
    """存档损坏时回到开始页并给出明确提示。"""
    return templates.TemplateResponse(
        request,
        "index.html",
        {"error": "存档格式无效，请重新开始游戏。"},
        status_code=400,
    )


def _location_name(state: GameState) -> str:
    """把地点 ID 投影为可展示名称；未登记地点回退为 ID。"""
    location_id = state.player.location_id
    if location_id is None:
        return "未知之地"
    return _LOCATION_NAMES.get(location_id, location_id)
