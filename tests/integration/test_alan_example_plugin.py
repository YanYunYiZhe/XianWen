"""C1 正式人物插件 alan-example 的集成测试。

覆盖：v2 加载与人物声明校验、导航入口、面板只读投影、
交谈按钮可用性（地点 / 本年重复 / 好感上限）以及 Web 面板渲染。

行动的实际提交与状态写入依赖 PR #18 / #20，不在本测试范围。
"""

from __future__ import annotations

import html
import re
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from xianwen.core import advance_world, make_turn_rng, prepare_turn, submit_choice
from xianwen.core.events.endings import resolve_ending
from xianwen.core.events.selection import is_seed_eligible
from xianwen.core.events.start import start_new_game
from xianwen.core.state.world_state import PluginStateRecord
from xianwen.main import app
from xianwen.plugins import (
    PersonActionRequest,
    PluginActionError,
    collect_plugin_seeds,
    execute_person_action,
    list_plugin_ui,
    load_seed_plugins,
    read_person_panel,
)
from xianwen.plugins.person_panel import stored_person_state
from xianwen.web.plugins import PLUGIN_ROOT_ENV
from xianwen.web.save import PluginMeta, dump_save, load_save

PLUGINS_ROOT = Path(__file__).resolve().parents[2] / "plugins"
PLUGIN_ID = "alan-example"
PANEL_ID = "people"


@pytest.fixture(scope="module")
def registry():
    assert PLUGINS_ROOT.is_dir(), f"缺少插件目录: {PLUGINS_ROOT}"
    reg = load_seed_plugins(PLUGINS_ROOT)
    errors = [e for e in reg.errors if e.plugin_id == PLUGIN_ID]
    assert not errors, f"alan-example 加载失败: {[str(e) for e in errors]}"
    return reg


def _plugin(registry):
    return next(p for p in registry.plugins if p.id == PLUGIN_ID)


def test_plugin_loads_with_person_declaration(registry):
    plugin = _plugin(registry)
    assert plugin.person is not None
    ui = plugin.person.ui
    assert ui.plugin_id == PLUGIN_ID
    assert ui.plugin_version == "0.2.0"
    assert ui.api_version == "2"

    assert ui.entry.slot == "game.navigation"
    assert ui.entry.order == 100
    assert ui.entry.label == "人物系统"

    panel = ui.panel
    assert panel.id == PANEL_ID
    assert panel.kind == "list_detail"
    assert panel.items_key == "characters"
    assert panel.primary_key == "name"
    assert panel.secondary_key == "subtitle"

    meter = next(f for f in panel.fields if f.key == "affinity")
    assert meter.kind == "meter"
    assert meter.max == 5
    assert {b.id for b in panel.actions} == {"talk", "accept_quest", "deliver_herb"}

    people = plugin.person.people
    assert len(people.characters) == 1
    assert people.characters[0].id == "alan-example.alan"
    assert people.actions[0].id == "talk"
    assert people.actions[0].target_ids == ("alan-example.alan",)


def test_navigation_entry_is_listed(registry):
    entries = list_plugin_ui(registry)
    assert any(e.plugin_id == PLUGIN_ID and e.entry.id == PANEL_ID for e in entries)


def test_herb_talk_event_is_locked_to_village(registry):
    """种子事件 herb_talk 限定青石村口：村内可进入候选，秘境等异地不候选。"""
    seed = next(e for e in registry.events if e.id == "alan-example.herb_talk")
    assert seed.location_ids == ("base.village",)

    state = start_new_game()
    village_state = replace(
        state, player=replace(state.player, location_id="base.village")
    )
    assert is_seed_eligible(village_state, seed) is True

    secret_realm_state = replace(
        state, player=replace(state.player, location_id="base.secret_realm")
    )
    assert is_seed_eligible(secret_realm_state, seed) is False


