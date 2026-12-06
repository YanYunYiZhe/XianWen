"""地图查询、独立移动和存档恢复。"""

from dataclasses import replace
from random import Random

import pytest

from xianwen.core import (
    InvalidMapMoveError,
    LocationRecord,
    StateVersionConflictError,
    get_map_view,
    move_player,
    prepare_turn,
    start_new_game,
)
from xianwen.web.save import dump_save, load_save


def test_map_lists_registered_places_and_marks_current_location() -> None:
    state = start_new_game()
    view = get_map_view(state)

    assert view.current_location_id == "base.village"
    assert {place.id for place in view.locations} == {
        "base.village",
        "base.secret_realm",
    }
    assert not next(place for place in view.locations if place.is_current).can_travel
    assert next(
        place for place in view.locations if place.id == "base.secret_realm"
    ).can_travel
    assert state.world.core.state_version == 1


def test_map_move_preserves_year_and_round_trips_through_save() -> None:
    state = start_new_game()
    extra = LocationRecord(id="generated.grove", name="竹林")
    state = replace(
        state,
        world=replace(
            state.world,
            dynamic=replace(
                state.world.dynamic,
                locations=(*state.world.dynamic.locations, extra),
            ),
        ),
    )

    result = move_player(
        state, extra.id, expected_version=state.world.core.state_version
    )
    moved = result.state
    assert result.from_location_id == "base.village"
    assert moved.player.location_id == extra.id
    assert (moved.world.core.turn, moved.world.core.year) == (1, 1)
    assert moved.world.core.state_version == 2
    assert moved.chronicle[-1].event_id == "core.map_travel"
    assert moved.chronicle[-1].applied_effects[0].target_id == extra.id
    assert get_map_view(moved).current_location_id == extra.id
    assert load_save(dump_save(moved)) == moved


def test_map_move_rejects_invalid_or_stale_requests_without_changing_state() -> None:
    state = start_new_game()
    with pytest.raises(InvalidMapMoveError, match="registered"):
        move_player(state, "missing.place", expected_version=1)
    with pytest.raises(InvalidMapMoveError, match="此地"):
        move_player(state, "base.village", expected_version=1)
    with pytest.raises(StateVersionConflictError):
        move_player(state, "base.secret_realm", expected_version=0)
    assert state.player.location_id == "base.village"
    assert state.chronicle == ()


def test_map_move_requires_no_pending_event_and_open_game() -> None:
    state = start_new_game()
    prepared = prepare_turn(state, Random(0))
    assert all(not place.can_travel for place in get_map_view(prepared).locations)
    with pytest.raises(InvalidMapMoveError, match="当前事件"):
        move_player(
            prepared,
            "base.secret_realm",
            expected_version=prepared.world.core.state_version,
        )

    ended = replace(state, ended=True, ending_id="test.ending")
    with pytest.raises(InvalidMapMoveError, match="已结束"):
        move_player(ended, "base.secret_realm", expected_version=1)


def test_next_event_uses_location_selected_on_map() -> None:
    state = start_new_game()
    moved = move_player(state, "base.secret_realm", expected_version=1).state
    prepared = prepare_turn(moved, Random(0))

    assert prepared.pending is not None
    assert prepared.pending.seed_id == "base.secret_realm_mist"


def test_map_view_explains_every_blocked_location() -> None:
    state = start_new_game()
    view = get_map_view(state)
    current = next(place for place in view.locations if place.is_current)
    assert (current.can_travel, current.unavailable_reason) == (False, "你已经在此地。")
    other = next(place for place in view.locations if not place.is_current)
    assert (other.can_travel, other.unavailable_reason) == (True, None)

    prepared = prepare_turn(state, Random(0))
    pending = get_map_view(prepared).locations
    assert all(not place.can_travel for place in pending)
    assert {place.unavailable_reason for place in pending} == {
        "请先完成当前事件，再前往其他地点。"
    }

    ended = replace(state, ended=True, ending_id="test.ending")
    finished = get_map_view(ended).locations
    assert all(not place.can_travel for place in finished)
    assert {place.unavailable_reason for place in finished} == {
        "本局已结束，不能移动。"
    }


def test_map_move_records_documented_chronicle_fields() -> None:
    state = start_new_game()
    moved = move_player(state, "base.secret_realm", expected_version=1).state

    assert len(moved.chronicle) == 1
    entry = moved.chronicle[0]
    assert entry.event_id == "core.map_travel"
    assert entry.choice_id == "base.secret_realm"
    assert entry.location_id == "base.secret_realm"
    assert (entry.turn, entry.year) == (1, 1)
    assert entry.involved_character_ids == ()
    assert "青石村口" in entry.summary and "落霞古涧" in entry.summary


def test_map_move_rejects_resubmit_with_stale_version() -> None:
    moved = move_player(start_new_game(), "base.secret_realm", expected_version=1).state

    with pytest.raises(StateVersionConflictError):
        move_player(moved, "base.village", expected_version=1)

    assert moved.player.location_id == "base.secret_realm"
    assert len(moved.chronicle) == 1


def test_map_view_with_only_current_location_offers_no_target() -> None:
    state = start_new_game()
    trimmed = replace(
        state,
        world=replace(
            state.world,
            dynamic=replace(
                state.world.dynamic,
                locations=(state.world.dynamic.locations[0],),
            ),
        ),
    )

    view = get_map_view(trimmed)
    assert [place.id for place in view.locations] == ["base.village"]
    assert all(not place.can_travel for place in view.locations)
    with pytest.raises(InvalidMapMoveError, match="registered"):
        move_player(trimmed, "base.secret_realm", expected_version=1)
