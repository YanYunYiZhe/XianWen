"""新版 GameState 开局。

创建玩家、初始地点和世界快照。不依赖 AI 或插件，也不锁定当前回合事件。
"""

from dataclasses import replace

from xianwen.core.events.base_content import BASE_LOCATIONS, VILLAGE_ID
from xianwen.core.state.game_state import GameState
from xianwen.core.state.player_state import PlayerState
from xianwen.core.state.world_state import create_initial_world


def start_new_game(*, world_seed: int = 0) -> GameState:
    """创建一局新的 GameState：人在青石村口，世界含基础地点。"""
    world = create_initial_world(world_seed=world_seed)
    world = replace(
        world,
        dynamic=replace(world.dynamic, locations=BASE_LOCATIONS),
    )
    return GameState(
        player=PlayerState(location_id=VILLAGE_ID),
        world=world,
    )