def test_panel_projection_for_new_game(registry):
    state = start_new_game()
    snapshot = read_person_panel(registry, state, PLUGIN_ID, PANEL_ID)

    assert snapshot["plugin_id"] == PLUGIN_ID
    assert snapshot["panel_id"] == PANEL_ID
    assert snapshot["state_version"] == state.world.core.state_version

    items = snapshot["characters"]
    assert len(items) == 1
    item = items[0]
    assert item["id"] == "alan-example.alan"
    assert item["name"] == "阿岚"
    assert item["subtitle"] == "青石村口的采药人"
    assert item["affinity"] == 2

    talk = item["actions"]["talk"]
    assert talk["enabled"] is True
    assert talk["reason"] is None


def test_panel_query_is_read_only(registry):
    state = start_new_game()
    first = read_person_panel(registry, state, PLUGIN_ID, PANEL_ID)
    second = read_person_panel(registry, state, PLUGIN_ID, PANEL_ID)
    assert first == second
    assert state.world.core.state_version == 1


def _state_with_record(state, key, value):
    record = PluginStateRecord(plugin_id=PLUGIN_ID, key=key, value=value)
    dynamic = replace(state.world.dynamic, plugin_states=(record,))
    return replace(state, world=replace(state.world, dynamic=dynamic))


def test_talk_disabled_when_already_talked_this_year(registry):
    state = start_new_game()
    state = _state_with_record(
        state, "alan-example.alan.talked_year", state.world.core.year
    )
    snapshot = read_person_panel(registry, state, PLUGIN_ID, PANEL_ID)
    talk = snapshot["characters"][0]["actions"]["talk"]
    assert talk["enabled"] is False
    assert "本年已交谈" in talk["reason"]


def test_talk_disabled_when_affinity_full(registry):
    state = start_new_game()
    state = _state_with_record(state, "alan-example.alan.affinity", 5)
    snapshot = read_person_panel(registry, state, PLUGIN_ID, PANEL_ID)
    talk = snapshot["characters"][0]["actions"]["talk"]
    assert talk["enabled"] is False
    assert "好感已满" in talk["reason"]


def _hidden(page: str, name: str) -> str:
    match = re.search(rf'name="{name}" value="([^"]*)"', page, re.S)
    assert match is not None, f"页面缺少 {name} 隐藏字段"
    return html.unescape(match.group(1))


def test_web_panel_renders_alan_plugin(monkeypatch, registry):
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(PLUGINS_ROOT))
    client = TestClient(app)

    start = client.post("/game/start")
    assert start.status_code == 200
    page = start.text
    assert "人物系统" in page
    assert 'name="plugin_id" value="alan-example"' in page

    response = client.post(
        "/game/panel",
        data={
            "save": _hidden(page, "save"),
            "plugin_id": PLUGIN_ID,
            "panel_id": PANEL_ID,
        },
    )
    assert response.status_code == 200
    assert "阿岚" in response.text
    assert "青石村口的采药人" in response.text
    assert "2 / 5" in response.text
    assert "交谈" in response.text


# ---------------------------------------------------------------------------
# C2 任务链：接委托 → 交付（一次性奖励）→ 关系事件门控 → 存档往返
# ---------------------------------------------------------------------------

PERSON_ID = "alan-example.alan"
QUEST_EVENT_ID = "alan-example.trust_bond"


def _quest_registry():
    reg = load_seed_plugins(PLUGINS_ROOT, enabled=frozenset({PLUGIN_ID}))
    assert not [e for e in reg.errors if e.plugin_id == PLUGIN_ID]
    return reg


def _request(state, action: str) -> PersonActionRequest:
    return PersonActionRequest(
        plugin_id=PLUGIN_ID,
        panel_id=PANEL_ID,
        action_id=action,
        target_id=PERSON_ID,
        expected_version=state.world.core.state_version,
    )


def _advance_years(state, years: int):
    for _ in range(years):
        state = replace(state, world=advance_world(state.world))
    return state


def test_accept_quest_needs_affinity_and_is_single_use():
    registry = _quest_registry()
    state = start_new_game()

    with pytest.raises(PluginActionError) as low:
        execute_person_action(registry, state, _request(state, "accept_quest"))
    assert low.value.code == "condition_not_met"
    assert "好感" in str(low.value)

    state = execute_person_action(registry, state, _request(state, "talk")).state
    accepted = execute_person_action(registry, state, _request(state, "accept_quest"))
    state = accepted.state
    assert accepted.view["characters"][0]["quest_status"] == "已接下"
    fields = stored_person_state(state, PLUGIN_ID)
    assert fields[f"{PERSON_ID}.quest_status"] == "已接下"
    assert fields[f"{PERSON_ID}.quest_accepted_year"] == state.world.core.year

    with pytest.raises(PluginActionError) as again:
        execute_person_action(registry, state, _request(state, "accept_quest"))
    assert again.value.code == "condition_not_met"


