"""提交锁定回合选择测试。"""

import random

import pytest

from xianwen.core import (
    BASE_SEEDS,
    NoPendingTurnError,
    PendingTurnMismatchError,
    prepare_turn,
    start_new_game,
    submit_choice,
)


def _morning_seed():
    for seed in BASE_SEEDS:
        if seed.id == "base.morning_training":
            return seed
    raise AssertionError("missing morning training seed")


def _lock_morning():
    return prepare_turn(
        start_new_game(),
        random.Random(0),
        seeds=(_morning_seed(),),
    )


def test_submit_choice_applies_seed_effect_and_clears_pending() -> None:
    prepared = _lock_morning()
    assert prepared.pending is not None

    result = submit_choice(
        prepared,
        "base.morning_training",
        "hold_stance",
        prepared.pending.prepared_version,
    )

    assert result.state.player.cultivation == 1
    assert result.state.world.core.year == 2
    assert result.state.world.core.turn == 2
    assert result.state.pending is None
    assert len(result.state.chronicle) == 1
    assert result.state.chronicle[0].choice_id == "hold_stance"
    assert result.event_id == "base.morning_training"
    assert prepared.pending is not None
    assert prepared.player.cultivation == 0


def test_submit_choice_clamps_cultivation_at_zero() -> None:
    prepared = _lock_morning()
    assert prepared.pending is not None

    result = submit_choice(
        prepared,
        "base.morning_training",
        "force_through",
        prepared.pending.prepared_version,
    )

    assert result.state.player.cultivation == 0
    assert result.state.world.core.year == 2
    assert result.state.pending is None


def test_submit_without_pending_is_rejected() -> None:
    with pytest.raises(NoPendingTurnError):
        submit_choice(start_new_game(), "base.morning_training", "hold_stance", 1)


def test_submit_wrong_event_is_rejected() -> None:
    prepared = _lock_morning()
    assert prepared.pending is not None

    with pytest.raises(PendingTurnMismatchError, match="event"):
        submit_choice(
            prepared,
            "base.village_well_gossip",
            "help_carry",
            prepared.pending.prepared_version,
        )

    assert prepared.player.cultivation == 0
    assert prepared.pending is not None


def test_submit_wrong_version_is_rejected() -> None:
    prepared = _lock_morning()
    assert prepared.pending is not None

    with pytest.raises(PendingTurnMismatchError, match="version"):
        submit_choice(
            prepared,
            "base.morning_training",
            "hold_stance",
            prepared.pending.prepared_version + 1,
        )
