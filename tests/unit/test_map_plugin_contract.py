"""地图插件契约：没有事件和人物也能加载，移动只走核心端口。"""

import json
from dataclasses import replace
from pathlib import Path
from random import Random
from typing import Any

import pytest

from xianwen.core import ENDING_INITIATED, GameState, prepare_turn, start_new_game
from xianwen.core.events import map_travel
from xianwen.core.state.world_state import (
    apply_state_transition,
    build_state_transition,
)
from xianwen.plugins import (
    MapHostUnavailable,
    MapMoveError,
    MapMoveRequest,
    PluginPanelError,
    execute_map_move,
    list_plugin_entries,
    list_plugin_ui,
    load_seed_plugins,
    prepare_map_move,
    read_map_panel,
)

_PLUGIN_ID = "map-example"
_PANEL_ID = "world_map"
_ROOT = Path(__file__).resolve().parents[2]


def _ui_doc(plugin_id: str = _PLUGIN_ID, **panel_overrides: Any) -> dict[str, Any]:
    panel: dict[str, Any] = {
        "id": _PANEL_ID,
        "title": "山河舆图",
        "kind": "map_view",
        "data_source": "map",
        "locations_key": "locations",
        "current_key": "current_location_id",
        "blocked_key": "blocked_reason",
        "move": {
            "id": "move",
            "label": "前往",
            "result_text": "你从{from_name}动身，前往{to_name}。",
        },
    }
    panel.update(panel_overrides)
    return {
        "plugin_id": plugin_id,
        "plugin_version": "0.1.0",
        "api_version": "2",
        "entry": {
            "id": panel["id"],
            "label": "舆图",
            "slot": "game.navigation",
            "order": 30,
        },
        "panel": panel,
    }


def _write_map_plugin(
    root: Path, *, plugin_id: str = _PLUGIN_ID, ui: dict[str, Any] | None = None
) -> None:
    folder = root / plugin_id
    folder.mkdir(parents=True)
    (folder / "plugin.toml").write_text(
        f'[plugin]\nid = "{plugin_id}"\nname = "地图插件"\n'
        'version = "0.1.0"\napi_version = "2"\n',
        encoding="utf-8",
    )
    document = _ui_doc(plugin_id) if ui is None else ui
    (folder / "ui.json").write_text(
        json.dumps(document, ensure_ascii=False), encoding="utf-8"
    )


def _registry(tmp_path: Path) -> Any:
    return load_seed_plugins(tmp_path, enabled=frozenset({_PLUGIN_ID}))


def _move(state: Any, *, target_location_id: str, expected_version: int) -> Any:
    """测试替身：只换位置并加一版，模拟核心的合法移动结果。"""
    world = apply_state_transition(
        state.world,
        build_state_transition(state.world, expected_version=expected_version),
    )
    return replace(
        state,
        player=replace(state.player, location_id=target_location_id),
        world=world,
    )


def _request(state: Any, **overrides: Any) -> MapMoveRequest:
    payload: dict[str, Any] = {
        "plugin_id": _PLUGIN_ID,
        "panel_id": _PANEL_ID,
        "action_id": "move",
        "target_location_id": "base.secret_realm",
        "expected_version": state.world.core.state_version,
    }
    payload.update(overrides)
    return MapMoveRequest.model_validate(payload)


def test_map_plugin_loads_without_events_and_people(tmp_path: Path) -> None:
    _write_map_plugin(tmp_path)
    registry = _registry(tmp_path)

    assert registry.errors == ()
    assert [plugin.id for plugin in registry.plugins] == [_PLUGIN_ID]
    plugin = registry.plugins[0]
    assert plugin.events == ()
    assert plugin.person is None
    assert plugin.map_plugin is not None
    assert plugin.map_plugin.panel.kind == "map_view"
    assert plugin.map_plugin.panel.data_source == "map"
    assert plugin.map_plugin.panel.move.id == "move"
    # 地图入口不进人物列表，但进全部导航入口。
    assert list_plugin_ui(registry) == ()
    assert [ui.plugin_id for ui in list_plugin_entries(registry)] == [_PLUGIN_ID]