def test_deliver_herb_gates_year_and_pays_reward_once():
    registry = _quest_registry()
    state = start_new_game()
    state = execute_person_action(registry, state, _request(state, "talk")).state
    state = execute_person_action(
        registry, state, _request(state, "accept_quest")
    ).state

    with pytest.raises(PluginActionError) as early:
        execute_person_action(registry, state, _request(state, "deliver_herb"))
    assert early.value.code == "condition_not_met"
    assert "紫芝" in str(early.value)

    state = _advance_years(state, 3)
    state = prepare_turn(state, make_turn_rng(state))
    assert state.pending is not None
    cultivation_before = state.player.cultivation
    delivered = execute_person_action(registry, state, _request(state, "deliver_herb"))
    state = delivered.state

    assert state.player.cultivation == cultivation_before + 2
    assert state.chronicle[-1].applied_effects[0].amount == 2
    fields = stored_person_state(state, PLUGIN_ID)
    assert fields[f"{PERSON_ID}.quest_status"] == "已完成"
    assert fields[f"{PERSON_ID}.reward_claimed"] is True
    # 交付本身不加好感（increment_int 无 clamp，满 5 再 +1 会让插件判不兼容）
    assert fields[f"{PERSON_ID}.affinity"] == 3
    assert fields[f"{PERSON_ID}.delivered_year"] == state.world.core.year
    # 年度待选事件不被人物行动替换
    assert state.pending is not None

    with pytest.raises(PluginActionError) as dup:
        execute_person_action(registry, state, _request(state, "deliver_herb"))
    assert dup.value.code == "condition_not_met"
    assert state.player.cultivation == cultivation_before + 2


def test_trust_bond_event_opens_only_after_delivery():
    registry = _quest_registry()
    state = start_new_game()
    state = execute_person_action(registry, state, _request(state, "talk")).state
    state = execute_person_action(
        registry, state, _request(state, "accept_quest")
    ).state

    def available_ids(state):
        return [seed.id for seed in collect_plugin_seeds(registry, state)]

    assert QUEST_EVENT_ID not in available_ids(state)

    state = _advance_years(state, 3)
    state = execute_person_action(
        registry, state, _request(state, "deliver_herb")
    ).state
    # 交付后好感仍为 3（只谈过一次），门控要求 ≥ 4，还差一次交谈
    assert QUEST_EVENT_ID not in available_ids(state)

    state = _advance_years(state, 1)
    state = execute_person_action(registry, state, _request(state, "talk")).state
    ids = available_ids(state)
    assert QUEST_EVENT_ID in ids
    assert "alan-example.herb_talk" in ids

    seeds = collect_plugin_seeds(registry, state)
    prepared = prepare_turn(state, make_turn_rng(state), seeds)
    assert prepared.pending is not None
    assert prepared.pending.seed_id == QUEST_EVENT_ID
    assert [choice.display_text for choice in prepared.pending.choices] == [
        "接过心得细看",
        "把心得还给她",
    ]


def test_quest_progress_survives_save_reload():
    registry = _quest_registry()
    state = start_new_game()
    state = execute_person_action(registry, state, _request(state, "talk")).state
    state = execute_person_action(
        registry, state, _request(state, "accept_quest")
    ).state
    state = _advance_years(state, 3)
    state = execute_person_action(
        registry, state, _request(state, "deliver_herb")
    ).state

    plugin = _plugin(registry)
    restored = load_save(
        dump_save(state, {PLUGIN_ID: PluginMeta(plugin.version, "2", 2)})
    )
    assert restored == state
    view = read_person_panel(registry, restored, PLUGIN_ID, PANEL_ID)
    assert view["characters"][0]["quest_status"] == "已完成"
    assert view["characters"][0]["actions"]["deliver_herb"]["enabled"] is False


