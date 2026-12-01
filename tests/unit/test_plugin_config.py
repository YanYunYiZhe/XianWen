"""插件启停配置测试。"""

from pathlib import Path

import pytest

from xianwen.plugins import (
    PluginConfig,
    PluginConfigError,
    load_plugin_config,
    load_plugins,
    load_seed_plugins,
)

_V2_MANIFEST = """\
[plugin]
id = "{plugin_id}"
name = "测试插件"
version = "0.1.0"
api_version = "2"
"""

_V1_MANIFEST = _V2_MANIFEST.replace('"2"', '"1"')

_EVENTS = """\
[[events]]
id = "{plugin_id}.meet"
fallback_scene_text = "测试场景。"

[[events.choices]]
id = "talk"
fallback_label = "交谈"
fallback_result_text = "你聊了几句。"
effect = {{ cultivation_delta = 1 }}

[[events.choices]]
id = "leave"
fallback_label = "离开"
fallback_result_text = "你离开了。"
effect = {{ cultivation_delta = 0 }}
"""


def _write_plugin(root: Path, plugin_id: str, *, api_version: str = "2") -> Path:
    directory = root / plugin_id
    content = directory / "content"
    content.mkdir(parents=True)
    manifest = _V2_MANIFEST if api_version == "2" else _V1_MANIFEST
    (directory / "plugin.toml").write_text(
        manifest.format(plugin_id=plugin_id),
        encoding="utf-8",
    )
    (content / "events.toml").write_text(
        _EVENTS.format(plugin_id=plugin_id),
        encoding="utf-8",
    )
    return directory


def _write_config(root: Path, text: str) -> None:
    (root / "plugins.toml").write_text(text, encoding="utf-8")


def test_missing_config_loads_all_plugins(tmp_path: Path) -> None:
    _write_plugin(tmp_path, "alpha")
    _write_plugin(tmp_path, "beta")

    registry = load_seed_plugins(tmp_path)

    assert [plugin.id for plugin in registry.plugins] == ["alpha", "beta"]
    assert registry.disabled == ()


def test_config_enabled_list_filters_plugins(tmp_path: Path) -> None:
    _write_plugin(tmp_path, "alpha")
    _write_plugin(tmp_path, "beta")
    _write_config(tmp_path, 'enabled = ["alpha"]\n')

    registry = load_seed_plugins(tmp_path)

    assert [plugin.id for plugin in registry.plugins] == ["alpha"]
    assert registry.disabled == ("beta",)
    assert [event.id for event in registry.events] == ["alpha.meet"]


def test_disabled_broken_plugin_is_not_parsed(tmp_path: Path) -> None:
    _write_plugin(tmp_path, "alpha")
    broken = _write_plugin(tmp_path, "beta")
    (broken / "content" / "events.toml").write_text(
        _EVENTS.format(plugin_id="beta").replace(
            "fallback_scene_text",
            "scene",
        ),
        encoding="utf-8",
    )
    _write_config(tmp_path, 'enabled = ["alpha"]\n')

    registry = load_seed_plugins(tmp_path)

    assert [plugin.id for plugin in registry.plugins] == ["alpha"]
    assert registry.errors == ()
    assert registry.disabled == ("beta",)


def test_explicit_enabled_overrides_config(tmp_path: Path) -> None:
    _write_plugin(tmp_path, "alpha")
    _write_plugin(tmp_path, "beta")
    _write_config(tmp_path, 'enabled = ["alpha"]\n')

    registry = load_seed_plugins(tmp_path, enabled=frozenset({"beta"}))

    assert [plugin.id for plugin in registry.plugins] == ["beta"]
    assert registry.disabled == ("alpha",)


def test_empty_enabled_disables_all_plugins(tmp_path: Path) -> None:
    _write_plugin(tmp_path, "alpha")
    _write_plugin(tmp_path, "beta")
    _write_config(tmp_path, "enabled = []\n")

    registry = load_seed_plugins(tmp_path)

    assert registry.plugins == ()
    assert registry.events == ()
    assert registry.errors == ()
    assert registry.disabled == ("alpha", "beta")


@pytest.mark.parametrize("api_version", ["1", "2"])
def test_missing_enabled_ids_are_reported(tmp_path: Path, api_version: str) -> None:
    _write_plugin(tmp_path, "alpha", api_version=api_version)
    _write_plugin(tmp_path, "disabled", api_version=api_version)
    (tmp_path / "broken").mkdir()
    (tmp_path / "also-missing").touch()
    _write_config(
        tmp_path, 'enabled = ["alpha", "missing-plugin", "broken", "also-missing"]\n'
    )
    load = load_plugins if api_version == "1" else load_seed_plugins

    registry = load(tmp_path)

    assert [plugin.id for plugin in registry.plugins] == ["alpha"]
    assert registry.disabled == ("disabled",)
    assert registry.missing == ("also-missing", "missing-plugin")
    assert [error.plugin_id for error in registry.errors] == ["broken"]

    explicit = load(tmp_path, enabled=frozenset({"alpha", "absent"}))
    assert explicit.missing == ("absent",)
    assert explicit.errors == ()


def test_v1_loader_respects_config(tmp_path: Path) -> None:
    _write_plugin(tmp_path, "alpha", api_version="1")
    _write_plugin(tmp_path, "beta", api_version="1")
    _write_config(tmp_path, 'enabled = ["beta"]\n')

    registry = load_plugins(tmp_path)

    assert [plugin.id for plugin in registry.plugins] == ["beta"]
    assert registry.disabled == ("alpha",)


def test_load_plugin_config_reads_enabled_list(tmp_path: Path) -> None:
    path = tmp_path / "plugins.toml"
    path.write_text('enabled = ["alpha", "beta"]\n', encoding="utf-8")

    assert load_plugin_config(path) == PluginConfig(
        enabled=frozenset({"alpha", "beta"})
    )


def test_load_plugin_config_missing_file_enables_all(tmp_path: Path) -> None:
    assert load_plugin_config(tmp_path / "plugins.toml") == PluginConfig()


def test_unknown_config_field_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "plugins.toml"
    path.write_text('enable = ["alpha"]\n', encoding="utf-8")

    with pytest.raises(PluginConfigError, match="unknown plugins.toml field"):
        load_plugin_config(path)


def test_enabled_must_be_a_list(tmp_path: Path) -> None:
    path = tmp_path / "plugins.toml"
    path.write_text('enabled = "alpha"\n', encoding="utf-8")

    with pytest.raises(PluginConfigError, match="must be a list"):
        load_plugin_config(path)


@pytest.mark.parametrize(
    "entry",
    ['"Alpha"', '"a_b"', '" alpha"', '"alpha "', '""', '"1alpha"', '"base"', "1"],
)
def test_enabled_entries_must_be_valid_plugin_ids(tmp_path: Path, entry: str) -> None:
    _write_config(tmp_path, f"enabled = [{entry}]\n")

    with pytest.raises(
        PluginConfigError, match="invalid plugins.toml enabled plugin id"
    ):
        load_plugin_config(tmp_path / "plugins.toml")
