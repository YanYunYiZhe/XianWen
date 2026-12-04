"""验证任务状态、原子奖励、存档与关系事件的宿主接入。"""

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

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
    assert state.chronicle == ()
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