FINAL_BOND_EVENT_ID = "alan-example.final_bond"


def test_final_bond_event_opens_from_ninth_year(registry):
    """终局收束 final_bond 从第 9 年进入候选；第 10 年留给灵潮终局独占。"""
    seed = next(e for e in registry.events if e.id == FINAL_BOND_EVENT_ID)
    assert seed.category == "social"
    assert seed.weight == 4
    assert seed.location_ids == ("base.village",)
    assert seed.character_ids == ("alan-example.alan",)
    assert seed.required_state is not None
    assert seed.required_state.min_year == 9
    assert seed.required_state.max_year is None

    assert is_seed_eligible(start_new_game(), seed) is False
    eighth = _advance_years(start_new_game(), 7)
    assert eighth.world.core.year == 8
    assert is_seed_eligible(eighth, seed) is False
    ninth = _advance_years(eighth, 1)
    assert ninth.world.core.year == 9
    assert is_seed_eligible(ninth, seed) is True


def test_final_bond_prepared_in_ninth_year_and_pays_out():
    """第 9 年锁定 final_bond：两个选项文案固定，并肩下山 +3，本回合不结束。"""
    registry = _quest_registry()
    state = _advance_years(start_new_game(), 8)
    assert state.world.core.year == 9
    seed = next(e for e in registry.events if e.id == FINAL_BOND_EVENT_ID)

    prepared = prepare_turn(state, make_turn_rng(state), (seed,))
    pending = prepared.pending
    assert pending is not None
    assert pending.seed_id == FINAL_BOND_EVENT_ID
    assert [choice.display_text for choice in pending.choices] == [
        "与她并肩下山",
        "在村口与她道别",
    ]

    before = prepared.player.cultivation
    result = submit_choice(
        prepared,
        FINAL_BOND_EVENT_ID,
        "walk_together",
        pending.prepared_version,
        seeds=(seed,),
    )
    assert result.event_id == FINAL_BOND_EVENT_ID
    assert result.choice_id == "walk_together"
    assert result.state.player.cultivation == before + 3
    assert result.state.ended is False
    assert result.state.ending_id is None


def test_tenth_year_stays_reserved_for_tide_ending():
    """第 10 年只锁定灵潮终局，插件事件无法挤进终局候选，结局仍按修为判定。"""
    registry = _quest_registry()
    state = _advance_years(start_new_game(), 9)
    assert state.world.core.year == 10
    seed = next(e for e in registry.events if e.id == FINAL_BOND_EVENT_ID)

    prepared = prepare_turn(state, make_turn_rng(state), (seed,))
    pending = prepared.pending
    assert pending is not None
    assert pending.seed_id == "base.tide.ebb"

    result = submit_choice(
        prepared,
        "base.tide.ebb",
        pending.choices[0].choice_id,
        pending.prepared_version,
    )
    assert result.state.ended is True
    assert result.state.ending_id == resolve_ending(result.state.player.cultivation)


def test_final_bond_farewell_branch_pays_less():
    """道别分支 +1，效果只来自种子声明，不由展示文字决定。"""
    registry = _quest_registry()
    state = _advance_years(start_new_game(), 8)
    seed = next(e for e in registry.events if e.id == FINAL_BOND_EVENT_ID)

    prepared = prepare_turn(state, make_turn_rng(state), (seed,))
    assert prepared.pending is not None
    before = prepared.player.cultivation
    result = submit_choice(
        prepared,
        FINAL_BOND_EVENT_ID,
        "part_at_gate",
        prepared.pending.prepared_version,
        seeds=(seed,),
    )
    assert result.state.player.cultivation == before + 1


def test_every_alan_event_declares_the_character(registry):
    """内容不变量：每个涉及阿岚的事件都要声明 character_ids。

    `character_ids` 是人物进入 AI 世界摘要的唯一入口，漏写不会报错，
    只会让模型写出的场景里没有这个人，而人物面板照常显示。
    """
    plugin = _plugin(registry)
    assert plugin.events
    for event in plugin.events:
        assert event.character_ids == ("alan-example.alan",), event.id
