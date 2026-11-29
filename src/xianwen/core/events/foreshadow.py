"""伏笔确定性校验、认证、到期调度与回收。"""

from collections.abc import Sequence
from dataclasses import replace
from typing import Protocol

from xianwen.core.events.base_content import FORESHADOW_PAYOFF, FORESHADOW_PAYOFF_ID
from xianwen.core.events.endings import MAX_TURNS
from xianwen.core.events.seed import SeedEvent
from xianwen.core.events.selection import (
    NoEligibleSeedError,
    RandomSource,
    is_seed_eligible,
    select_candidate_seeds,
)
from xianwen.core.state.foreshadow import (
    ForeshadowAssessment,
    ForeshadowBook,
    ForeshadowPolicy,
    ForeshadowProposal,
    ForeshadowRecord,
    default_foreshadow_policy,
)
from xianwen.core.state.game_state import GameState

_ACTIVE_STATUSES = frozenset({"certified", "due"})


class ForeshadowValidationError(ValueError):
    """伏笔提案未通过确定性校验。"""


class ForeshadowRejectedError(ValueError):
    """评审未过阈值，伏笔不得写入账本。"""


class ForeshadowAssessor(Protocol):
    """第二个评审角色。不得直接修改 GameState。"""

    def assess(self, proposal: ForeshadowProposal) -> ForeshadowAssessment:
        """对未认证提案打分。"""
        ...


def select_due_foreshadows(state: GameState) -> tuple[ForeshadowRecord, ...]:
    """当前回合必须响应的认证伏笔。"""
    turn = state.world.core.turn
    return tuple(
        record
        for record in state.foreshadows.records
        if record.status in _ACTIVE_STATUSES and record.due_turn <= turn
    )


def mark_foreshadows_due(
    state: GameState,
    due: Sequence[ForeshadowRecord],
) -> GameState:
    """把到期记录标为 due，不增加世界版本。"""
    due_ids = {record.id for record in due}
    if not due_ids:
        return state
    records = tuple(
        replace(record, status="due") if record.id in due_ids else record
        for record in state.foreshadows.records
    )
    return replace(state, foreshadows=replace(state.foreshadows, records=records))


def select_payoff_seed(
    state: GameState,
    pool: Sequence[SeedEvent],
    due: Sequence[ForeshadowRecord],
) -> SeedEvent:
    """优先选带匹配标签且当前合格的事件；否则用核心后备回收。"""
    needed = {tag for record in due for tag in record.payoff_tags}
    matching = [
        seed
        for seed in pool
        if is_seed_eligible(state, seed) and needed.intersection(seed.tags)
    ]
    if matching:
        matching.sort(key=lambda seed: (-seed.weight, seed.id))
        return matching[0]
    return FORESHADOW_PAYOFF


def build_prepare_candidates(
    state: GameState,
    pool: Sequence[SeedEvent],
    rng: RandomSource,
    *,
    max_candidates: int = 3,
) -> tuple[SeedEvent, ...]:
    """构造本回合候选。到期时回收事件必进 2–3 条，其余仍可为日常。"""
    due = select_due_foreshadows(state)
    if not due:
        return select_candidate_seeds(state, pool, rng, max_candidates=max_candidates)

    payoff = select_payoff_seed(state, pool, due)
    others = tuple(seed for seed in pool if seed.id != payoff.id)
    extra: tuple[SeedEvent, ...]
    try:
        extra = select_candidate_seeds(
            state,
            others,
            rng,
            max_candidates=max(0, max_candidates - 1),
        )
    except NoEligibleSeedError:
        extra = ()
    return _shuffle((payoff, *extra), rng)


def _shuffle(
    items: tuple[SeedEvent, ...],
    rng: RandomSource,
) -> tuple[SeedEvent, ...]:
    """用注入随机源打乱顺序，让无 AI 时也不总是锁回收。"""
    values = list(items)
    for index in range(len(values) - 1, 0, -1):
        swap_with = int(rng.random() * (index + 1))
        values[index], values[swap_with] = values[swap_with], values[index]
    return tuple(values)


def resolve_matching_foreshadows(state: GameState, seed: SeedEvent) -> GameState:
    """本回合事件若匹配到期/认证伏笔标签，或为后备回收，则标为 resolved。"""
    updated: list[ForeshadowRecord] = []
    changed = False
    for record in state.foreshadows.records:
        if record.status not in _ACTIVE_STATUSES:
            updated.append(record)
            continue
        if _seed_pays_record(seed, record):
            updated.append(replace(record, status="resolved"))
            changed = True
        else:
            updated.append(record)
    if not changed:
        return state
    return replace(
        state,
        foreshadows=replace(state.foreshadows, records=tuple(updated)),
    )