def test_map_panel_reads_core_locations_and_blocks_current(tmp_path: Path) -> None:
    _write_map_plugin(tmp_path)
    state = start_new_game()
    snapshot = read_map_panel(_registry(tmp_path), state, _PLUGIN_ID, _PANEL_ID)

    assert snapshot["data_source"] == "map"
    assert snapshot["current_location_id"] == "base.village"
    assert snapshot["blocked_reason"] == ""
    assert snapshot["move"] == {
        "id": "move",
        "label": "前往",
        "enabled": True,
        "reason": "",
    }
    rows = {row["id"]: row for row in snapshot["locations"]}
    assert rows["base.village"]["is_current"] is True
    assert rows["base.village"]["can_move_to"] is False
    assert rows["base.village"]["reason"] == "你已经在此地。"
    assert rows["base.secret_realm"]["can_move_to"] is True
    assert rows["base.secret_realm"]["reason"] == ""
    # 地点表来自核心基础内容，插件没有自带地点。
    assert "base.village" in rows and len(rows) >= 2


def test_map_panel_is_blocked_by_pending_turn_and_ending(tmp_path: Path) -> None:
    _write_map_plugin(tmp_path)
    registry = _registry(tmp_path)

    pending = prepare_turn(start_new_game(), Random(0))
    assert pending.pending is not None
    snapshot = read_map_panel(registry, pending, _PLUGIN_ID, _PANEL_ID)
    assert snapshot["blocked_reason"] == "请先完成当前事件，再前往其他地点。"
    assert snapshot["move"]["enabled"] is False
    assert all(row["can_move_to"] is False for row in snapshot["locations"])

    ended = replace(start_new_game(), ended=True, ending_id=ENDING_INITIATED)
    ended_snapshot = read_map_panel(registry, ended, _PLUGIN_ID, _PANEL_ID)
    assert ended_snapshot["blocked_reason"] == "本局已结束，不能移动。"


def test_move_uses_core_port_and_returns_new_view(tmp_path: Path) -> None:
    _write_map_plugin(tmp_path)
    registry = _registry(tmp_path)
    state = start_new_game()

    result = execute_map_move(registry, state, _request(state), move=_move)

    assert result.state.player.location_id == "base.secret_realm"
    assert result.state.world.core.state_version == state.world.core.state_version + 1
    assert result.state.world.core.year == state.world.core.year
    assert result.previous_location_id == "base.village"
    assert result.message == "你从青石村口动身，前往落霞古涧。"
    assert result.view["current_location_id"] == "base.secret_realm"
    rows = {row["id"]: row for row in result.view["locations"]}
    assert rows["base.secret_realm"]["is_current"] is True
    # 移动不写插件私有状态。
    assert result.state.world.dynamic.plugin_states == ()


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"expected_version": 1}, "stale_version"),
        ({"action_id": "travel"}, "invalid_action"),
        ({"target_location_id": "base.nowhere"}, "invalid_target"),
        ({"target_location_id": "base.village"}, "already_there"),
    ],
)
def test_move_rejects_bad_requests_without_side_effects(
    tmp_path: Path, overrides: dict[str, Any], code: str
) -> None:
    _write_map_plugin(tmp_path)
    registry = _registry(tmp_path)
    state = start_new_game()
    state = replace(
        state,
        world=replace(state.world, core=replace(state.world.core, state_version=2)),
    )

    with pytest.raises(MapMoveError) as caught:
        prepare_map_move(registry, state, _request(state, **overrides))

    assert caught.value.code == code
    assert state.player.location_id == "base.village"


def test_move_is_refused_after_ending_and_during_pending(tmp_path: Path) -> None:
    _write_map_plugin(tmp_path)
    registry = _registry(tmp_path)

    ended = replace(start_new_game(), ended=True, ending_id=ENDING_INITIATED)
    with pytest.raises(MapMoveError) as game_over:
        prepare_map_move(registry, ended, _request(ended))
    assert game_over.value.code == "game_ended"

    pending = prepare_turn(start_new_game(), Random(0))
    with pytest.raises(MapMoveError) as waiting:
        prepare_map_move(registry, pending, _request(pending))
    assert waiting.value.code == "turn_pending"


def test_move_reports_map_unavailable_when_port_has_no_entry(tmp_path: Path) -> None:
    """核心接口缺失由注入端口表达；默认端口已直连核心，不会走到这里。"""
    _write_map_plugin(tmp_path)
    state = start_new_game()

    def missing(state: Any, *, target_location_id: str, expected_version: int) -> Any:
        raise MapHostUnavailable("核心尚未提供 move_player")

    with pytest.raises(MapMoveError) as caught:
        execute_map_move(_registry(tmp_path), state, _request(state), move=missing)

    assert caught.value.code == "map_unavailable"
    assert state.player.location_id == "base.village"


