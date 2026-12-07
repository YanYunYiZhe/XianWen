"""用已登记的人物插件验证交谈执行、存档和原年度选择。"""

from dataclasses import replace
from pathlib import Path

import pytest

from xianwen.core import (
    BASE_SEEDS,
    GameState,
    InvalidPluginStateUpdateError,
    PluginStateRecord,
    make_turn_rng,
    prepare_turn,
    start_new_game,
    submit_choice,
)
from xianwen.plugins import (
    PersonActionRequest,
    PluginActionError,
    SeedPluginRegistry,
    execute_person_action,
    load_seed_plugins,
    read_person_panel,
)
from xianwen.web.save import PluginMeta, dump_save, load_save

_PLUGIN_ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "plugins"


def _plugin_meta(registry: SeedPluginRegistry) -> dict[str, PluginMeta]:
    """写档需要本局锁定名单的安装信息。"""
    return {
        plugin.id: PluginMeta(plugin.version, plugin.api_version)
        for plugin in registry.plugins
    }


@pytest.fixture
def interaction() -> tuple[SeedPluginRegistry, GameState, PersonActionRequest]:
    registry = load_seed_plugins(_PLUGIN_ROOT, enabled=frozenset({"alan-example"}))
    assert registry.errors == ()
    state = start_new_game()
    locked = prepare_turn(state, make_turn_rng(state))
    request = PersonActionRequest(
        plugin_id="alan-example",
        panel_id="people",
        action_id="talk",
        target_id="alan-example.alan",
        expected_version=locked.world.core.state_version,
    )
    return registry, locked, request


def test_execute_talk_saves_progress_and_preserves_original_choice(
    interaction: tuple[SeedPluginRegistry, GameState, PersonActionRequest],
) -> None:
    registry, original, request = interaction
    assert original.pending is not None

    result = execute_person_action(registry, original, request)

    assert original.world.dynamic.plugin_states == ()
    assert result.state.world.dynamic.plugin_states == (
        PluginStateRecord("alan-example", "alan-example.alan.affinity", 3),
        PluginStateRecord(
            "alan-example", "alan-example.alan.talked_year", original.world.core.year
        ),
    )
    version = result.state.world.core.state_version
    assert version == request.expected_version + 1
    assert result.state.world.core.year == original.world.core.year
    assert result.state.world.core.turn == original.world.core.turn
    assert result.state.pending == replace(original.pending, prepared_version=version)
    assert "好感 +1" in result.result_text
    assert result.view["state_version"] == version
    characters = result.view["characters"]
    assert isinstance(characters, list)
    assert characters[0]["affinity"] == 3
    assert characters[0]["actions"]["talk"] == {
        "enabled": False,
        "reason": "本年已交谈，请来年再访。",
    }

    restored = load_save(dump_save(result.state, _plugin_meta(registry)))
    assert restored == result.state
    assert (
        read_person_panel(registry, restored, request.plugin_id, request.panel_id)
        == result.view
    )
    assert restored.pending is not None
    annual = submit_choice(
        restored,
        original.pending.seed_id,
        original.pending.choices[0].choice_id,
        restored.pending.prepared_version,
    )
    assert annual.state.world.core.year == original.world.core.year + 1


def test_execute_talk_rejects_old_version_and_repeated_talk(
    interaction: tuple[SeedPluginRegistry, GameState, PersonActionRequest],
) -> None:
    registry, original, request = interaction
    current = execute_person_action(registry, original, request).state
    before = dump_save(current, _plugin_meta(registry))

    with pytest.raises(PluginActionError) as replay:
        execute_person_action(registry, current, request)
    assert replay.value.code == "stale_version"

    current_request = request.model_copy(
        update={"expected_version": current.world.core.state_version}
    )
    with pytest.raises(PluginActionError) as repeat:
        execute_person_action(registry, current, current_request)
    assert repeat.value.code == "condition_not_met"
    assert dump_save(current, _plugin_meta(registry)) == before


def test_core_rejection_is_reported_without_state_update(
    interaction: tuple[SeedPluginRegistry, GameState, PersonActionRequest],
) -> None:
    registry, original, request = interaction
    assert original.pending is not None
    invalid = replace(
        original,
        pending=replace(
            original.pending, prepared_version=original.pending.prepared_version + 1
        ),
    )

    with pytest.raises(PluginActionError) as caught:
        execute_person_action(registry, invalid, request)

    assert caught.value.code == "action_failed"
    assert isinstance(caught.value.__cause__, InvalidPluginStateUpdateError)
    assert invalid.world == original.world


def test_talk_is_unavailable_after_player_leaves_village(
    interaction: tuple[SeedPluginRegistry, GameState, PersonActionRequest],
) -> None:
    registry, _, request = interaction
    state = start_new_game()
    path = next(seed for seed in BASE_SEEDS if seed.id == "base.north_mountain_path")
    locked = prepare_turn(state, make_turn_rng(state), (path,))
    assert locked.pending is not None
    away = submit_choice(
        locked, path.id, "go_north", locked.pending.prepared_version, (path,)
    ).state
    assert away.player.location_id != state.player.location_id

    view = read_person_panel(registry, away, request.plugin_id, request.panel_id)
    characters = view["characters"]
    assert isinstance(characters, list)
    button = characters[0]["actions"]["talk"]
    assert button["enabled"] is False
    current_request = request.model_copy(
        update={"expected_version": away.world.core.state_version}
    )
    with pytest.raises(PluginActionError) as rejected:
        execute_person_action(registry, away, current_request)
    assert rejected.value.code == "condition_not_met"
    assert str(rejected.value) == button["reason"]
    assert away.world.dynamic.plugin_states == ()
