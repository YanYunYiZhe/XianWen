"""地图移动与人物插件行动的交界。

地图核心（#39）只负责改 `player.location_id`，人物插件的
`at_target_location` 条件读的正是这个字段。这里固定住两者的联动：
移动到别处后交谈按钮立即不可用、回来又可用，面板版本号跟随移动。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from xianwen.core import get_map_view, move_player, start_new_game
from xianwen.plugins import load_seed_plugins, read_person_panel

PLUGINS_ROOT = Path(__file__).resolve().parents[2] / "plugins"
PLUGIN_ID = "alan-example"
PANEL_ID = "people"


@pytest.fixture(scope="module")
def registry():
    assert PLUGINS_ROOT.is_dir(), f"缺少插件目录: {PLUGINS_ROOT}"
    reg = load_seed_plugins(PLUGINS_ROOT)
    errors = [e for e in reg.errors if e.plugin_id == PLUGIN_ID]
    assert not errors, f"{PLUGIN_ID} 加载失败: {[str(e) for e in errors]}"
    return reg


def _talk(registry, state):
    snapshot = read_person_panel(registry, state, PLUGIN_ID, PANEL_ID)
    return snapshot["characters"][0]["actions"]["talk"]


def test_talk_follows_map_position(registry):
    state = start_new_game()
    assert _talk(registry, state)["enabled"] is True

    moved = move_player(
        state, "base.secret_realm", expected_version=state.world.core.state_version
    ).state
    away = _talk(registry, moved)
    assert away["enabled"] is False
    assert "青石村口" in away["reason"]

    back = move_player(
        moved, "base.village", expected_version=moved.world.core.state_version
    ).state
    assert _talk(registry, back)["enabled"] is True


def test_panel_version_tracks_map_move(registry):
    state = start_new_game()
    moved = move_player(state, "base.secret_realm", expected_version=1).state

    snapshot = read_person_panel(registry, moved, PLUGIN_ID, PANEL_ID)
    assert snapshot["state_version"] == moved.world.core.state_version == 2
    assert get_map_view(moved).current_location_id == "base.secret_realm"