def test_core_move_signature_failure_is_logged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _write_map_plugin(tmp_path)
    state = start_new_game()

    def incompatible_signature(state: GameState, target_location_id: str) -> None:
        raise AssertionError("the incompatible function body should not run")

    monkeypatch.setattr(map_travel, "move_player", incompatible_signature)

    with pytest.raises(MapMoveError) as caught:
        execute_map_move(_registry(tmp_path), state, _request(state))

    assert caught.value.code == "move_failed"
    assert "map_travel.move_player" in caplog.text
    assert "expected_version" in caplog.text
    assert state.player.location_id == "base.village"


def test_move_rejects_core_result_that_breaks_the_contract(tmp_path: Path) -> None:
    _write_map_plugin(tmp_path)
    state = start_new_game()

    def broken(state: Any, *, target_location_id: str, expected_version: int) -> Any:
        return start_new_game()

    with pytest.raises(MapMoveError) as caught:
        execute_map_move(_registry(tmp_path), state, _request(state), move=broken)

    assert caught.value.code == "move_failed"


def test_unknown_plugin_and_panel_use_panel_errors(tmp_path: Path) -> None:
    _write_map_plugin(tmp_path)
    registry = load_seed_plugins(tmp_path, enabled=frozenset({_PLUGIN_ID, "absent"}))
    state = start_new_game()

    with pytest.raises(PluginPanelError) as missing:
        read_map_panel(registry, state, "absent", _PANEL_ID)
    assert missing.value.code == "plugin_unavailable"
    assert missing.value.reason == "missing"

    with pytest.raises(PluginPanelError) as wrong_panel:
        read_map_panel(registry, state, _PLUGIN_ID, "people")
    assert wrong_panel.value.code == "invalid_panel"


@pytest.mark.parametrize(
    "panel",
    [
        {"data_source": None},
        {"kind": "list_detail"},
        {"locations": [{"id": "base.village"}]},
        {"move": {"id": "move", "label": "前往", "result_text": "去{where}"}},
        {"move": {"id": "move", "label": "前往", "result_text": "去{to_name.foo}"}},
        {"locations_key": "move"},
        {"locations_key": "panel_id"},
    ],
)
def test_bad_map_declaration_is_isolated(tmp_path: Path, panel: dict[str, Any]) -> None:
    overrides = {key: value for key, value in panel.items() if value is not None}
    document = _ui_doc(**overrides)
    if panel.get("data_source", "") is None:
        del document["panel"]["data_source"]
    _write_map_plugin(tmp_path, ui=document)

    registry = _registry(tmp_path)

    assert registry.plugins == ()
    assert [error.plugin_id for error in registry.errors] == [_PLUGIN_ID]


def test_map_entry_requires_matching_panel_id(tmp_path: Path) -> None:
    document = _ui_doc()
    document["entry"]["id"] = "other_map"
    _write_map_plugin(tmp_path, ui=document)

    registry = _registry(tmp_path)

    assert registry.plugins == ()
    assert registry.errors[0].plugin_id == _PLUGIN_ID


def test_map_plugin_may_also_register_events(tmp_path: Path) -> None:
    _write_map_plugin(tmp_path)
    content = tmp_path / _PLUGIN_ID / "content"
    content.mkdir()
    (content / "events.toml").write_text(
        f"""\
[[events]]
id = "{_PLUGIN_ID}.scout"
fallback_scene_text = "你在山口探路。"

[[events.choices]]
id = "go"
fallback_label = "继续"
fallback_result_text = "你继续前行。"
effect = {{ cultivation_delta = 0 }}

[[events.choices]]
id = "back"
fallback_label = "折返"
fallback_result_text = "你折返回去。"
effect = {{ cultivation_delta = 0 }}
""",
        encoding="utf-8",
    )

    registry = _registry(tmp_path)

    assert registry.errors == ()
    assert [event.id for event in registry.events] == [f"{_PLUGIN_ID}.scout"]
    assert registry.plugins[0].map_plugin is not None


