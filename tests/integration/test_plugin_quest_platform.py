"""验证任务状态、原子奖励、存档与关系事件的宿主接入。"""

import html
import json
import re
import shutil
from dataclasses import replace
from pathlib import Path
from threading import Lock
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from xianwen.ai.mock import MockTurnGenerator
from xianwen.core import (
    GameState,
    advance_world,
    make_turn_rng,
    prepare_turn,
    start_new_game,
    submit_choice,
)
from xianwen.plugins import (
    PersonActionRequest,
    PluginActionError,
    SeedPluginRegistry,
    collect_plugin_seeds,
    execute_person_action,
    load_seed_plugins,
)
from xianwen.web import model
from xianwen.web.plugins import collect_turn_seeds
from xianwen.web.save import PluginMeta, dump_save, load_save

PLUGIN_ID = "alan-example"
PERSON_ID = "alan-example.alan"
EVENT_ID = "alan-example.trust_bond"
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "plugins" / PLUGIN_ID


@pytest.fixture
def quest_registry(tmp_path: Path) -> SeedPluginRegistry:
    plugin = tmp_path / PLUGIN_ID
    shutil.copytree(FIXTURE, plugin)
    people_path = plugin / "content" / "people.json"
    ui_path = plugin / "ui.json"
    events_path = plugin / "content" / "events.toml"
    people = json.loads(people_path.read_text(encoding="utf-8"))
    ui = json.loads(ui_path.read_text(encoding="utf-8"))
    event = events_path.read_text(encoding="utf-8").replace(
        "alan-example.herb_talk", EVENT_ID
    )
    events_path.write_text(event, encoding="utf-8")

    people["state_defaults"].update(quest_status="none", reward_claimed=False)
    people["actions"].extend(
        [
            {
                "id": "accept_quest",
                "target_ids": [PERSON_ID],
                "conditions": [
                    _condition("state_int_gte", "affinity", 3),
                    _condition("state_str_eq", "quest_status", "none"),
                ],
                "updates": [
                    {"kind": "set_str", "key": "quest_status", "value": "accepted"}
                ],
                "result_text": "接下委托。",
            },
            {
                "id": "deliver_herb",
                "target_ids": [PERSON_ID],
                "conditions": [
                    _condition("state_bool_eq", "reward_claimed", False),
                    _condition("state_str_eq", "quest_status", "accepted"),
                    {"kind": "year_gte", "value": 4, "reason": "第四年起可交付。"},
                ],
                "updates": [
                    {"kind": "set_str", "key": "quest_status", "value": "done"},
                    {"kind": "set_bool", "key": "reward_claimed", "value": True},
                    {"kind": "increment_int", "key": "affinity", "amount": 1},
                ],
                "standard_effects": [{"effect_type": "cultivation_delta", "amount": 2}],
                "result_text": "委托完成，修为 +2。",
            },
        ]
    )
    people["event_gates"] = [
        {
            "event_id": EVENT_ID,
            "target_id": PERSON_ID,
            "conditions": [
                _condition("state_str_eq", "quest_status", "done"),
                _condition("state_int_gte", "affinity", 4),
            ],
        }
    ]
    ui["panel"]["fields"].append(
        {"key": "quest_status", "label": "任务", "kind": "text"}
    )
    ui["panel"]["actions"].extend(
        {"id": action, "label": action, "style": "secondary"}
        for action in ("accept_quest", "deliver_herb")
    )
    people_path.write_text(json.dumps(people), encoding="utf-8")
    ui_path.write_text(json.dumps(ui), encoding="utf-8")
    registry = load_seed_plugins(tmp_path, enabled=frozenset({PLUGIN_ID}))
    assert not registry.errors
    return registry


def _condition(kind: str, key: str, value: int | str | bool) -> dict[str, object]:
    return {"kind": kind, "key": key, "value": value, "reason": f"{key} 未达条件。"}


def _request(state: GameState, action: str) -> PersonActionRequest:
    return PersonActionRequest(
        plugin_id=PLUGIN_ID,
        panel_id="people",
        action_id=action,
        target_id=PERSON_ID,
        expected_version=state.world.core.state_version,
    )


def _reach_delivery(registry: SeedPluginRegistry) -> GameState:
    state = start_new_game()
    with pytest.raises(PluginActionError, match="affinity"):
        execute_person_action(registry, state, _request(state, "accept_quest"))
    state = execute_person_action(registry, state, _request(state, "talk")).state
    state = execute_person_action(
        registry, state, _request(state, "accept_quest")
    ).state
    with pytest.raises(PluginActionError, match="第四年"):
        execute_person_action(registry, state, _request(state, "deliver_herb"))
    for _ in range(3):
        state = replace(state, world=advance_world(state.world))
    return state


