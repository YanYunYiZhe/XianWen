"""候选种子筛选测试。"""

import random
from dataclasses import replace

import pytest

from xianwen.core import (
    ChronicleEntry,
    Condition,
    GameState,
    NarrativeBrief,
    NoEligibleSeedError,
    PlayerFlag,
    PlayerState,
    SeedChoice,
    SeedEvent,
    StateRequirement,
    create_initial_world,
    is_seed_eligible,
    select_candidate_seeds,
)


def _make_seed(
    seed_id: str = "base.morning_training",
    *,
    worldline_id: str | None = None,
    stage: str | None = None,
    location_ids: tuple[str, ...] = (),
    required_state: StateRequirement | None = None,
    conditions: tuple[Condition, ...] = (),
    weight: int = 1,
    time_slots: tuple[str, ...] = (),
) -> SeedEvent:
    """构造一条用于筛选测试的种子。"""
    return SeedEvent(
        id=seed_id,
        category="daily",
        fallback_scene_text="测试场景",
        ai_prompt="测试提示",
        narrative_brief=NarrativeBrief(
            premise="测试剧情",
            tone="平静",
            required_beats=("交代情境",),
            allowed_improvisation=("风声",),
            forbidden_content=("不能修改效果",),
        ),
        choices=(
            SeedChoice(
                id="stay",
                fallback_label="留下",
                result_hint="你决定留下。",
                fallback_result_text="你留了下来。",
            ),
            SeedChoice(
                id="leave",
                fallback_label="离开",
                result_hint="你决定离开。",
                fallback_result_text="你离开了。",
            ),
        ),
        worldline_id=worldline_id,
        stage=stage,
        location_ids=location_ids,
        required_state=required_state,
        conditions=conditions,
        weight=weight,
        time_slots=time_slots,
    )


def _make_state(
    *,
    location_id: str | None = "base.wilds",
    cultivation: int = 0,
    flags: tuple[PlayerFlag, ...] = (),
    year: int = 1,
    worldline_id: str = "base.main",
    worldline_stage: str = "opening",
) -> GameState:
    """构造一条用于筛选测试的局状态。"""
    world = create_initial_world(
        worldline_id=worldline_id,
        worldline_stage=worldline_stage,
    )
    if year != world.core.year:
        world = replace(world, core=replace(world.core, year=year, turn=year))
    return GameState(
        player=PlayerState(
            cultivation=cultivation,
            location_id=location_id,
            flags=flags,
        ),
        world=world,
    )


def _with_history(state: GameState, *played: tuple[str, int]) -> GameState:
    entries = tuple(
        ChronicleEntry(
            id=f"chronicle.{turn}.{event_id}",
            turn=turn,
            year=turn,
            event_id=event_id,
            choice_id="stay",
            location_id=state.player.location_id,
            involved_character_ids=(),
            summary="已完成选择",
            applied_effects=(),
            summary_source="fallback",
        )
        for event_id, turn in played
    )
    return replace(state, chronicle=entries)


def test_wrong_worldline_is_not_eligible() -> None:
    seed = _make_seed(worldline_id="base.other")

    assert is_seed_eligible(_make_state(), seed) is False


def test_unrestricted_worldline_is_eligible() -> None:
    seed = _make_seed(worldline_id=None)

    assert is_seed_eligible(_make_state(), seed) is True


def test_wrong_stage_is_not_eligible() -> None:
    seed = _make_seed(worldline_id="base.main", stage="climax")

    assert is_seed_eligible(_make_state(), seed) is False


def test_wrong_location_is_not_eligible() -> None:
    seed = _make_seed(location_ids=("base.secret_realm",))

    assert is_seed_eligible(_make_state(), seed) is False


def test_unrestricted_location_is_eligible_without_player_location() -> None:
    seed = _make_seed(location_ids=())

    assert is_seed_eligible(_make_state(location_id=None), seed) is True


def test_required_location_is_not_eligible_without_player_location() -> None:
    seed = _make_seed(location_ids=("base.wilds",))

    assert is_seed_eligible(_make_state(location_id=None), seed) is False


def test_low_cultivation_is_not_eligible() -> None:
    seed = _make_seed(required_state=StateRequirement(min_cultivation=5))

    assert is_seed_eligible(_make_state(cultivation=0), seed) is False


def test_matching_cultivation_and_location_are_eligible() -> None:
    seed = _make_seed(
        worldline_id="base.main",
        location_ids=("base.wilds",),
        required_state=StateRequirement(min_cultivation=0, min_year=1),
    )

    assert is_seed_eligible(_make_state(), seed) is True


def test_missing_required_flag_is_not_eligible() -> None:
    seed = _make_seed(required_state=StateRequirement(required_flags=("enlightened",)))

    assert is_seed_eligible(_make_state(), seed) is False


def test_forbidden_flag_is_not_eligible() -> None:
    seed = _make_seed(required_state=StateRequirement(forbidden_flags=("wounded",)))
    state = _make_state(flags=(PlayerFlag(key="wounded", value=True),))

    assert is_seed_eligible(state, seed) is False


