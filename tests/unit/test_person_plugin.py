"""用 B1 的阿岚样例验证 v2 注册和面板查询。"""

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from xianwen.core import start_new_game
from xianwen.core.state.world_state import PluginStateRecord
from xianwen.plugins import (
    PluginPanelError,
    list_plugin_ui,
    load_seed_plugins,
    read_person_panel,
)

_EXAMPLE = Path(__file__).resolve().parents[2] / "docs/examples/alan-plugin-spi.json"
_EVENTS = """\
[[events]]
id = "{plugin_id}.meet"
fallback_scene_text = "你在村口遇见阿岚。"

[[events.choices]]
id = "stay"
fallback_label = "留下"
fallback_result_text = "你留在原处。"
effect = {{ cultivation_delta = 0 }}

[[events.choices]]
id = "leave"
fallback_label = "离开"
fallback_result_text = "你继续赶路。"
effect = {{ cultivation_delta = 0 }}
"""


@pytest.fixture
def example() -> dict[str, Any]:
    return json.loads(_EXAMPLE.read_text(encoding="utf-8"))


def _write_plugin(root: Path, example: dict[str, Any], plugin_id: str) -> None:
    folder = root / plugin_id
    content = folder / "content"
    content.mkdir(parents=True)
    (folder / "plugin.toml").write_text(
        f'[plugin]\nid = "{plugin_id}"\nname = "人物插件"\n'
        'version = "0.1.0"\napi_version = "2"\n',
        encoding="utf-8",
    )
    (content / "events.toml").write_text(
        _EVENTS.format(plugin_id=plugin_id), encoding="utf-8"
    )
    for section, file in (
        ("people", content / "people.json"),
        ("ui", folder / "ui.json"),
    ):
        declaration = json.dumps(example[section], ensure_ascii=False)
        file.write_text(
            declaration.replace("alan-example", plugin_id), encoding="utf-8"
        )


def test_panel_matches_example_and_reads_only_current_plugin(
    tmp_path: Path, example: dict[str, Any]
) -> None:
    _write_plugin(tmp_path, example, "alan-example")
    registry = load_seed_plugins(tmp_path, enabled=frozenset({"alan-example"}))
    state = start_new_game()
    state = replace(
        state,
        world=replace(
            state.world, core=replace(state.world.core, year=2, state_version=12)
        ),
    )
    assert registry.errors == ()
    assert list_plugin_ui(registry)[0].model_dump(mode="json") == example["ui"]
    assert (
        read_person_panel(registry, state, "alan-example", "people")
        == example["panel_before"]
    )

    saved = example["save_fragment"]["plugin_state"]["alan-example"]["character_state"]
    records = tuple(
        PluginStateRecord("alan-example", f"{person_id}.{key}", value)
        for person_id, progress in saved.items()
        for key, value in progress.items()
    ) + (PluginStateRecord("other-plugin", "alan-example.alan.affinity", 5),)
    state = replace(
        state,
        world=replace(
            state.world,
            core=replace(state.world.core, state_version=13),
            dynamic=replace(state.world.dynamic, plugin_states=records),
        ),
    )
    assert (
        read_person_panel(registry, state, "alan-example", "people")
        == (example["talk_success"]["view"])
    )
    moved = replace(
        state, player=replace(state.player, location_id="base.secret_realm")
    )
    panel = read_person_panel(registry, moved, "alan-example", "people")
    assert panel["characters"] == [
        {
            **example["talk_success"]["view"]["characters"][0],
            "actions": {
                "talk": {"enabled": False, "reason": "到青石村口才能与阿岚交谈。"}
            },
        }
    ]


def test_location_name_is_allowed_and_projected(
    tmp_path: Path, example: dict[str, Any]
) -> None:
    example["ui"]["panel"]["fields"].append(
        {"key": "location_name", "label": "地点", "kind": "text"}
    )
    _write_plugin(tmp_path, example, "alan-example")
    registry = load_seed_plugins(tmp_path, enabled=frozenset({"alan-example"}))
    state = start_new_game()
    village = next(
        place for place in state.world.dynamic.locations if place.id == "base.village"
    )

    assert registry.errors == ()
    view = read_person_panel(registry, state, "alan-example", "people")
    people = view["characters"]
    assert isinstance(people, list)
    assert people[0]["location_name"] == village.name


@pytest.mark.parametrize(
    "kind", ["location", "button", "private_field", "missing_file"]
)
def test_bad_person_plugin_is_isolated(
    tmp_path: Path, example: dict[str, Any], kind: str
) -> None:
    _write_plugin(tmp_path, example, "valid")
    if kind == "location":
        example["people"]["characters"][0]["location_id"] = "missing.location"
    elif kind == "button":
        example["ui"]["panel"]["actions"][0]["id"] = "unknown"
    elif kind == "private_field":
        example["ui"]["panel"]["fields"][0]["key"] = "talked_year"
    _write_plugin(tmp_path, example, "bad")
    if kind == "missing_file":
        (tmp_path / "bad" / "ui.json").unlink()

    registry = load_seed_plugins(tmp_path, enabled=frozenset({"valid", "bad"}))
    assert [plugin.id for plugin in registry.plugins] == ["valid"]
    assert [event.id for event in registry.events] == ["valid.meet"]
    assert [error.plugin_id for error in registry.errors] == ["bad"]
    disabled = load_seed_plugins(tmp_path, enabled=frozenset())
    assert disabled.errors == ()
    assert list_plugin_ui(disabled) == ()
    with pytest.raises(PluginPanelError) as caught:
        read_person_panel(disabled, start_new_game(), "bad", "people")
    assert caught.value.code == "plugin_unavailable"
    assert caught.value.reason == "not_enabled"


def test_entry_sorting_and_missing_panel(
    tmp_path: Path, example: dict[str, Any]
) -> None:
    _write_plugin(tmp_path, example, "alpha")
    _write_plugin(tmp_path, example, "beta")
    example["ui"]["entry"]["order"] = 1
    _write_plugin(tmp_path, example, "priority")
    registry = load_seed_plugins(
        tmp_path, enabled=frozenset({"alpha", "beta", "priority", "absent"})
    )
    assert [ui.plugin_id for ui in list_plugin_ui(registry)] == [
        "priority",
        "alpha",
        "beta",
    ]
    with pytest.raises(PluginPanelError) as missing:
        read_person_panel(registry, start_new_game(), "absent", "people")
    assert missing.value.reason == "missing"
    with pytest.raises(PluginPanelError) as wrong_panel:
        read_person_panel(registry, start_new_game(), "alpha", "wrong")
    assert wrong_panel.value.code == "invalid_panel"
