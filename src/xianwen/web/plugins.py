"""Web 侧的插件注册表装配。

浏览器只处理已通过加载校验的插件：目录缺失时返回空注册表，
基础游戏照常运行，不会因为插件问题打不开页面。
本局名单由宿主显式传入：开局勾选或存档里的 ``plugin_state``。
"""

import os
from collections.abc import Collection, Mapping
from dataclasses import replace
from pathlib import Path

from xianwen.core import BASE_SEEDS, SeedEvent
from xianwen.core.events.seed import seed_fingerprint
from xianwen.core.state.game_state import GameState
from xianwen.core.state.plugin_characters import register_plugin_characters
from xianwen.core.state.world_state import CharacterRecord
from xianwen.plugins import (
    LoadedSeedPlugin,
    PluginConfigError,
    PluginLoadError,
    SeedPluginRegistry,
    collect_plugin_seeds,
    list_plugin_ui,
    load_plugin_config,
    load_seed_plugins,
)
from xianwen.plugins.config import CONFIG_FILENAME
from xianwen.plugins.people import MeterField, PluginUI
from xianwen.web.save import PLUGIN_STATE_SCHEMA, PluginMeta

PLUGIN_ROOT_ENV = "XIANWEN_PLUGIN_ROOT"
DEFAULT_PLUGIN_ROOT = "plugins"


def plugin_root() -> Path:
    """插件根目录，可用环境变量覆盖，便于测试与部署。"""
    return Path(os.environ.get(PLUGIN_ROOT_ENV, DEFAULT_PLUGIN_ROOT))


def load_registry(
    root: Path | None = None, *, enabled: Collection[str] | None = None
) -> SeedPluginRegistry:
    """读取插件目录，只加载本局名单内的插件。

    ``enabled`` 为 None 时沿用 ``plugins.toml`` 的静态默认名单；显式空集合
    表示本局不启用任何插件。目录不存在或整个根目录不可读时返回空注册表。
    """
    target = plugin_root() if root is None else root
    if not target.is_dir():
        missing = () if enabled is None else tuple(sorted(enabled))
        return SeedPluginRegistry(missing=missing)
    try:
        return load_seed_plugins(
            target, enabled=None if enabled is None else frozenset(enabled)
        )
    except (PluginLoadError, PluginConfigError):
        return SeedPluginRegistry()


def installed_plugins(root: Path | None = None) -> tuple[LoadedSeedPlugin, ...]:
    """当前目录下能成功加载的全部插件，不受静态启停配置影响。"""
    target = plugin_root() if root is None else root
    if not target.is_dir():
        return ()
    candidates = frozenset(path.name for path in target.iterdir() if path.is_dir())
    try:
        return load_seed_plugins(target, enabled=candidates).plugins
    except (PluginLoadError, PluginConfigError):
        return ()


def plugin_options(root: Path | None = None) -> list[dict[str, object]]:
    """开始页的勾选项：已安装插件与静态默认名单。"""
    target = plugin_root() if root is None else root
    plugins = installed_plugins(target)
    if not plugins:
        return []
    defaults = _default_enabled(target)
    return [
        {
            "id": plugin.id,
            "name": plugin.name,
            "version": plugin.version,
            "checked": defaults is None or plugin.id in defaults,
        }
        for plugin in sorted(plugins, key=lambda item: item.id)
    ]


def current_meta(plugin: LoadedSeedPlugin) -> PluginMeta:
    """当前安装声明的安装信息，统一插件的私有进度版本来源。"""
    schema = PLUGIN_STATE_SCHEMA
    if plugin.person is not None:
        schema = plugin.person.people.state_schema
    return PluginMeta(plugin.version, plugin.api_version, schema)


def compatible_ids(
    registry: SeedPluginRegistry, stored: Mapping[str, PluginMeta], state: GameState
) -> frozenset[str]:
    """存档条目与当前安装接口、进度版本和人物进度都一致的插件 ID。"""
    return frozenset(
        plugin.id
        for plugin in registry.plugins
        if plugin.id in stored
        and _compatible(stored[plugin.id], current_meta(plugin))
        and _progress_compatible(plugin, state)
    )


def effective_plugins(
    registry: SeedPluginRegistry, stored: Mapping[str, PluginMeta], state: GameState
) -> dict[str, PluginMeta]:
    """写档用名单：兼容插件刷新为当前安装版本，其余保留存档条目。

    插件目录缺失、本局未启用、版本不兼容或人物进度不符合当前声明时，
    名单和进度都原样保留。
    """
    effective = dict(stored)
    available = compatible_ids(registry, stored, state)
    for plugin in registry.plugins:
        if plugin.id in available and plugin.id != locked_plugin_id(state, stored):
            effective[plugin.id] = current_meta(plugin)
    return effective


def visible_entries(
    registry: SeedPluginRegistry, stored: Mapping[str, PluginMeta], state: GameState
) -> tuple[PluginUI, ...]:
    """顶栏可见的人物入口，只保留通过兼容校验的插件。"""
    available = compatible_ids(registry, stored, state)
    return tuple(ui for ui in list_plugin_ui(registry) if ui.plugin_id in available)


