"""宿主侧的核心地图端口。

插件平台不实现地图规则：地点列表、可移动原因、版本和事件簿都由核心提供。
这里只做两件事：取核心的只读视图，把移动请求转给核心并取回新快照。

核心接口（``xianwen.core.events.map_travel``）：

    get_map_view(state) -> MapView
    move_player(state, target_location_id, *, expected_version) -> MapMoveResult

签名若有变化，只改本模块；平台其余部分只依赖这里转出的 ``MapView`` 与
``GameState``。
"""

from __future__ import annotations

import logging

from xianwen.core.events import map_travel
from xianwen.core.events.map_travel import MapView
from xianwen.core.state.game_state import GameState

_logger = logging.getLogger(__name__)


class MapHostUnavailable(RuntimeError):
    """核心未提供移动入口，宿主应返回“地图暂不可用”而不是改状态。

    核心接口已合入，默认端口不会再抛；保留给注入式端口和旧核心版本。
    """


def core_map_view(state: GameState) -> MapView:
    """取核心只读地图视图；投影与地点规则都由核心决定。"""
    return map_travel.get_map_view(state)


def core_move_player(
    state: GameState, *, target_location_id: str, expected_version: int
) -> GameState:
    """调用核心 ``move_player`` 并返回新快照；不在这里做任何状态修补。"""
    try:
        result = map_travel.move_player(
            state, target_location_id, expected_version=expected_version
        )
    except TypeError:
        _logger.exception("Core map call failed: map_travel.move_player")
        raise
    return result.state
