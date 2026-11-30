"""准备当前回合测试。"""

import random

from xianwen.core import (
    BASE_SEEDS,
    prepare_turn,
    start_new_game,
)


def _seed_by_id(seed_id: str):
    for seed in BASE_SEEDS:
        if seed.id == seed_id:
            return seed
    raise AssertionError(f"missing seed {seed_id}")


def test_prepare_turn_locks_a_village_event() -> None:
    state = prepare_turn(start_new_game(), random.Random(0))

    assert state.pending is not None
    assert state.pending.seed_id in {
        "base.morning_training",
        "base.village_well_gossip",
        "base.north_mountain_path",
        "base.spirit_mine",
    }
    assert state.pending.seed_id not in {
        "base.secret_realm_mist",
        "base.tide.surge",
        "base.tide.return",
        "base.tide.ebb",
    }
    assert state.pending.scene_text
    assert 2 <= len(state.pending.choices) <= 4
    assert state.pending.prepared_version == state.world.core.state_version


def test_prepare_turn_uses_fallback_text() -> None:
    state = prepare_turn(start_new_game(), random.Random(0))
    assert state.pending is not None
    seed = _seed_by_id(state.pending.seed_id)

    assert state.pending.scene_text == seed.fallback_scene_text
    assert [choice.choice_id for choice in state.pending.choices] == [
        choice.id for choice in seed.choices
    ]


def test_prepare_turn_does_not_advance_year_or_cultivation() -> None:
    started = start_new_game()
    prepared = prepare_turn(started, random.Random(0))

    assert prepared.player.cultivation == started.player.cultivation
    assert prepared.world.core.year == started.world.core.year
    assert prepared.world.core.turn == started.world.core.turn
    assert prepared.world.core.state_version == started.world.core.state_version


def test_prepare_turn_is_idempotent() -> None:
    first = prepare_turn(start_new_game(), random.Random(0))
    second = prepare_turn(first, random.Random(99))

    assert second is first
    assert second.pending == first.pending


def test_same_rng_locks_the_same_event() -> None:
    first = prepare_turn(start_new_game(world_seed=7), random.Random(3))
    second = prepare_turn(start_new_game(world_seed=7), random.Random(3))

    assert first.pending is not None
    assert second.pending is not None
    assert first.pending.seed_id == second.pending.seed_id
    assert first.pending.scene_text == second.pending.scene_text
