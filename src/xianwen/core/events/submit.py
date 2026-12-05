"""提交当前锁定回合的玩家选择。

核对 pending 后，从可信 SeedEvent 读取效果，再调用 apply_seed_choice。
不自动准备下一回合。
"""

from collections.abc import Sequence
from dataclasses import replace

from xianwen.core.events.base_content import (
    FORESHADOW_PAYOFF,
    IGNORED_MINE_SUMMARY,
    SPIRIT_MINE_ID,
    TIDE_BY_YEAR,
    TIDE_YEARS,
)
from xianwen.core.events.endings import (
    GameEndedError,
    resolve_ending,
    should_end_after_turn,
)
from xianwen.core.events.foreshadow import (
    ForeshadowAssessor,
    settle_bound_foreshadows,
    try_certify_foreshadow,
)
from xianwen.core.events.narrative import RenderedChoice, RenderedEvent
from xianwen.core.events.pool import collect_seed_pool
from xianwen.core.events.seed import SeedEvent, seed_fingerprint
from xianwen.core.events.seed_turn import (
    InvalidSeedTurnError,
    SeedTurnResult,
    apply_foreshadow_lapse,
    apply_seed_choice,
)
from xianwen.core.state.chronicle import ChronicleEntry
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

    played_turn = state.world.core.turn
    played_year = state.world.core.year
    bound_ids = pending.due_foreshadow_ids
    payoff_seed_id = pending.payoff_seed_id
    pool = (
        *collect_seed_pool(state, seeds),
        FORESHADOW_PAYOFF,
        *TIDE_BY_YEAR.values(),
    )
    seed = _find_seed(pool, pending.seed_id)
    if pending.seed_fingerprint is not None and (
        pending.seed_fingerprint != seed_fingerprint(seed)
    ):
        raise PendingTurnMismatchError("locked seed content has changed")
    rendered = _rendered_from_pending(pending)
    result = apply_seed_choice(
        state,
        seed,
        rendered,
        choice_id,
        expected_version=expected_version,
    )
    new_state = replace(result.state, pending=None)
    new_state = _settle_prepared_foreshadows(
        new_state,
        seed_id=seed.id,
        bound_ids=bound_ids,
        payoff_seed_id=payoff_seed_id,
        turn=played_turn,
        year=played_year,
    )
    if proposal is not None and assessor is not None:
        new_state = try_certify_foreshadow(
            new_state,
            proposal,
            assessor,
            foreshadow_policy,
        )
    if should_end_after_turn(played_turn):
        new_state = _expire_remaining_foreshadows(
            new_state,
            turn=played_turn,
            year=played_year,
        )
        new_state = replace(
            new_state,
            ended=True,
            ending_id=resolve_ending(new_state.player.cultivation),
        )
    new_state = _record_ignored_spirit_mine(
        new_state,
        seed_id=seed.id,
        turn=played_turn,
        year=played_year,
    )
    return SeedTurnResult(
        state=new_state,
        event_id=result.event_id,
        choice_id=result.choice_id,
        result_text=result.result_text,
    )


def _record_ignored_spirit_mine(
    state: GameState,
    *,
    seed_id: str,
    turn: int,
    year: int,
) -> GameState:
    """灵潮年没打到灵矿时，由核心写一条可见变化。玩家打到了就不再写。"""
    if year not in TIDE_YEARS or seed_id == SPIRIT_MINE_ID:
        return state
    entry = ChronicleEntry(
        id=f"chronicle.{turn}.core.spirit_mine.advance",
        turn=turn,
        year=year,
        event_id="core.spirit_mine.advance",
        choice_id="core.advance",
        location_id=state.player.location_id,
        involved_character_ids=(),
        summary=IGNORED_MINE_SUMMARY,
        applied_effects=(),
        summary_source="fallback",
        tags=("mine",),
    )
    return replace(state, chronicle=(*state.chronicle, entry))


def _settle_prepared_foreshadows(
    state: GameState,
    *,
    seed_id: str,
    bound_ids: tuple[str, ...],
    payoff_seed_id: str | None,
    turn: int,
    year: int,
) -> GameState:
    """结清准备回合记下的伏笔。命中回收不再额外扣修为。"""
    if not bound_ids:
        return state
    if seed_id == payoff_seed_id:
        return settle_bound_foreshadows(state, bound_ids, status="resolved")
    return _expire_foreshadows(state, bound_ids, turn=turn, year=year)


def _expire_remaining_foreshadows(
    state: GameState,
    *,
    turn: int,
    year: int,
) -> GameState:
    """结局前清掉仍挂着的认证或到期伏笔。"""
    remaining = tuple(
        record.id
        for record in state.foreshadows.records
        if record.status in {"certified", "due"}
    )
    return _expire_foreshadows(state, remaining, turn=turn, year=year)


def _expire_foreshadows(
    state: GameState,
    foreshadow_ids: tuple[str, ...],
    *,
    turn: int,
    year: int,
) -> GameState:
    """把列出的伏笔标成 expired，并只在确实改动账本时扣一次修为。"""
    updated = settle_bound_foreshadows(state, foreshadow_ids, status="expired")
    if updated is state:
        return state
    return apply_foreshadow_lapse(updated, turn=turn, year=year)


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