def navigation_entries(registry: SeedPluginRegistry) -> tuple[PluginUI, ...]:
    """顶栏可见的人物入口，已按插件的 slot / order 排序。"""
    return list_plugin_ui(registry)


def _compatible(stored: PluginMeta, current: PluginMeta) -> bool:
    return (
        stored.api_version == current.api_version
        and stored.state_schema == current.state_schema
    )


def _progress_compatible(plugin: LoadedSeedPlugin, state: GameState) -> bool:
    """人物进度必须落在当前声明的人物、字段、类型和计量范围内。"""
    person_plugin = plugin.person
    if person_plugin is None:
        return True
    people = person_plugin.people
    allowed = {
        person.id: frozenset(people.state_defaults) | frozenset(person.state_defaults)
        for person in people.characters
    }
    meter_max = {
        field.key: field.max
        for field in person_plugin.ui.panel.fields
        if isinstance(field, MeterField)
    }
    for record in state.world.dynamic.plugin_states:
        if record.plugin_id != plugin.id:
            continue
        person_id, separator, field = record.key.rpartition(".")
        if not separator:
            return False
        fields = allowed.get(person_id)
        if fields is None or field not in fields:
            return False
        expected = type(people.state_defaults[field])
        if type(record.value) is not expected:
            return False
        maximum = meter_max.get(field)
        if maximum is not None:
            value = record.value
            if not isinstance(value, int) or isinstance(value, bool):
                return False
            if not 0 <= value <= maximum:
                return False
    return True


def _default_enabled(root: Path) -> frozenset[str] | None:
    """静态默认名单；配置缺失时全部启用，配置非法时不预勾选。"""
    try:
        return load_plugin_config(root / CONFIG_FILENAME).enabled
    except PluginConfigError:
        return frozenset()


def plugin_config_error(root: Path | None = None) -> str | None:
    """插件启停配置非法时的提示，避免静默预勾选全部插件。"""
    target = plugin_root() if root is None else root
    try:
        load_plugin_config(target / CONFIG_FILENAME)
    except PluginConfigError:
        return "插件启停配置 plugins.toml 无效，未预勾选任何插件，请手动选择。"
    return None


def collect_turn_seeds(
    state: GameState, stored: Mapping[str, PluginMeta]
) -> tuple[SeedEvent, ...]:
    """按本局名单、兼容规则和人物条件组装年度可信种子。"""
    registry = load_registry(enabled=stored)
    available = compatible_ids(registry, stored, state)
    registry = replace(
        registry, plugins=tuple(p for p in registry.plugins if p.id in available)
    )
    return (*BASE_SEEDS, *collect_plugin_seeds(registry, state))


def locked_plugin_id(state: GameState, stored: Mapping[str, PluginMeta]) -> str | None:
    pending = state.pending
    if pending is None:
        return None
    if any(
        item.id == pending.seed_id
        for item in state.world.dynamic.generated_content.events
    ):
        return None
    if pending.source_plugin_id is not None:
        return pending.source_plugin_id
    # 兼容旧 pending：核心事件优先，不把 gen 正式 ID 按前缀归属插件。
    if pending.seed_id in {
        seed.id for seed in BASE_SEEDS
    } or pending.seed_id.startswith("base.foreshadow."):
        return None
    prefix = pending.seed_id.partition(".")[0]
    return prefix if prefix in stored else None


def locked_plugin_error(
    state: GameState, stored: Mapping[str, PluginMeta], seeds: tuple[SeedEvent, ...]
) -> str | None:
    plugin_id = locked_plugin_id(state, stored)
    if plugin_id is None or state.pending is None:
        return None
    seed = next(
        (
            seed
            for seed in seeds
            if seed.id == state.pending.seed_id and seed.source_plugin_id == plugin_id
        ),
        None,
    )
    if seed is None:
        return "当前事件所属插件缺失或不兼容，请恢复插件后继续。"
    if state.pending.seed_fingerprint is None:
        return "旧事件缺少锁定规则记录，无法安全结算，请保留存档并重新开局。"
    if state.pending.seed_fingerprint != seed_fingerprint(seed):
        return "当前事件的插件内容已改变，请恢复锁定时的插件后继续。"
    return None


def register_available_characters(
    state: GameState, stored: Mapping[str, PluginMeta]
) -> GameState:
    """年度准备前补登记本局兼容插件的公开人物；已锁定回合保持原样。"""
    if state.pending is not None or state.ended:
        return state
    registry = load_registry(enabled=stored)
    available = compatible_ids(registry, stored, state)
    for plugin in registry.plugins:
        if plugin.id in available and plugin.person is not None:
            state = register_plugin_characters(
                state,
                plugin.id,
                tuple(
                    CharacterRecord(p.id, p.name, p.subtitle)
                    for p in plugin.person.people.characters
                ),
            )
    return state
