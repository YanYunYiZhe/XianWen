"""plugins/map-example：真实目录下的地图插件契约与和人物插件的交界。"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from random import Random
from typing import Any

import pytest

from xianwen import core as core_package
from xianwen.core import prepare_turn, start_new_game
from xianwen.core.state.world_state import (
    apply_state_transition,
    build_state_transition,
)
from xianwen.plugins import (
    MapMoveError,
    MapMoveRequest,
    execute_map_move,
    list_plugin_entries,
    load_seed_plugins,
    read_map_panel,
    read_person_panel,
)

PLUGIN_ID = "map-example"
PANEL_ID = "places"
ROOT = Path(__file__).resolve().parents[2]


def _registry(*enabled: str) -> Any:
    return load_seed_plugins(
        ROOT / "plugins", enabled=frozenset(enabled or (PLUGIN_ID,))
    )


def _request(state: Any, **overrides: Any) -> MapMoveRequest:
    payload: dict[str, Any] = {
        "plugin_id": PLUGIN_ID,
        "panel_id": PANEL_ID,
        "action_id": "travel",
        "target_location_id": "base.secret_realm",
        "expected_version": state.world.core.state_version,
    }
    payload.update(overrides)
    return MapMoveRequest.model_validate(payload)


def _stub_move(state: Any, *, target_location_id: str, expected_version: int) -> Any:
    """只换位置并加一版，模拟核心的合法移动结果。"""
    world = apply_state_transition(
        state.world,
        build_state_transition(state.world, expected_version=expected_version),
    )
    return replace(
        state,
        player=replace(state.player, location_id=target_location_id),
        world=world,
    )


def test_plugin_directory_needs_only_manifest_and_ui() -> None:
    plugin_dir = ROOT / "plugins" / PLUGIN_ID

    assert sorted(path.name for path in plugin_dir.iterdir()) == [
        "README.md",
        "plugin.toml",
        "ui.json",
    ]
    plugin = _registry().plugins[0]
    assert plugin.id == PLUGIN_ID
    assert plugin.events == ()
    assert plugin.person is None
    assert plugin.map_plugin is not None
    assert plugin.map_plugin.panel.kind == "map_view"
    assert plugin.map_plugin.panel.data_source == "map"


def test_entry_is_listed_with_declared_order() -> None:
    entries = list_plugin_entries(_registry())

    assert [(ui.plugin_id, ui.entry.id, ui.entry.order) for ui in entries] == [
        (PLUGIN_ID, PANEL_ID, 200)
    ]


def test_panel_projects_core_locations() -> None:
    snapshot = read_map_panel(_registry(), start_new_game(), PLUGIN_ID, PANEL_ID)

    assert snapshot["title"] == "云州舆图"
    assert snapshot["data_source"] == "map"
    assert snapshot["current_location_id"] == "base.village"
    assert snapshot["blocked_reason"] == ""
    rows = {row["id"]: row for row in snapshot["locations"]}
    assert rows["base.village"]["is_current"] is True
    assert rows["base.village"]["can_move_to"] is False
    assert rows["base.secret_realm"]["can_move_to"] is True
    assert snapshot["move"]["id"] == "travel"
    assert snapshot["move"]["enabled"] is True


def test_pending_turn_blocks_every_move() -> None:
    pending = prepare_turn(start_new_game(), Random(0))
    assert pending.pending is not None

    snapshot = read_map_panel(_registry(), pending, PLUGIN_ID, PANEL_ID)

    assert snapshot["blocked_reason"] == "请先完成当前事件，再前往其他地点。"
    assert snapshot["move"] == {
        "id": "travel",
        "label": "前往",
        "enabled": False,
        "reason": "请先完成当前事件，再前往其他地点。",
    }
    assert all(row["can_move_to"] is False for row in snapshot["locations"])


def test_move_reprojects_and_keeps_year() -> None:
    registry = _registry()
    state = start_new_game()

    result = execute_map_move(registry, state, _request(state), move=_stub_move)

    assert result.state.player.location_id == "base.secret_realm"
    assert result.state.world.core.state_version == state.world.core.state_version + 1
    assert result.state.world.core.year == state.world.core.year
    assert result.message == "你从青石村口动身，前往落霞古涧。"
    assert result.view["current_location_id"] == "base.secret_realm"
    assert result.state.world.dynamic.plugin_states == ()


def test_map_and_person_plugins_interlock_after_move() -> None:
    registry = _registry(PLUGIN_ID, "alan-example")
    state = start_new_game()

    moved = execute_map_move(registry, state, _request(state), move=_stub_move)
    panel = read_person_panel(registry, moved.state, "alan-example", "people")

    alan = next(
        item for item in panel["characters"] if item["id"] == "alan-example.alan"
    )
    assert alan["actions"]["talk"] == {
        "enabled": False,
        "reason": "到青石村口才能与阿岚交谈。",
    }

    back = execute_map_move(
        registry,
        moved.state,
        _request(moved.state, target_location_id="base.village"),
        move=_stub_move,
    )
    restored = read_person_panel(registry, back.state, "alan-example", "people")
    alan = next(
        item for item in restored["characters"] if item["id"] == "alan-example.alan"
    )
    assert alan["actions"]["talk"]["enabled"] is True


def test_stale_version_is_rejected_without_side_effects() -> None:
    registry = _registry()
    state = start_new_game()
    stale = state.world.core.state_version + 1

    with pytest.raises(MapMoveError) as excinfo:
        execute_map_move(
            registry, state, _request(state, expected_version=stale), move=_stub_move
        )

    assert excinfo.value.code == "stale_version"
    assert state.player.location_id == "base.village"


@pytest.mark.skipif(
    getattr(core_package, "move_player", None) is None,
    reason="等 #46 合入 develop 后才有核心移动入口",
)
def test_real_core_move_end_to_end() -> None:
    registry = _registry(PLUGIN_ID, "alan-example")
    state = start_new_game()

    result = execute_map_move(registry, state, _request(state))

    assert result.state.player.location_id == "base.secret_realm"
    assert result.state.world.core.state_version == state.world.core.state_version + 1
    assert result.message == "你从青石村口动身，前往落霞古涧。"
    panel = read_person_panel(registry, result.state, "alan-example", "people")
    alan = next(
        item for item in panel["characters"] if item["id"] == "alan-example.alan"
    )
    assert alan["actions"]["talk"]["enabled"] is False
    assert "青石村口" in alan["actions"]["talk"]["reason"]
    assert json.dumps(result.view, ensure_ascii=False)
