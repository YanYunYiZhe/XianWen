"""校验并提交地图移动请求。

流程与人物行动一致：先在本局快照上复核版本、封锁条件、目标地点和按钮
声明，全部通过后才调用核心移动入口；核心返回的新快照再重新投影面板。
插件永远拿不到写 GameState 的入口。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from xianwen.core.state.game_state import GameState
from xianwen.plugins.map_host import MapHostUnavailable, core_move_player
from xianwen.plugins.map_panel import (
    PENDING_REASON,
    SAME_LOCATION_REASON,
    UNKNOWN_ORIGIN_NAME,
    move_blocked_reason,
    project_map_view,
    read_map_panel,
    require_map_plugin,
)
from xianwen.plugins.models import SeedPluginRegistry
from xianwen.plugins.ui import Declaration, Key, Positive, Text

_STALE_VERSION_MESSAGE = "游戏状态已更新，请重新打开地图。"
MovePlayer = Callable[..., GameState]


class MapMoveRequest(Declaration):
    """地图移动请求的 JSON 形状，所有字段均为必填。"""

    plugin_id: Text
    panel_id: Key
    action_id: Key
    target_location_id: Text
    expected_version: Positive


class MapMoveError(ValueError):
    """稳定的移动错误码及可展示的失败原因。"""

    def __init__(
        self,
        code: Literal[
            "stale_version",
            "invalid_action",
            "invalid_target",
            "already_there",
            "turn_pending",
            "game_ended",
            "map_unavailable",
            "move_failed",
        ],
        message: str,
    ) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class MapMovePlan:
    """核心提交前的完整决定；构造它不会改变任何状态。"""

    plugin_id: str
    panel_id: str
    action_id: str
    target_location_id: str
    expected_version: int
    from_location_id: str | None
    message: str


@dataclass(frozen=True, slots=True)
class MapMoveResult:
    """核心返回的新快照及其公开地图面板。"""

    state: GameState
    view: dict[str, object]
    message: str
    previous_location_id: str | None


def prepare_map_move(
    registry: SeedPluginRegistry, state: GameState, request: MapMoveRequest
) -> MapMovePlan:
    """复核当前快照并生成移动计划，不改变版本、回合或位置。"""
    map_plugin = require_map_plugin(registry, request.plugin_id, request.panel_id)
    panel = map_plugin.panel
    if request.expected_version != state.world.core.state_version:
        raise MapMoveError("stale_version", _STALE_VERSION_MESSAGE)
    if state.ended:
        raise MapMoveError("game_ended", move_blocked_reason(state))
    blocked = move_blocked_reason(state)
    if blocked:
        raise MapMoveError("turn_pending", blocked)
    if request.action_id != panel.move.id:
        raise MapMoveError("invalid_action", "此面板没有该行动。")

    view = project_map_view(state)
    target = view.location(request.target_location_id)
    if target is None:
        raise MapMoveError("invalid_target", "没有这个已登记地点。")
    if target.is_current:
        raise MapMoveError("already_there", target.reason or SAME_LOCATION_REASON)
    if not target.can_move_to:
        raise MapMoveError("turn_pending", target.reason or PENDING_REASON)

    origin = view.location(view.current_location_id or "")
    return MapMovePlan(
        plugin_id=request.plugin_id,
        panel_id=request.panel_id,
        action_id=request.action_id,
        target_location_id=target.id,
        expected_version=request.expected_version,
        from_location_id=view.current_location_id,
        message=_result_text(
            panel.move.result_text,
            from_name=origin.name if origin is not None else UNKNOWN_ORIGIN_NAME,
            to_name=target.name,
        ),
    )


def execute_map_move(
    registry: SeedPluginRegistry,
    state: GameState,
    request: MapMoveRequest,
    *,
    move: MovePlayer | None = None,
) -> MapMoveResult:
    """调用核心移动并投影新面板；核心成功前不产生新状态。"""
    plan = prepare_map_move(registry, state, request)
    mover = core_move_player if move is None else move
    try:
        updated = mover(
            state,
            target_location_id=plan.target_location_id,
            expected_version=plan.expected_version,
        )
    except MapHostUnavailable as exc:
        raise MapMoveError(
            "map_unavailable", "核心地图接口尚未接入，暂时无法动身。"
        ) from exc
    except (KeyError, TypeError, ValueError, RuntimeError) as exc:
        raise MapMoveError("move_failed", "无法完成移动，请稍后重试。") from exc

    _require_core_result(state, updated, plan.target_location_id)
    view = read_map_panel(registry, updated, plan.plugin_id, plan.panel_id)
    return MapMoveResult(
        state=updated,
        view=view,
        message=plan.message,
        previous_location_id=plan.from_location_id,
    )


def _require_core_result(
    before: GameState, after: GameState, target_location_id: str
) -> None:
    """核心必须只换位置和版本：不推进年份回合，且确实到达目标地点。"""
    old_core, new_core = before.world.core, after.world.core
    if (
        new_core.state_version != old_core.state_version + 1
        or new_core.year != old_core.year
        or new_core.turn != old_core.turn
        or after.player.location_id != target_location_id
    ):
        raise MapMoveError("move_failed", "核心返回的移动结果不符合契约。")


def _result_text(template: str, *, from_name: str, to_name: str) -> str:
    """只替换声明里允许的占位符，未知占位符按未声明处理。"""
    try:
        return template.format(from_name=from_name, to_name=to_name)
    except (IndexError, KeyError, ValueError):
        return f"你从{from_name}动身，前往{to_name}。"