def test_unknown_conditions_are_not_eligible() -> None:
    seed = _make_seed(
        conditions=(
            Condition(kind="item", target="base.token", operator="has", value=True),
        ),
    )

    assert is_seed_eligible(_make_state(), seed) is False


def test_select_excludes_ineligible_seeds() -> None:
    seeds = (
        _make_seed("base.morning_training"),
        _make_seed("base.secret_realm", location_ids=("base.secret_realm",)),
        _make_seed(
            "base.sect_task",
            required_state=StateRequirement(min_cultivation=5),
        ),
    )

    chosen = select_candidate_seeds(_make_state(), seeds, random.Random(0))

    assert [seed.id for seed in chosen] == ["base.morning_training"]


def test_select_includes_base_and_generated_seeds() -> None:
    seeds = (
        _make_seed("base.morning_training"),
        _make_seed("ai.run.1"),
    )

    chosen = select_candidate_seeds(_make_state(), seeds, random.Random(0))

    assert {seed.id for seed in chosen} == {"base.morning_training", "ai.run.1"}


def test_unplayed_events_take_priority_without_filling_with_old_events() -> None:
    seeds = tuple(_make_seed(f"base.{name}") for name in ("a", "b", "c"))
    state = _with_history(_make_state(), ("base.a", 1), ("base.b", 2))

    chosen = select_candidate_seeds(state, seeds, random.Random(0))

    assert [seed.id for seed in chosen] == ["base.c"]


def test_oldest_played_event_is_used_when_all_eligible_events_were_played() -> None:
    seeds = tuple(_make_seed(f"base.{name}") for name in ("a", "b", "c"))
    state = _with_history(_make_state(), ("base.a", 1), ("base.b", 2), ("base.c", 3))

    chosen = select_candidate_seeds(state, seeds, random.Random(0))

    assert [seed.id for seed in chosen] == ["base.a"]


def test_recent_replay_updates_last_played_turn() -> None:
    seeds = (_make_seed("base.a"), _make_seed("base.b"))
    state = _with_history(_make_state(), ("base.a", 1), ("base.b", 2), ("base.a", 3))

    chosen = select_candidate_seeds(state, seeds, random.Random(0))

    assert [seed.id for seed in chosen] == ["base.b"]


def test_unplayed_event_at_other_location_does_not_block_fallback() -> None:
    seeds = (
        _make_seed("base.a"),
        _make_seed("base.b", location_ids=("base.secret_realm",)),
    )
    state = _with_history(_make_state(), ("base.a", 1))

    chosen = select_candidate_seeds(state, seeds, random.Random(0))

    assert [seed.id for seed in chosen] == ["base.a"]


def test_unplayed_generated_event_enters_same_priority_pool() -> None:
    seeds = (_make_seed("base.a"), _make_seed("gen.event.1.1"))
    state = _with_history(_make_state(), ("base.a", 1))

    chosen = select_candidate_seeds(state, seeds, random.Random(0))

    assert [seed.id for seed in chosen] == ["gen.event.1.1"]


def test_same_rng_seed_returns_same_candidates() -> None:
    seeds = (
        _make_seed("base.a", weight=1),
        _make_seed("base.b", weight=1),
        _make_seed("base.c", weight=1),
        _make_seed("base.d", weight=1),
    )
    state = _make_state()

    first = select_candidate_seeds(state, seeds, random.Random(0))
    second = select_candidate_seeds(state, seeds, random.Random(0))

    assert [seed.id for seed in first] == [seed.id for seed in second]
    assert len(first) == 3


def test_time_slot_filters_and_zero_weight_is_not_drawn() -> None:
    state = _make_state()
    state = replace(
        state,
        world=replace(state.world, core=replace(state.world.core, time_slot="morning")),
    )
    seeds = (
        _make_seed("base.morning_training", weight=1),
        _make_seed("base.night_talk", weight=1, time_slots=("night",)),
        _make_seed("base.idle", weight=0),
    )

    chosen = select_candidate_seeds(state, seeds, random.Random(0))

    assert [seed.id for seed in chosen] == ["base.morning_training"]


def test_empty_time_slots_match_any_slot() -> None:
    seed = _make_seed(time_slots=())
    state = _make_state()
    state = replace(
        state,
        world=replace(state.world, core=replace(state.world.core, time_slot="night")),
    )

    assert is_seed_eligible(state, seed) is True


def test_unknown_time_slot_is_not_eligible() -> None:
    seed = _make_seed(time_slots=("noon",))

    assert is_seed_eligible(_make_state(), seed) is False


def test_only_zero_weight_seeds_raise() -> None:
    seeds = (_make_seed("base.idle", weight=0),)

    with pytest.raises(NoEligibleSeedError, match="no eligible seed"):
        select_candidate_seeds(_make_state(), seeds, random.Random(0))


def test_no_eligible_seed_raises() -> None:
    seeds = (_make_seed("base.secret_realm", location_ids=("base.secret_realm",)),)

    with pytest.raises(NoEligibleSeedError, match="no eligible seed"):
        select_candidate_seeds(_make_state(), seeds, random.Random(0))
