"""世界线切换与第 3、6、10 年灵潮。"""

from dataclasses import replace

import pytest

from xianwen.core import (
    InvalidStateTransitionError,
    PendingChoice,
    PendingTurn,
    StateTransition,
    StateVersionConflictError,
    advance_world,
    apply_state_transition,
    create_initial_world,
    prepare_turn,
    start_new_game,
    submit_choice,
    switch_worldline,
)
from xianwen.core.events.base_content import SPIRIT_MINE

_TIDE_EVENT = {
    3: "base.tide.surge",
    6: "base.tide.return",
    10: "base.tide.ebb",
}
_TIDE_AVOID = {
    3: "avoid_and_return",
    6: "leave_the_return",
    10: "return_before_ebb",
}


def test_switch_worldline_changes_only_the_line_and_version() -> None:
    initial = create_initial_world(world_seed=7)
    switched = switch_worldline(
        initial,
        worldline_id="base.spirit_tide",
        worldline_stage="surge",
    )

    assert switched.core.worldline_id == "base.spirit_tide"
    assert switched.core.worldline_stage == "surge"
    assert switched.core.year == 1
    assert switched.core.turn == 1
    assert switched.core.time_slot == initial.core.time_slot
    assert switched.core.world_seed == 7
    assert switched.core.state_version == 2
    assert (
        switch_worldline(
            switched,
            worldline_id="base.spirit_tide",
            worldline_stage="surge",
        )
        is switched
    )


def test_advance_world_keeps_the_worldline_set_by_switch() -> None:
    initial = create_initial_world()
    switched = switch_worldline(
        initial,
        worldline_id="base.spirit_tide",
        worldline_stage="surge",
    )
    advanced = advance_world(switched)

    assert advanced.core.worldline_id == "base.spirit_tide"
    assert advanced.core.worldline_stage == "surge"
    assert advanced.core.year == 2
    assert advanced.core.turn == 2


def test_ordinary_transition_cannot_change_worldline_stage() -> None:
    initial = create_initial_world()
    invalid_core = replace(
        initial.core,
        worldline_stage="surge",
        state_version=2,
    )
    transition = StateTransition(
        expected_version=1,
        new_core=invalid_core,
        new_dynamic=initial.dynamic,
    )

    with pytest.raises(InvalidStateTransitionError, match="dedicated transition"):
        apply_state_transition(initial, transition)


def test_switch_worldline_rejects_a_stale_version() -> None:
    initial = create_initial_world()

    with pytest.raises(StateVersionConflictError):
        switch_worldline(
            initial,
            worldline_id="base.spirit_tide",
            worldline_stage="surge",
            expected_version=4,
        )


def test_tide_years_lock_the_surge_and_record_an_ignored_mine() -> None:
    state = start_new_game()

    for year in range(1, 11):
        prepared = prepare_turn(state, _QuietRandom())
        assert prepared.pending is not None
        if year in _TIDE_AVOID:
            assert prepared.world.core.worldline_id == "base.spirit_tide"
            assert prepared.world.core.worldline_stage == "surge"
            assert prepared.world.core.year == year
            assert prepared.pending.seed_id == _TIDE_EVENT[year]
            choice_id = _TIDE_AVOID[year]
        else:
            assert prepared.world.core.worldline_id == "base.main"
            assert prepared.world.core.worldline_stage == "opening"
            assert prepared.pending.seed_id not in _TIDE_EVENT.values()
            choice_id = prepared.pending.choices[0].choice_id
        result = submit_choice(
            prepared,
            prepared.pending.seed_id,
            choice_id,
            prepared.pending.prepared_version,
        )
        state = result.state
        mine_lines = [
            entry
            for entry in state.chronicle
            if entry.year == year and entry.event_id == "core.spirit_mine.advance"
        ]
        if year in {3, 6, 10}:
            assert len(mine_lines) == 1
            assert mine_lines[0].summary == "北矿三年未顾，矿口又塌了一截。"
            assert mine_lines[0].choice_id == "core.advance"
            assert any(
                entry.event_id == _TIDE_EVENT[year] and entry.year == year
                for entry in state.chronicle
            )
        else:
            assert mine_lines == []


def test_playing_the_mine_on_a_tide_year_does_not_add_another_line() -> None:
    started = start_new_game()
    state = replace(
        started,
        world=replace(
            started.world,
            core=replace(started.world.core, turn=3, year=3),
        ),
        pending=PendingTurn(
            seed_id=SPIRIT_MINE.id,
            scene_text=SPIRIT_MINE.fallback_scene_text,
            choices=tuple(
                PendingChoice(
                    choice_id=choice.id,
                    display_text=choice.fallback_label,
                    result_text=choice.fallback_result_text,
                )
                for choice in SPIRIT_MINE.choices
            ),
            prepared_version=started.world.core.state_version,
        ),
    )

    result = submit_choice(
        state,
        SPIRIT_MINE.id,
        "leave_the_pit",
        started.world.core.state_version,
    )

    assert result.state.world.core.year == 4
    assert [entry.event_id for entry in result.state.chronicle] == [SPIRIT_MINE.id]
    assert "北矿三年未顾" not in result.state.chronicle[0].summary


class _QuietRandom:
    """候选顺序不影响灵潮年；其他年份只取第一个选项。"""

    def random(self) -> float:
        return 0.0