def test_quest_reward_is_atomic_and_single_use(
    quest_registry: SeedPluginRegistry,
) -> None:
    state = _reach_delivery(quest_registry)
    state = prepare_turn(state, make_turn_rng(state))
    assert state.pending is not None
    action = _request(state, "deliver_herb")
    result = execute_person_action(quest_registry, state, action)
    updated = result.state
    assert updated.player.cultivation == state.player.cultivation + 2
    assert updated.world.core.state_version == state.world.core.state_version + 1
    assert updated.world.core.year == state.world.core.year
    assert updated.pending == replace(
        state.pending, prepared_version=updated.world.core.state_version
    )
    assert updated.chronicle[-1].applied_effects[0].amount == 2
    assert [entry.choice_id for entry in state.chronicle] == ["talk", "accept_quest"]
    assert result.view["characters"][0]["quest_status"] == "done"
    assert not result.view["characters"][0]["actions"]["deliver_herb"]["enabled"]

    plugin = quest_registry.plugins[0]
    restored = load_save(
        dump_save(updated, {PLUGIN_ID: PluginMeta(plugin.version, "2")})
    )
    assert restored == updated
    with pytest.raises(PluginActionError) as replay:
        execute_person_action(quest_registry, restored, action)
    assert replay.value.code == "stale_version"
    with pytest.raises(PluginActionError) as duplicate:
        execute_person_action(
            quest_registry, restored, _request(restored, "deliver_herb")
        )
    assert duplicate.value.code == "condition_not_met"


def test_completed_quest_unlocks_event_only_until_played(
    quest_registry: SeedPluginRegistry,
) -> None:
    state = _reach_delivery(quest_registry)
    assert collect_plugin_seeds(quest_registry, state) == ()
    state = execute_person_action(
        quest_registry, state, _request(state, "deliver_herb")
    ).state
    assert collect_plugin_seeds(SeedPluginRegistry(), state) == ()
    seeds = collect_plugin_seeds(quest_registry, state)
    assert [seed.id for seed in seeds] == [EVENT_ID]
    prepared = prepare_turn(state, make_turn_rng(state), seeds)
    pending = prepared.pending
    assert pending is not None
    assert pending.seed_id == EVENT_ID
    completed = submit_choice(
        prepared,
        pending.seed_id,
        pending.choices[0].choice_id,
        pending.prepared_version,
        collect_plugin_seeds(quest_registry, prepared),
    )
    assert collect_plugin_seeds(quest_registry, completed.state) == ()


def _page_state(page: str) -> GameState:
    match = re.search(r'name="save" value="([^"]*)"', page)
    assert match is not None
    return load_save(html.unescape(match.group(1)))


@pytest.mark.parametrize("with_model", [False, True])
def test_web_relationship_event_prepare_resume_and_settle(
    quest_registry: SeedPluginRegistry,
    monkeypatch: pytest.MonkeyPatch,
    client: TestClient,
    with_model: bool,
) -> None:
    monkeypatch.setattr(
        "xianwen.web.plugins.load_registry", lambda **kw: quest_registry
    )
    plugin = quest_registry.plugins[0]
    meta = {PLUGIN_ID: PluginMeta(plugin.version, "2")}
    state = _reach_delivery(quest_registry)
    assert EVENT_ID not in {seed.id for seed in collect_turn_seeds(state, meta)}
    state = execute_person_action(
        quest_registry, state, _request(state, "deliver_herb")
    ).state
    assert EVENT_ID in {seed.id for seed in collect_turn_seeds(state, meta)}
    # Search a reproducible seed where normal weighted selection picks the event.
    for world_seed in range(100):
        candidate = replace(
            state,
            world=replace(
                state.world, core=replace(state.world.core, world_seed=world_seed)
            ),
        )
        prepared = model.prepare_web_turn(
            candidate, collect_turn_seeds(candidate, meta)
        )
        if prepared.pending is not None and prepared.pending.seed_id == EVENT_ID:
            state = candidate
            break
    else:
        pytest.fail("relationship event never entered ordinary selection")
    sessions = {}
    if with_model:
        sessions[("", state.world.core.world_seed)] = SimpleNamespace(
            generator=MockTurnGenerator(), lock=Lock()
        )
    monkeypatch.setattr(model, "_sessions", sessions)
    response = client.post("/game/next", data={"save": dump_save(state, meta)})
    assert response.status_code == 200
    prepared = _page_state(response.text)
    pending = prepared.pending
    assert pending is not None and pending.seed_id == EVENT_ID
    saved = dump_save(prepared, meta)
    resumed = client.post("/game/resume", data={"save": saved})
    assert resumed.status_code == 200
    assert _page_state(resumed.text) == prepared
    response = client.post(
        "/game/choice",
        data={
            "save": saved,
            "event_id": pending.seed_id,
            "choice_id": pending.choices[0].choice_id,
            "expected_version": pending.prepared_version,
        },
    )
    assert response.status_code == 200
    settled = _page_state(response.text)
    assert settled.chronicle[-1].event_id == EVENT_ID
    assert settled.chronicle[-1].applied_effects
    assert EVENT_ID not in {seed.id for seed in collect_turn_seeds(settled, meta)}


