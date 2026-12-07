"""基础扩展事件的可达门槛、实际效果和存档回归。"""

from dataclasses import replace

import pytest

from xianwen.core import (
    BASE_SEEDS,
    make_turn_rng,
    prepare_turn,
    start_new_game,
    submit_choice,
)
from xianwen.core.events.selection import is_seed_eligible
from xianwen.web.save import dump_save, load_save

CASES = (
    (
        "base.village_rope",
        2,
        0,
        "base.village",
        (("steady_the_rope", 1), ("pull_by_force", -1), ("leave_the_well", 0)),
    ),
    (
        "base.breathing_refinement",
        4,
        2,
        "base.village",
        (("rebuild_the_rhythm", 2), ("force_the_cycle", -1), ("pause_the_practice", 0)),
    ),
    (
        "base.realm_stone_echo",
        5,
        0,
        "base.secret_realm",
        (
            ("listen_on_the_ledge", 2),
            ("reach_into_the_crack", -1),
            ("return_from_the_ledge", 0),
        ),
    ),
    (
        "base.tide_silt",
        4,
        0,
        "base.village",
        (("clear_the_waterway", 1), ("grasp_the_residue", -1), ("avoid_the_silt", 0)),
    ),
)


def _state(year, cultivation, location):
    state = start_new_game()
    return replace(
        state,
        player=replace(state.player, cultivation=cultivation, location_id=location),
        world=replace(
            state.world, core=replace(state.world.core, year=year, turn=year)
        ),
    )


@pytest.mark.parametrize("seed_id,year,minimum,location,choices", CASES)
def test_new_event_requires_its_location_and_progress(
    seed_id, year, minimum, location, choices
):
    seed = next(seed for seed in BASE_SEEDS if seed.id == seed_id)
    state = _state(year, minimum, location)
    assert is_seed_eligible(state, seed)
    assert not is_seed_eligible(_state(year - 1, minimum, location), seed)
    other = "base.secret_realm" if location == "base.village" else "base.village"
    assert not is_seed_eligible(_state(year, minimum, other), seed)
    if minimum:
        assert not is_seed_eligible(_state(year, minimum - 1, location), seed)


@pytest.mark.parametrize("seed_id,year,minimum,location,choices", CASES)
def test_each_choice_applies_real_effect_and_survives_reload(
    seed_id, year, minimum, location, choices
):
    seed = next(seed for seed in BASE_SEEDS if seed.id == seed_id)
    for choice_id, change in choices:
        # Start with enough cultivation to distinguish the cost from the zero floor.
        state = _state(year, 3, location)
        prepared = prepare_turn(state, make_turn_rng(state), seeds=(seed,))
        pending = prepared.pending
        assert pending is not None and pending.seed_id == seed_id
        assert load_save(dump_save(prepared)) == prepared
        result = submit_choice(
            prepared, seed_id, choice_id, pending.prepared_version, seeds=(seed,)
        )
        assert state.player.cultivation == 3
        assert result.state.player.cultivation == 3 + change
        entry = result.state.chronicle[-1]
        assert entry.event_id == seed_id and entry.choice_id == choice_id
        assert (
            sum(
                effect.amount or 0
                for effect in entry.applied_effects
                if effect.effect_type == "cultivation_delta"
            )
            == change
        )
        assert result.state.pending is None
        if choice_id == "return_from_the_ledge":
            assert result.state.player.location_id == "base.village"
        else:
            assert result.state.player.location_id == location
        assert load_save(dump_save(result.state)) == result.state


@pytest.mark.parametrize("year", [3, 6, 10])
def test_new_content_does_not_override_tide_schedule(year):
    state = _state(year, 3, "base.village")
    prepared = prepare_turn(state, make_turn_rng(state))
    assert prepared.pending is not None
    assert (
        prepared.pending.seed_id
        == {3: "base.tide.surge", 6: "base.tide.return", 10: "base.tide.ebb"}[year]
    )


def test_silt_event_closes_after_ninth_year():
    seed = next(seed for seed in BASE_SEEDS if seed.id == "base.tide_silt")
    assert is_seed_eligible(_state(9, 0, "base.village"), seed)
    assert not is_seed_eligible(_state(10, 0, "base.village"), seed)


@pytest.mark.parametrize(
    "seed_id,year,location,choice_id",
    [
        ("base.village_rope", 2, "base.village", "pull_by_force"),
        ("base.realm_stone_echo", 5, "base.secret_realm", "reach_into_the_crack"),
        ("base.tide_silt", 4, "base.village", "grasp_the_residue"),
    ],
)
def test_zero_cultivation_risk_text_matches_actual_floor(
    seed_id, year, location, choice_id
):
    seed = next(seed for seed in BASE_SEEDS if seed.id == seed_id)
    choice = next(choice for choice in seed.choices if choice.id == choice_id)
    state = _state(year, 0, location)
    prepared = prepare_turn(state, make_turn_rng(state), seeds=(seed,))
    result = submit_choice(
        prepared, seed_id, choice_id, prepared.pending.prepared_version, seeds=(seed,)
    )
    assert result.state.player.cultivation == 0
    assert (
        sum(
            effect.amount or 0
            for effect in result.state.chronicle[-1].applied_effects
            if effect.effect_type == "cultivation_delta"
        )
        == 0
    )
    assert "-1" not in result.result_text
    assert "-1" not in choice.result_hint
    assert load_save(dump_save(result.state)) == result.state


@pytest.mark.parametrize("cultivation,actual_change", [(0, 0), (1, -1), (2, -1)])
def test_silt_residue_risk_uses_neutral_story_and_actual_effect(
    cultivation, actual_change
):
    seed = next(seed for seed in BASE_SEEDS if seed.id == "base.tide_silt")
    choice = next(choice for choice in seed.choices if choice.id == "grasp_the_residue")
    state = _state(4, cultivation, "base.village")
    prepared = prepare_turn(state, make_turn_rng(state), seeds=(seed,))
    result = submit_choice(
        prepared, seed.id, choice.id, prepared.pending.prepared_version, seeds=(seed,)
    )
    assert result.state.player.cultivation - cultivation == actual_change
    entry = result.state.chronicle[-1]
    assert (
        sum(
            effect.amount or 0
            for effect in entry.applied_effects
            if effect.effect_type == "cultivation_delta"
        )
        == actual_change
    )
    assert "散去残息" in result.result_text
    assert "停手调息" in result.result_text
    for text in (result.result_text, choice.result_hint):
        assert "原本的积累" not in text
        assert "损耗" not in text
        assert "-1" not in text
    assert load_save(dump_save(result.state)) == result.state
