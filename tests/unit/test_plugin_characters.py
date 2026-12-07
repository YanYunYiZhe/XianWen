from dataclasses import replace

import pytest

from xianwen.core import CharacterRecord, prepare_turn, start_new_game
from xianwen.core.events.prepare import make_turn_rng
from xianwen.core.state.plugin_characters import register_plugin_characters


def test_registration_is_idempotent_and_preserves_existing_snapshot():
    state = start_new_game()
    person = CharacterRecord("example.person", "旧名", "采药人")
    changed = register_plugin_characters(state, "example", (person,))
    assert changed.world.core.year == state.world.core.year
    assert changed.world.core.state_version == state.world.core.state_version + 1
    assert state.world.dynamic.characters == ()
    assert register_plugin_characters(changed, "example", (person,)) is changed
    assert (
        register_plugin_characters(changed, "example", (replace(person, name="新名"),))
        is changed
    )
    with pytest.raises(ValueError):
        register_plugin_characters(changed, "other", (person,))


def test_registration_preserves_locked_turn_and_aligns_version():
    state = start_new_game()
    state = prepare_turn(state, make_turn_rng(state))
    changed = register_plugin_characters(
        state, "example", (CharacterRecord("example.person", "人物"),)
    )
    assert changed.pending == replace(
        state.pending, prepared_version=changed.world.core.state_version
    )
