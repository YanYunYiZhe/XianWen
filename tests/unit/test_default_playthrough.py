"""默认事件池走完十年。不传入 seeds，也不改规则。"""

from random import Random

import pytest

from xianwen.core import (
    ENDING_INITIATED,
    ENDING_MUNDANE,
    GameEndedError,
    prepare_turn,
    start_new_game,
    submit_choice,
)

VILLAGE = "base.village"
REALM = "base.secret_realm"
MAIN = "base.main"
TIDE = "base.spirit_tide"
MINE_SUMMARY = "北矿三年未顾，矿口又塌了一截。"


def _play(state, rng_seed: int, choice_id: str):
    """用默认事件池锁定一年，并提交指定选项。"""
    prepared = prepare_turn(state, Random(rng_seed))
    assert prepared.pending is not None
    assert 2 <= len(prepared.pending.choices) <= 4
    result = submit_choice(
        prepared,
        prepared.pending.seed_id,
        choice_id,
        prepared.pending.prepared_version,
    )
    return prepared, result.state


def test_default_pool_retreat_path_reaches_mundane_ending() -> None:
    state = start_new_game(world_seed=0)
    expected = (
        (1, MAIN, "opening", "base.north_mountain_path", "go_north", REALM, 0),
        (
            2,
            MAIN,
            "opening",
            "base.secret_realm_mist",
            "retreat_before_dark",
            VILLAGE,
            0,
        ),
        (3, TIDE, "surge", "base.tide.surge", "avoid_and_return", VILLAGE, 0),
        (4, MAIN, "opening", "base.north_mountain_path", "go_north", REALM, 0),
        (
            5,
            MAIN,
            "opening",
            "base.secret_realm_mist",
            "retreat_before_dark",
            VILLAGE,
            0,
        ),
        (6, TIDE, "surge", "base.tide.return", "leave_the_return", VILLAGE, 0),
        (7, MAIN, "opening", "base.north_mountain_path", "go_north", REALM, 0),
        (
            8,
            MAIN,
            "opening",
            "base.secret_realm_mist",
            "retreat_before_dark",
            VILLAGE,
            0,
        ),
        (9, MAIN, "opening", "base.north_mountain_path", "go_north", REALM, 0),
        (10, TIDE, "surge", "base.tide.ebb", "return_before_ebb", VILLAGE, 0),
    )

    for year, line, stage, seed_id, choice_id, location_id, cultivation in expected:
        prepared, state = _play(state, 5, choice_id)
        assert prepared.pending is not None
        assert prepared.world.core.year == year
        assert prepared.world.core.worldline_id == line
        assert prepared.world.core.worldline_stage == stage
        assert prepared.pending.seed_id == seed_id
        assert state.player.location_id == location_id
        assert state.player.cultivation == cultivation

    assert state.ended is True
    assert state.ending_id == ENDING_MUNDANE
    assert len(state.chronicle) == 13
    mine_lines = [
        entry
        for entry in state.chronicle
        if entry.event_id == "core.spirit_mine.advance"
    ]
    assert [entry.year for entry in mine_lines] == [3, 6, 10]
    assert {entry.summary for entry in mine_lines} == {MINE_SUMMARY}
    with pytest.raises(GameEndedError):
        prepare_turn(state, Random(5))


def test_default_pool_training_path_reaches_initiated_ending() -> None:
    gains = {
        "base.morning_training": "hold_stance",
        "base.tide.surge": "enter_the_tide",
        "base.tide.return": "step_into_the_return",
        "base.tide.ebb": "take_the_last_tide",
    }
    seeds = {
        1: "base.morning_training",
        2: "base.morning_training",
        3: "base.tide.surge",
        4: "base.morning_training",
        5: "base.morning_training",
        6: "base.tide.return",
        7: "base.morning_training",
        8: "base.morning_training",
        9: "base.morning_training",
        10: "base.tide.ebb",
    }
    state = start_new_game(world_seed=0)

    for year in range(1, 11):
        prepared = prepare_turn(state, Random(1))
        assert prepared.pending is not None
        assert prepared.pending.seed_id == seeds[year]
        assert 2 <= len(prepared.pending.choices) <= 4
        state = submit_choice(
            prepared,
            prepared.pending.seed_id,
            gains[prepared.pending.seed_id],
            prepared.pending.prepared_version,
        ).state
        assert state.player.location_id == VILLAGE
        assert state.player.cultivation == year

    assert state.ended is True
    assert state.ending_id == ENDING_INITIATED
    assert state.player.cultivation == 10


def test_staying_in_the_realm_keeps_the_mist_through_year_four() -> None:
    state = start_new_game(world_seed=0)
    steps = (
        (1, "base.north_mountain_path", "go_north", REALM, 0),
        (2, "base.secret_realm_mist", "follow_stone_path", REALM, 1),
        (3, "base.tide.surge", "watch_from_the_bank", REALM, 1),
        (4, "base.secret_realm_mist", "follow_stone_path", REALM, 2),
    )

    for year, seed_id, choice_id, location_id, cultivation in steps:
        prepared, state = _play(state, 5, choice_id)
        assert prepared.pending is not None
        assert prepared.world.core.year == year
        assert prepared.pending.seed_id == seed_id
        assert state.player.location_id == location_id
        assert state.player.cultivation == cultivation
