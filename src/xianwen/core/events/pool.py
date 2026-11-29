"""汇总当前局可用的可信种子池。"""

from collections.abc import Sequence

from xianwen.core.events.base_content import BASE_SEEDS
from xianwen.core.events.seed import SeedEvent
from xianwen.core.generation.replay import seed_event_from_generated_record
from xianwen.core.state.game_state import GameState


def collect_seed_pool(
    state: GameState,
    seeds: Sequence[SeedEvent] | None = None,
) -> tuple[SeedEvent, ...]:
    """基础种子（或调用方覆盖）加上已登记生成事件。

    生成事件来自当前存档，不由调用方手写进 `seeds`。
    """
    base = BASE_SEEDS if seeds is None else tuple(seeds)
    generated = tuple(
        seed_event_from_generated_record(record)
        for record in state.world.dynamic.generated_content.events
    )
    return (*base, *generated)
