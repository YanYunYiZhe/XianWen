"""宿主侧的核心移动端口。

插件平台不实现移动规则：位置、版本和事件簿都由核心提交。这里只负责把
宿主准备好的请求转发给核心，并在核心还没提供该入口时给出可识别的错误。

PR39 合入后预计的核心签名：

    move_player(state, *, target_location_id, expected_version) -> GameState

只要签名一致，本模块不需要改动；签名不同时只改 ``core_move_player`` 一处，
插件声明、面板投影和错误码都不受影响。
"""

from __future__ import annotations

from xianwen.core.state.game_state import GameState

CORE_MOVE_NAME = "move_player"
EXPECTED_SIGNATURE = (
    "move_player(state, *, target_location_id, expected_version) -> GameState"
)


class MapHostUnavailable(RuntimeError):
    """核心尚未提供移动入口，宿主应返回“地图暂不可用”而不是改状态。"""


def core_move_player(
    state: GameState, *, target_location_id: str, expected_version: int
) -> GameState:
    """调用核心 ``move_player``；不在这里做任何状态修补。"""
    from xianwen import core as core_package

    move = getattr(core_package, CORE_MOVE_NAME, None)
    if move is None:
        raise MapHostUnavailable(
            f"核心尚未提供 {CORE_MOVE_NAME}: 期望 {EXPECTED_SIGNATURE}"
        )
    moved = move(
        state,
        target_location_id=target_location_id,
        expected_version=expected_version,
    )
    if not isinstance(moved, GameState):
        raise TypeError(f"{CORE_MOVE_NAME} must return GameState")
    return moved