def test_map_panel_cannot_carry_person_content(tmp_path: Path) -> None:
    _write_map_plugin(tmp_path)
    content = tmp_path / _PLUGIN_ID / "content"
    content.mkdir()
    (content / "people.json").write_text(
        json.dumps(
            {
                "state_schema": 1,
                "characters": [
                    {
                        "id": f"{_PLUGIN_ID}.alan",
                        "name": "阿岚",
                        "subtitle": "村口采药女",
                        "location_id": "base.village",
                    }
                ],
                "state_defaults": {},
                "actions": [],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    registry = _registry(tmp_path)

    assert registry.plugins == ()
    assert [error.plugin_id for error in registry.errors] == [_PLUGIN_ID]


def test_core_map_interface_is_used_when_present(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """按 PR39 的真实形状验证接缝：位置参数 + MapMoveResult。"""
    from types import SimpleNamespace

    _write_map_plugin(tmp_path)
    registry = _registry(tmp_path)
    state = start_new_game()
    calls: list[tuple[str, int]] = []

    def fake_view(state: Any) -> Any:
        places = []
        for place in state.world.dynamic.locations:
            is_current = place.id == state.player.location_id
            places.append(
                SimpleNamespace(
                    id=place.id,
                    name=place.name,
                    description=place.description,
                    is_current=is_current,
                    can_travel=not is_current,
                    unavailable_reason="你已经在此地。" if is_current else None,
                )
            )
        return SimpleNamespace(
            current_location_id=state.player.location_id, locations=tuple(places)
        )

    def fake_move(state: Any, target_location_id: str, *, expected_version: int) -> Any:
        calls.append((target_location_id, expected_version))
        return SimpleNamespace(
            state=_move(
                state,
                target_location_id=target_location_id,
                expected_version=expected_version,
            ),
            from_location_id=state.player.location_id,
            target_location_id=target_location_id,
        )

    monkeypatch.setattr(map_travel, "get_map_view", fake_view)
    monkeypatch.setattr(map_travel, "move_player", fake_move)

    view = read_map_panel(registry, state, _PLUGIN_ID, _PANEL_ID)
    assert view["current_location_id"] == "base.village"
    rows = {row["id"]: row for row in view["locations"]}
    assert rows["base.village"]["can_move_to"] is False

    result = execute_map_move(registry, state, _request(state))
    assert calls == [("base.secret_realm", state.world.core.state_version)]
    assert result.state.player.location_id == "base.secret_realm"
    assert result.view["current_location_id"] == "base.secret_realm"


def test_blocked_text_matches_core_word_for_word() -> None:
    """平台上只剩整块封锁文案；必须与核心逐字一致，否则两边各说一套。"""
    from xianwen.plugins.map_panel import (
        ENDED_REASON,
        PENDING_REASON,
        SAME_LOCATION_REASON,
        move_blocked_reason,
    )

    ended = replace(start_new_game(), ended=True, ending_id=ENDING_INITIATED)
    ended_view = map_travel.get_map_view(ended)
    assert move_blocked_reason(ended) == ENDED_REASON
    assert {item.unavailable_reason for item in ended_view.locations} == {ENDED_REASON}

    pending = prepare_turn(start_new_game(), Random(0))
    pending_view = map_travel.get_map_view(pending)
    assert move_blocked_reason(pending) == PENDING_REASON
    assert {item.unavailable_reason for item in pending_view.locations} == {
        PENDING_REASON
    }

    current = start_new_game()
    here = next(
        item for item in map_travel.get_map_view(current).locations if item.is_current
    )
    assert here.unavailable_reason == SAME_LOCATION_REASON


def test_existing_person_and_event_plugins_still_load() -> None:
    registry = load_seed_plugins(_ROOT / "plugins")

    assert registry.errors == ()
    by_id = {plugin.id: plugin for plugin in registry.plugins}
    assert set(by_id) == {"alan-example", "official-example", "map-example"}
    # 人物插件保持原样：有人物内容、人物面板，不会被当成地图插件。
    assert by_id["alan-example"].person is not None
    assert by_id["alan-example"].map_plugin is None
    # 纯事件插件同样保持兼容。
    assert by_id["official-example"].person is None
    assert by_id["official-example"].map_plugin is None
    # 地图插件只有地图面板，不会被当成人物插件。
    assert by_id["map-example"].person is None
    assert by_id["map-example"].map_plugin is not None
    assert by_id["official-example"].events