def certify_foreshadow(
    state: GameState,
    proposal: ForeshadowProposal,
    assessment: ForeshadowAssessment,
    policy: ForeshadowPolicy | None = None,
) -> GameState:
    """确定性校验并写入隐藏账本。不推进年份或状态版本。"""
    policy = policy or default_foreshadow_policy()
    source_turn, _choice_id = _source_from_chronicle(state, proposal)
    _validate_due_turn(source_turn, proposal.proposed_due_turn, policy)
    _reject_duplicates(state, proposal)
    _ensure_active_capacity(state, policy)
    _ensure_assessment_passes(assessment, policy)

    record = ForeshadowRecord(
        id=_next_foreshadow_id(state, source_turn, proposal.source_event_id),
        source_event_id=proposal.source_event_id,
        source_turn=source_turn,
        content=proposal.content,
        payoff_tags=proposal.payoff_tags,
        due_turn=proposal.proposed_due_turn,
        status="certified",
        assessment=assessment,
    )
    book = state.foreshadows
    new_book = ForeshadowBook(
        records=(*book.records, record),
        max_active=book.max_active or policy.max_active,
    )
    return replace(state, foreshadows=new_book)


def try_certify_foreshadow(
    state: GameState,
    proposal: ForeshadowProposal,
    assessor: ForeshadowAssessor,
    policy: ForeshadowPolicy | None = None,
) -> GameState:
    """评审并尝试认证。失败时保留原状态，不中断回合。"""
    try:
        assessment = assessor.assess(proposal)
        return certify_foreshadow(state, proposal, assessment, policy)
    except (ForeshadowValidationError, ForeshadowRejectedError, Exception):
        return state


def _seed_pays_record(seed: SeedEvent, record: ForeshadowRecord) -> bool:
    if seed.id == FORESHADOW_PAYOFF_ID:
        return True
    return bool(set(seed.tags).intersection(record.payoff_tags))


def _source_from_chronicle(
    state: GameState,
    proposal: ForeshadowProposal,
) -> tuple[int, str | None]:
    matches = [
        entry for entry in state.chronicle if entry.event_id == proposal.source_event_id
    ]
    if not matches:
        raise ForeshadowValidationError(
            f"source event {proposal.source_event_id!r} is not in the chronicle"
        )
    latest = matches[-1]
    if (
        proposal.source_choice_id is not None
        and latest.choice_id != proposal.source_choice_id
    ):
        raise ForeshadowValidationError(
            "source_choice_id does not match the chronicle entry"
        )
    return latest.turn, latest.choice_id


def _validate_due_turn(
    source_turn: int,
    due_turn: int,
    policy: ForeshadowPolicy,
) -> None:
    latest = min(source_turn + policy.max_due_offset, MAX_TURNS)
    if due_turn <= source_turn or due_turn > latest:
        raise ForeshadowValidationError(
            f"due_turn must be between {source_turn + 1} and {latest}"
        )


def _reject_duplicates(state: GameState, proposal: ForeshadowProposal) -> None:
    for record in state.foreshadows.records:
        if record.status not in _ACTIVE_STATUSES:
            continue
        if (
            record.source_event_id == proposal.source_event_id
            and record.content == proposal.content
        ):
            raise ForeshadowValidationError("duplicate active foreshadow")


def _ensure_active_capacity(state: GameState, policy: ForeshadowPolicy) -> None:
    active = sum(
        1 for record in state.foreshadows.records if record.status in _ACTIVE_STATUSES
    )
    limit = state.foreshadows.max_active or policy.max_active
    if active >= limit:
        raise ForeshadowValidationError("active foreshadow limit reached")


def _ensure_assessment_passes(
    assessment: ForeshadowAssessment,
    policy: ForeshadowPolicy,
) -> None:
    if assessment.recommendation != "accept":
        raise ForeshadowRejectedError("assessment recommendation is not accept")
    if assessment.total_score < policy.min_total_score:
        raise ForeshadowRejectedError("assessment total_score below threshold")
    if assessment.world_consistency < policy.min_world_consistency:
        raise ForeshadowRejectedError("assessment world_consistency below threshold")
    if assessment.payoff_feasibility < policy.min_payoff_feasibility:
        raise ForeshadowRejectedError("assessment payoff_feasibility below threshold")


def _next_foreshadow_id(
    state: GameState,
    source_turn: int,
    source_event_id: str,
) -> str:
    ordinal = len(state.foreshadows.records) + 1
    return f"foreshadow.{source_turn}.{ordinal}.{source_event_id}"
