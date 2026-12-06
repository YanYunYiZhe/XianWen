"""新版基础内容与开局初始化测试。"""

import random

from xianwen.core import (
    BASE_LOCATIONS,
    BASE_SEEDS,
    is_seed_eligible,
    new_game,
    select_candidate_seeds,
    start_new_game,
)


def test_legacy_new_game_is_unchanged() -> None:
    state = new_game()

    assert state.year == 1
    assert state.cultivation == 0
    assert state.ended is False


def test_start_new_game_places_player_in_village() -> None:
    state = start_new_game()

    assert state.player.location_id == "base.village"
    assert state.player.cultivation == 0
    assert state.world.core.year == 1
    assert state.world.core.turn == 1
    assert state.world.core.worldline_id == "base.main"
    assert state.world.core.worldline_stage == "opening"
    assert state.chronicle == ()
    assert state.pending is None


def test_start_new_game_registers_base_locations() -> None:
    state = start_new_game()
    location_ids = {location.id for location in state.world.dynamic.locations}

    assert location_ids == {"base.village", "base.secret_realm"}
    assert {location.id for location in BASE_LOCATIONS} == location_ids


def test_base_library_lists_the_scheduled_seeds() -> None:
    seed_ids = [seed.id for seed in BASE_SEEDS]

    assert seed_ids == [
        "base.morning_training",
        "base.village_well_gossip",
        "base.north_mountain_path",
        "base.spirit_mine",
        "base.secret_realm_mist",
        "base.tide.surge",
        "base.tide.return",
        "base.tide.ebb",
        "base.village_rope",
        "base.breathing_refinement",
        "base.realm_stone_echo",
        "base.tide_silt",
    ]
    for seed in BASE_SEEDS:
        assert 2 <= len(seed.choices) <= 4
        assert seed.conditions == ()
        assert seed.fallback_scene_text.strip()
        assert seed.source_plugin_id is None


def test_new_game_village_seeds_are_eligible() -> None:
    state = start_new_game()
    eligible_ids = {seed.id for seed in BASE_SEEDS if is_seed_eligible(state, seed)}

    assert eligible_ids == {
        "base.morning_training",
        "base.village_well_gossip",
        "base.north_mountain_path",
        "base.spirit_mine",
    }


def test_new_game_candidates_exclude_secret_realm() -> None:
    state = start_new_game()

    chosen = select_candidate_seeds(state, BASE_SEEDS, random.Random(0))
    village_ids = {
        "base.morning_training",
        "base.village_well_gossip",
        "base.north_mountain_path",
        "base.spirit_mine",
    }

    assert len(chosen) == 3
    assert {seed.id for seed in chosen} <= village_ids
