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

from xianwen.core.events.selection import is_seed_eligible
from xianwen.core.events.start import start_new_game
from xianwen.core.state.world_state import PluginStateRecord
from xianwen.main import app
from xianwen.plugins import list_plugin_ui, load_seed_plugins, read_person_panel
from xianwen.web.plugins import PLUGIN_ROOT_ENV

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
    assert ui.plugin_version == "0.1.0"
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
    assert {b.id for b in panel.actions} == {"talk"}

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
