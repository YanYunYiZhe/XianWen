"""地图面板插件：ui.json 独立于 people.json 的加载契约。"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from xianwen.core import start_new_game
from xianwen.plugins.errors import PluginLoadError
from xianwen.plugins.person_panel import (
    PluginPanelError,
    list_plugin_ui,
    read_person_panel,
)
from xianwen.plugins.registry import PluginRegistry
from xianwen.plugins.seed_loader import load_seed_plugin

ALAN_EXAMPLE = Path(__file__).resolve().parents[2] / "plugins" / "alan-example"

MANIFEST = """[plugin]
id = "map-example"
name = "舆图示例"
version = "0.1.0"
api_version = "2"
"""

PANEL = {
    "id": "places",
    "title": "云州舆图",
    "kind": "list_detail",
    "provider": "core.map",
    "items_key": "locations",
    "primary_key": "name",
    "fields": [
        {"key": "name", "label": "地点", "kind": "text"},
        {"key": "status", "label": "位置", "kind": "text"},
    ],
    "actions": [{"id": "travel", "label": "前往", "style": "secondary"}],
}


def _write_ui(directory: Path, **panel: object) -> None:
    merged = {**PANEL, **panel}
    payload = {
        "plugin_id": "map-example",
        "plugin_version": "0.1.0",
        "api_version": "2",
        "entry": {
            "id": merged["id"],
            "slot": "game.navigation",
            "order": 200,
            "label": "舆图",
        },
        "panel": merged,
    }
    (directory / "ui.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )


EVENTS = """[[events]]
id = "map-example.rest"
fallback_scene_text = "你在村口坐了一会儿。"
category = "social"
weight = 1
location_ids = ["base.village"]

[[events.choices]]
id = "ok"
fallback_label = "起身"
fallback_result_text = "你拍拍衣角，继续赶路。"
result_hint = "稍作歇脚。"
effect = { cultivation_delta = 1 }

[[events.choices]]
id = "wait"
fallback_label = "再坐一会"
fallback_result_text = "日头偏西，你才慢慢起身。"
result_hint = "多歇了一会儿。"
effect = { cultivation_delta = 0 }
"""


def _plugin_dir(root: Path, *, events: bool = False) -> Path:
    directory = root / "map-example"
    (directory / "content").mkdir(parents=True)
    (directory / "plugin.toml").write_text(MANIFEST, encoding="utf-8")
    if events:
        (directory / "content" / "events.toml").write_text(EVENTS, encoding="utf-8")
    return directory


def test_ui_only_plugin_loads_without_people_and_events(tmp_path: Path) -> None:
    directory = _plugin_dir(tmp_path)
    _write_ui(directory)

    plugin = load_seed_plugin(directory)

    assert plugin.person is not None
    assert plugin.person.people is None
    assert plugin.person.ui.panel.provider == "core.map"
    assert plugin.events == ()
    assert list_plugin_ui(PluginRegistry((plugin,), ()))[0].panel.provider == "core.map"


def test_people_only_plugin_requires_ui(tmp_path: Path) -> None:
    directory = _plugin_dir(tmp_path, events=True)
    (directory / "content" / "people.json").write_text("{}", encoding="utf-8")

    with pytest.raises(PluginLoadError, match="missing ui.json"):
        load_seed_plugin(directory)


def test_ui_without_provider_still_requires_people(tmp_path: Path) -> None:
    directory = _plugin_dir(tmp_path, events=True)
    _write_ui(directory, provider="person")

    with pytest.raises(PluginLoadError, match="missing content/people.json"):
        load_seed_plugin(directory)


def test_invalid_people_reports_the_actual_file(tmp_path: Path) -> None:
    directory = _plugin_dir(tmp_path, events=True)
    _write_ui(directory)
    (directory / "content" / "people.json").write_text("{", encoding="utf-8")

    with pytest.raises(PluginLoadError, match="invalid person declaration"):
        load_seed_plugin(directory)


def test_map_panel_rejects_meter_field(tmp_path: Path) -> None:
    directory = _plugin_dir(tmp_path)
    _write_ui(
        directory,
        fields=[
            {"key": "name", "label": "地点", "kind": "text"},
            {"key": "affinity", "label": "好感", "kind": "meter", "max": 5},
        ],
    )

    with pytest.raises(PluginLoadError, match="core.map panel fields must be text"):
        load_seed_plugin(directory)


def test_map_panel_has_no_events_requirement_but_keeps_them_if_present(
    tmp_path: Path,
) -> None:
    directory = _plugin_dir(tmp_path)
    (directory / "content" / "events.toml").write_text(EVENTS, encoding="utf-8")
    _write_ui(directory)

    plugin = load_seed_plugin(directory)

    assert len(plugin.events) == 1


def test_person_panel_requires_secondary_key(tmp_path: Path) -> None:
    directory = tmp_path / "alan-example"
    shutil.copytree(ALAN_EXAMPLE, directory)
    payload = json.loads((directory / "ui.json").read_text(encoding="utf-8"))
    payload["panel"].pop("secondary_key")
    (directory / "ui.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )

    with pytest.raises(PluginLoadError, match="person panel requires secondary_key"):
        load_seed_plugin(directory)


def test_map_panel_cannot_be_projected_as_person_panel(tmp_path: Path) -> None:
    directory = _plugin_dir(tmp_path)
    _write_ui(directory)
    registry = PluginRegistry((load_seed_plugin(directory),), ())

    with pytest.raises(PluginPanelError, match="不能按人物面板投影"):
        read_person_panel(registry, start_new_game(), "map-example", "places")
