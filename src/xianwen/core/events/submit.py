"""提交当前锁定回合的玩家选择。

核对 pending 后，从可信 SeedEvent 读取效果，再调用 apply_seed_choice。
不自动准备下一回合。
"""

from collections.abc import Sequence
from dataclasses import replace

from xianwen.core.events.base_content import FORESHADOW_PAYOFF
from xianwen.core.events.endings import (
    GameEndedError,
    resolve_ending,
    should_end_after_turn,
)
from xianwen.core.events.foreshadow import (
    ForeshadowAssessor,
    resolve_matching_foreshadows,
    try_certify_foreshadow,
)
from xianwen.core.events.narrative import RenderedChoice, RenderedEvent
from xianwen.core.events.pool import collect_seed_pool
from xianwen.core.events.seed import SeedEvent
from xianwen.core.events.seed_turn import (
    InvalidSeedTurnError,
    SeedTurnResult,
    apply_seed_choice,
)
from xianwen.core.state.foreshadow import ForeshadowPolicy, ForeshadowProposal
from xianwen.core.state.game_state import GameState
from xianwen.core.state.pending import PendingTurn


class NoPendingTurnError(InvalidSeedTurnError):
    """当前没有锁定的待选回合，不能结算。"""


class PendingTurnMismatchError(InvalidSeedTurnError):
    """提交的事件或版本与锁定回合不一致。"""


def submit_choice(
    state: GameState,
    event_id: str,
    choice_id: str,
    expected_version: int,
    seeds: Sequence[SeedEvent] | None = None,
    proposal: ForeshadowProposal | None = None,
    assessor: ForeshadowAssessor | None = None,
    foreshadow_policy: ForeshadowPolicy | None = None,
) -> SeedTurnResult:
    """结算锁定回合。效果只来自种子，不来自展示文字。"""
    if state.ended:
        raise GameEndedError("ended game cannot submit a choice")

    pending = state.pending
    if pending is None:
        raise NoPendingTurnError("no pending turn to submit")

    if event_id != pending.seed_id:
        raise PendingTurnMismatchError(
            f"submitted event {event_id!r} does not match pending {pending.seed_id!r}"
        )

    if expected_version != pending.prepared_version:
        raise PendingTurnMismatchError(
            "submitted version does not match pending prepared_version"
        )

    pool = (*collect_seed_pool(state, seeds), FORESHADOW_PAYOFF)
    seed = _find_seed(pool, pending.seed_id)
    rendered = _rendered_from_pending(pending)
    result = apply_seed_choice(
        state,
        seed,
        rendered,
        choice_id,
        expected_version=expected_version,
    )
    new_state = replace(result.state, pending=None)
    new_state = resolve_matching_foreshadows(new_state, seed)
    if proposal is not None and assessor is not None:
        new_state = try_certify_foreshadow(
            new_state,
            proposal,
            assessor,
            foreshadow_policy,
        )
    if should_end_after_turn(state.world.core.turn):
        new_state = replace(
            new_state,
            ended=True,
            ending_id=resolve_ending(new_state.player.cultivation),
        )
    return SeedTurnResult(
        state=new_state,
        event_id=result.event_id,
        choice_id=result.choice_id,
        result_text=result.result_text,
    )


def _find_seed(seeds: Sequence[SeedEvent], seed_id: str) -> SeedEvent:
    """只从调用方提供的可信种子池查找事件。"""
    for seed in seeds:
        if seed.id == seed_id:
            return seed
    raise InvalidSeedTurnError(f"unknown seed id {seed_id!r}")


def _rendered_from_pending(pending: PendingTurn) -> RenderedEvent:
    """把锁定展示还原为结算所需的 RenderedEvent。仍不含效果。"""
    return RenderedEvent(
        seed_id=pending.seed_id,
        scene_text=pending.scene_text,
        choices=tuple(
            RenderedChoice(
                choice_id=choice.choice_id,
                display_text=choice.display_text,
                result_text=choice.result_text,
            )
            for choice in pending.choices
        ),
    )
