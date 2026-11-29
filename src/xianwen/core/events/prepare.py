"""准备当前回合：筛选候选、锁定一条事件、生成展示文字。

不推进年份，不应用效果。已有待选回合时原样返回，避免刷新重新抽签。
"""

from collections.abc import Sequence
from dataclasses import replace
from random import Random

from xianwen.core.events.base_content import BASE_SEEDS
from xianwen.core.events.endings import GameEndedError
from xianwen.core.events.narrative import RenderedEvent, render_fallback_event
from xianwen.core.events.seed import SeedEvent
from xianwen.core.events.selection import RandomSource, select_candidate_seeds
from xianwen.core.state.game_state import GameState
from xianwen.core.state.pending import PendingChoice, PendingTurn


def make_turn_rng(state: GameState) -> Random:
    """用世界种子和当前回合构造可复现随机源。"""
    return Random(f"{state.world.core.world_seed}:{state.world.core.turn}")


def prepare_turn(
    state: GameState,
    rng: RandomSource,
    seeds: Sequence[SeedEvent] | None = None,
) -> GameState:
    """锁定本回合事件。已锁定则不重抽。"""
    if state.ended:
        raise GameEndedError("ended game cannot prepare a new turn")

    if state.pending is not None:
        return state

    pool = BASE_SEEDS if seeds is None else tuple(seeds)
    candidates = select_candidate_seeds(state, pool, rng)
    current = candidates[0]
    rendered = render_fallback_event(current)
    pending = _pending_from_rendered(
        rendered,
        prepared_version=state.world.core.state_version,
    )
    return replace(state, pending=pending)


def _pending_from_rendered(
    rendered: RenderedEvent,
    *,
    prepared_version: int,
) -> PendingTurn:
    """把展示事件写入存档可携带的待选回合。"""
    return PendingTurn(
        seed_id=rendered.seed_id,
        scene_text=rendered.scene_text,
        choices=tuple(
            PendingChoice(
                choice_id=choice.choice_id,
                display_text=choice.display_text,
                result_text=choice.result_text,
            )
            for choice in rendered.choices
        ),
        prepared_version=prepared_version,
    )