def test_web_seed_pool_excludes_disabled_incompatible_and_bad_progress(
    quest_registry: SeedPluginRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "xianwen.web.plugins.load_registry", lambda **kw: quest_registry
    )
    state = _reach_delivery(quest_registry)
    state = execute_person_action(
        quest_registry, state, _request(state, "deliver_herb")
    ).state
    assert EVENT_ID not in {seed.id for seed in collect_turn_seeds(state, {})}
    meta = {PLUGIN_ID: PluginMeta("0.1.0", "2", state_schema=2)}
    assert EVENT_ID not in {seed.id for seed in collect_turn_seeds(state, meta)}
    bad_records = tuple(
        replace(record, value="invalid") if record.key.endswith(".affinity") else record
        for record in state.world.dynamic.plugin_states
    )
    bad_state = replace(
        state,
        world=replace(
            state.world, dynamic=replace(state.world.dynamic, plugin_states=bad_records)
        ),
    )
    assert EVENT_ID not in {
        seed.id
        for seed in collect_turn_seeds(bad_state, {PLUGIN_ID: PluginMeta("0.1.0", "2")})
    }


def test_missing_locked_plugin_preserves_save_and_refuses_effects(
    quest_registry: SeedPluginRegistry,
    monkeypatch: pytest.MonkeyPatch,
    client: TestClient,
) -> None:
    state = _reach_delivery(quest_registry)
    state = execute_person_action(
        quest_registry, state, _request(state, "deliver_herb")
    ).state
    state = prepare_turn(
        state, make_turn_rng(state), collect_plugin_seeds(quest_registry, state)
    )
    meta = {PLUGIN_ID: PluginMeta(quest_registry.plugins[0].version, "2")}
    monkeypatch.setattr(
        "xianwen.web.plugins.load_registry", lambda **kw: SeedPluginRegistry()
    )
    saved = dump_save(state, meta)
    response = client.post("/game/resume", data={"save": saved})
    assert response.status_code == 409
    assert "恢复插件" in response.text
    assert _page_state(response.text) == state
    assert state.pending is not None
    response = client.post(
        "/game/choice",
        data={
            "save": saved,
            "event_id": state.pending.seed_id,
            "choice_id": state.pending.choices[0].choice_id,
            "expected_version": state.pending.prepared_version,
        },
    )
    assert response.status_code == 409
    assert _page_state(response.text) == state


def test_person_action_registers_public_identity_and_records_encounter(quest_registry):
    from xianwen.core import build_world_context

    original = start_new_game()
    changed = execute_person_action(
        quest_registry, original, _request(original, "talk")
    ).state
    context = build_world_context(changed, ())
    assert context.characters[0].id == PERSON_ID
    assert context.characters[0].encountered
    assert context.recent_experiences[-1].character_ids == (PERSON_ID,)
    assert context.recent_experiences[-1].choice_id == "talk"
    assert context.recent_experiences[-1].applied_effects == ()
    assert changed.world.core.state_version == original.world.core.state_version + 1
    assert changed.world.core.year == original.world.core.year
    assert original.chronicle == ()
    restored = load_save(dump_save(changed, {PLUGIN_ID: PluginMeta("1.0.0", "2")}))
    assert build_world_context(restored, ()) == context


def test_host_registration_filters_plugins_and_keeps_locked_turn(
    quest_registry, monkeypatch
):
    from xianwen.core import build_world_context
    from xianwen.web import plugins as host

    monkeypatch.setattr(host, "load_registry", lambda **kwargs: quest_registry)
    original = start_new_game()
    plugin = quest_registry.plugins[0]
    meta = {PLUGIN_ID: PluginMeta(plugin.version, plugin.api_version)}
    registered = host.register_available_characters(original, meta)
    assert registered.world.dynamic.characters[0].id == PERSON_ID
    assert host.register_available_characters(registered, meta) is registered
    assert host.register_available_characters(original, {}) is original
    assert (
        host.register_available_characters(
            original, {PLUGIN_ID: PluginMeta(plugin.version, "unsupported")}
        )
        is original
    )
    seed = replace(plugin.events[0], character_ids=(PERSON_ID,))
    context = build_world_context(registered, (seed,))
    assert context.characters[0].encountered is False
    locked = prepare_turn(original, make_turn_rng(original))
    assert host.register_available_characters(locked, meta) is locked
    monkeypatch.setattr(host, "load_registry", lambda **kwargs: SeedPluginRegistry())
    assert host.register_available_characters(registered, meta) is registered
