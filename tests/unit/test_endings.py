"""十年上限与基础结局测试。"""

import random

import pytest

from xianwen.core import (
    BASE_SEEDS,
    ENDING_INITIATED,
    ENDING_MUNDANE,
    MAX_TURNS,
    GameEndedError,
    prepare_turn,
    start_new_game,
    submit_choice,
)


def _morning_seed():
    for seed in BASE_SEEDS:
        if seed.id == "base.morning_training":
            return seed
    raise AssertionError("missing morning training seed")


_TIDE_GAIN = {
    "base.tide.surge": "enter_the_tide",
    "base.tide.return": "step_into_the_return",
    "base.tide.ebb": "take_the_last_tide",
}
_TIDE_WATCH = {
    "base.tide.surge": "watch_from_the_bank",
    "base.tide.return": "watch_the_return",
    "base.tide.ebb": "watch_the_ebb",
}


def _choice_for(seed_id: str, choice_id: str) -> str:
    if seed_id not in _TIDE_GAIN:
        return choice_id
    if choice_id == "hold_stance":
        return _TIDE_GAIN[seed_id]
    return _TIDE_WATCH[seed_id]


def _play_once(state, choice_id: str):
    prepared = prepare_turn(state, random.Random(0), seeds=(_morning_seed(),))
    assert prepared.pending is not None
    return submit_choice(
        prepared,
        prepared.pending.seed_id,
        _choice_for(prepared.pending.seed_id, choice_id),
        prepared.pending.prepared_version,
        seeds=(_morning_seed(),),
    ).state


def _play_times(choice_id: str, times: int):
    state = start_new_game()
    for _ in range(times):
        state = _play_once(state, choice_id)
    return state


def test_ten_hold_stance_reaches_initiated_ending() -> None:
    state = _play_times("hold_stance", MAX_TURNS)

    assert state.ended is True
    assert state.ending_id == ENDING_INITIATED
    assert state.pending is None
    assert state.player.cultivation == MAX_TURNS
    assert len(state.chronicle) == MAX_TURNS + 3


def test_ten_rests_reach_mundane_ending() -> None:
    state = _play_times("rest_on_stone", MAX_TURNS)

    assert state.ended is True
    assert state.ending_id == ENDING_MUNDANE
    assert state.player.cultivation == 0
    assert len(state.chronicle) == MAX_TURNS + 3


def test_ninth_turn_has_not_ended() -> None:
    state = _play_times("hold_stance", MAX_TURNS - 1)

    assert state.ended is False
    assert state.ending_id is None
    assert state.world.core.turn == MAX_TURNS


def test_ended_game_rejects_prepare_and_submit() -> None:
    ended = _play_times("rest_on_stone", MAX_TURNS)

    with pytest.raises(GameEndedError):
        prepare_turn(ended, random.Random(0), seeds=(_morning_seed(),))

    with pytest.raises(GameEndedError):
        submit_choice(ended, "base.morning_training", "hold_stance", 1)


def test_start_new_game_after_ending_is_fresh() -> None:
    _play_times("hold_stance", MAX_TURNS)
    fresh = start_new_game()

    assert fresh.ended is False
    assert fresh.ending_id is None
    assert fresh.player.cultivation == 0
    assert fresh.world.core.turn == 1
    assert fresh.chronicle == ()
