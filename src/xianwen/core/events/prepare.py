"""准备当前回合：筛选候选、锁定一条事件、生成展示文字。

不推进年份，不应用效果。已有待选回合时原样返回，避免刷新重新抽签。
传入 TurnGenerator 时先校验叙事与内容提案；失败则回退，不中断回合。
"""

from collections.abc import Sequence
from dataclasses import replace
from random import Random

from xianwen.core.events.base_content import (
    TIDE_BY_YEAR,
    TIDE_STAGE,
    TIDE_WORLDLINE_ID,
    TIDE_YEARS,
)
from xianwen.core.events.context import build_world_context
from xianwen.core.events.endings import GameEndedError
from xianwen.core.events.foreshadow import (
    build_prepare_candidates,
    mark_foreshadows_due,
    select_due_foreshadows,
    select_payoff_seed,
)
from xianwen.core.events.narrative import (
    RenderedEvent,
    render_fallback_event,
    validate_narrative_draft,
)
from xianwen.core.events.pool import collect_seed_pool
from xianwen.core.events.seed import SeedEvent, seed_fingerprint
from xianwen.core.events.selection import (
    NoEligibleSeedError,
    RandomSource,
    is_seed_eligible,
)
from xianwen.core.events.turn_generator import TurnGenerator, WorldContextReceiver
from xianwen.core.generation.commit import commit_generated_content
from xianwen.core.generation.models import (
    ContentGenerationPolicy,
    default_content_generation_policy,
)
from xianwen.core.generation.validation import validate_content_generation
from xianwen.core.state.game_state import GameState
from xianwen.core.state.pending import PendingChoice, PendingTurn
from xianwen.core.state.world_state import (
    DEFAULT_WORLDLINE_ID,
    DEFAULT_WORLDLINE_STAGE,
    WorldSnapshot,
    switch_worldline,
)


def make_turn_rng(state: GameState) -> Random:
    """用世界种子和当前回合构造可复现随机源。"""
    return Random(f"{state.world.core.world_seed}:{state.world.core.turn}")


def prepare_turn(
    state: GameState,
    rng: RandomSource,
    seeds: Sequence[SeedEvent] | None = None,
    generator: TurnGenerator | None = None,
    policy: ContentGenerationPolicy | None = None,
) -> GameState:
    """锁定本回合事件。已锁定则不重抽，也不再次调用生成器。"""
    if state.ended:
        raise GameEndedError("ended game cannot prepare a new turn")

    if state.pending is not None:
        return state

    state = _align_scheduled_worldline(state)
    pool = collect_seed_pool(state, seeds)
    due = select_due_foreshadows(state)
    due_ids: tuple[str, ...] = ()
    payoff_seed_id = None
    if due:
        state = mark_foreshadows_due(state, due)
        due_ids = tuple(record.id for record in due)
        payoff_seed_id = select_payoff_seed(state, pool, due).id
    candidates = _candidates_for_year(state, pool, rng)
    if isinstance(generator, WorldContextReceiver):
        try:
            generator.set_world_context(build_world_context(state, candidates))
        except Exception:
            generator = None
    rendered = _render_narrative(generator, candidates)
    world = state.world
    if generator is not None:
        locked = _candidate_by_id(candidates, rendered.seed_id)
        world = _try_commit_generated_content(
            generator,
            locked,
            world,
            policy or default_content_generation_policy(),
        )
    pending = _pending_from_rendered(
        rendered,
        seed=_candidate_by_id(candidates, rendered.seed_id),
        prepared_version=world.core.state_version,
        due_foreshadow_ids=due_ids,
        payoff_seed_id=payoff_seed_id,
    )
    return replace(state, world=world, pending=pending)


def _align_scheduled_worldline(state: GameState) -> GameState:
    """按年份把世界线拨到灵潮或主线。年份和回合不动。"""
    if state.world.core.year in TIDE_YEARS:
        worldline_id = TIDE_WORLDLINE_ID
        worldline_stage = TIDE_STAGE
    else:
        worldline_id = DEFAULT_WORLDLINE_ID
        worldline_stage = DEFAULT_WORLDLINE_STAGE
    world = switch_worldline(
        state.world,
        worldline_id=worldline_id,
        worldline_stage=worldline_stage,
    )
    if world is state.world:
        return state
    return replace(state, world=world)


def _candidates_for_year(
    state: GameState,
    pool: Sequence[SeedEvent],
    rng: RandomSource,
) -> tuple[SeedEvent, ...]:
    """灵潮年只锁定重大事件。其他年份仍从合格池抽 2–3 条。"""
    scheduled = TIDE_BY_YEAR.get(state.world.core.year)
    if scheduled is None:
        return build_prepare_candidates(state, pool, rng)
    if not is_seed_eligible(state, scheduled):
        raise NoEligibleSeedError("scheduled tide event is not eligible")
    return (scheduled,)


def _render_narrative(
    generator: TurnGenerator | None,
    candidates: tuple[SeedEvent, ...],
) -> RenderedEvent:
    """校验叙事草稿；无生成器或失败时使用第一条候选的后备文本。"""
    fallback = render_fallback_event(candidates[0])
    if generator is None:
        return fallback
    try:
        draft = generator.generate_narrative(candidates)
        return validate_narrative_draft(draft, candidates)
    except Exception:
        return fallback


def _try_commit_generated_content(
    generator: TurnGenerator,
    seed: SeedEvent,
    world: WorldSnapshot,
    policy: ContentGenerationPolicy,
) -> WorldSnapshot:
    """校验并登记内容提案。失败时保留原世界，不推进版本。"""
    try:
        draft = generator.generate_content(seed)
        if draft is None:
            return world
        bundle = validate_content_generation(
            draft,
            world,
            policy,
            trusted_seed=seed,
            generator_version=_generator_version(generator),
        )
        committed = commit_generated_content(
            world,
            bundle,
            expected_version=world.core.state_version,
        )
        _record_content_result(generator, accepted=True)
        return committed
    except Exception:
        _record_content_result(generator, accepted=False)
        return world


def _record_content_result(generator: TurnGenerator, *, accepted: bool) -> None:
    try:
        callback = getattr(generator, "record_content_result", None)
        if callable(callback):
            callback(accepted)
    except Exception:
        pass  # 可选诊断绝不能影响登记结果或核心后备路径。


def _generator_version(generator: TurnGenerator) -> str:
    version = getattr(generator, "generator_version", "unknown")
    if not isinstance(version, str) or not version.strip():
        return "unknown"
    return version


def _candidate_by_id(
    candidates: tuple[SeedEvent, ...],
    seed_id: str,
) -> SeedEvent:
    for seed in candidates:
        if seed.id == seed_id:
            return seed
    raise RuntimeError(f"rendered seed {seed_id!r} missing from candidates")


def _pending_from_rendered(
    rendered: RenderedEvent,
    *,
    seed: SeedEvent,
    prepared_version: int,
    due_foreshadow_ids: tuple[str, ...],
    payoff_seed_id: str | None,
) -> PendingTurn:
    """把展示事件和本回到期伏笔写入待选回合。"""
    return PendingTurn(
        seed_id=rendered.seed_id,
        source_plugin_id=seed.source_plugin_id,
        seed_fingerprint=seed_fingerprint(seed),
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
        due_foreshadow_ids=due_foreshadow_ids,
        payoff_seed_id=payoff_seed_id,
    )
