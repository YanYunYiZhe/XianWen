"""宿主侧的核心地图端口。

插件平台不实现地图规则：地点列表、可移动原因、版本和事件簿都由核心提供。
这里只做两件事：取核心的只读视图，把移动请求转给核心并取回新快照。

核心接口（PR39，`xianwen.core.events.map_travel`）：

    get_map_view(state) -> MapView
    move_player(state, target_location_id, *, expected_version) -> MapMoveResult

核心尚未合并时两个函数都取不到：``core_map_view`` 返回 None（平台按同一套
规则本地投影），``core_move_player`` 抛 ``MapHostUnavailable``（宿主返回
``map_unavailable``，状态不变）。签名若有变化，只改本模块。
"""

from __future__ import annotations

from typing import Any

from xianwen.core.state.game_state import GameState

CORE_VIEW_NAME = "get_map_view"
CORE_MOVE_NAME = "move_player"


class MapHostUnavailable(RuntimeError):
    """核心尚未提供移动入口，宿主应返回“地图暂不可用”而不是改状态。"""


def core_map_view(state: GameState) -> Any | None:
    """取核心只读地图视图；核心没有该入口时返回 None。"""
    from xianwen import core as core_package

    view = getattr(core_package, CORE_VIEW_NAME, None)
    if view is None:
        return None
    return view(state)


def core_move_player(
    state: GameState, *, target_location_id: str, expected_version: int
) -> GameState:
    """调用核心 ``move_player`` 并返回新快照；不在这里做任何状态修补。"""
    from xianwen import core as core_package

    move = getattr(core_package, CORE_MOVE_NAME, None)
    if move is None:
        raise MapHostUnavailable(f"核心尚未提供 {CORE_MOVE_NAME}")
    result = move(state, target_location_id, expected_version=expected_version)
    moved = getattr(result, "state", result)
    if not isinstance(moved, GameState):
        raise TypeError(f"{CORE_MOVE_NAME} must return GameState or MapMoveResult")
    return moved
