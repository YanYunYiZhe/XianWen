"""api_version = "2" 插件内容注册测试。"""

from pathlib import Path

import pytest

from xianwen.core.events.narrative import render_fallback_event
from xianwen.core.events.seed_turn import apply_seed_choice
from xianwen.core.events.selection import is_seed_eligible
from xianwen.core.events.start import start_new_game
from xianwen.plugins import (
    PluginLoadError,
    load_seed_plugin,
    load_seed_plugins,
)

_MANIFEST = """\
[plugin]
id = "official-example"
name = "官方示例插件"
version = "0.1.0"
api_version = "2"
"""

_EVENTS = """\
[[events]]
id = "official-example.meet_traveler"
fallback_scene_text = "青石镇外，一位旅人正在歇脚。"
category = "social"
weight = 2
tags = ["traveler"]

[[events.choices]]
id = "talk"
fallback_label = "上前攀谈"
fallback_result_text = "你与旅人论道，修为有所增长。"
effect = { cultivation_delta = 1 }

[[events.choices]]
id = "leave"
fallback_label = "绕开离开"
fallback_result_text = "你继续赶路，修为没有变化。"
effect = { cultivation_delta = 0 }
"""


def _write_plugin(
    root: Path,
    plugin_id: str = "official-example",
    *,
    manifest: str | None = None,
    events: str | None = None,
) -> Path:
    directory = root / plugin_id
    content = directory / "content"
    content.mkdir(parents=True)
    (directory / "plugin.toml").write_text(
        manifest if manifest is not None else _MANIFEST,
        encoding="utf-8",
    )
    (content / "events.toml").write_text(
        events if events is not None else _EVENTS,
        encoding="utf-8",
    )
    return directory


def test_legal_plugin_becomes_seed_event(tmp_path: Path) -> None:
    loaded = load_seed_plugin(_write_plugin(tmp_path))

    assert loaded.id == "official-example"
    assert loaded.api_version == "2"
    seed = loaded.events[0]
    assert seed.id == "official-example.meet_traveler"
    assert seed.category == "social"
    assert seed.weight == 2
    assert seed.tags == ("traveler",)
    assert seed.source_plugin_id == "official-example"
    assert seed.fallback_scene_text == "青石镇外，一位旅人正在歇脚。"
    assert seed.choices[0].effects[0].effect_type == "cultivation_delta"
    assert seed.choices[0].effects[0].amount == 1


def test_seed_event_completes_core_turn(tmp_path: Path) -> None:
    seed = load_seed_plugin(_write_plugin(tmp_path)).events[0]
    state = start_new_game()

    rendered = render_fallback_event(seed)
    result = apply_seed_choice(
        state,
        seed,
        rendered,
        "talk",
        expected_version=state.world.core.state_version,
    )

    assert result.state.player.cultivation == 1
    assert result.state.chronicle[-1].event_id == seed.id
    assert result.result_text == "你与旅人论道，修为有所增长。"


def test_required_state_blocks_ineligible_seed(tmp_path: Path) -> None:
    events = _EVENTS.replace(
        'category = "social"',
        'category = "social"\nrequired_state = { min_year = 3 }',
    )

    seed = load_seed_plugin(_write_plugin(tmp_path, events=events)).events[0]

    assert is_seed_eligible(start_new_game(), seed) is False


def test_unknown_effect_field_is_rejected(tmp_path: Path) -> None:
    events = _EVENTS.replace(
        "effect = { cultivation_delta = 1 }",
        "effect = { cultivation_delta = 1, reputation = 1 }",
    )

    with pytest.raises(PluginLoadError) as caught:
        load_seed_plugin(_write_plugin(tmp_path, events=events))

    assert "unknown effect field" in caught.value.reason


def test_v1_manifest_is_rejected_by_seed_loader(tmp_path: Path) -> None:
    manifest = _MANIFEST.replace('api_version = "2"', 'api_version = "1"')

    with pytest.raises(PluginLoadError) as caught:
        load_seed_plugin(_write_plugin(tmp_path, manifest=manifest))

    assert 'plugin.api_version must be "2"' in caught.value.reason


def test_broken_plugin_does_not_stop_scan(tmp_path: Path) -> None:
    _write_plugin(
        tmp_path,
        "official-example",
        events=_EVENTS.replace("fallback_scene_text", "scene"),
    )
    _write_plugin(
        tmp_path,
        "road-notes",
        manifest=_MANIFEST.replace("official-example", "road-notes"),
        events=_EVENTS.replace("official-example", "road-notes"),
    )

    registry = load_seed_plugins(tmp_path)

    assert [plugin.id for plugin in registry.plugins] == ["road-notes"]
    assert registry.errors[0].plugin_id == "official-example"
    assert [event.id for event in registry.events] == ["road-notes.meet_traveler"]
