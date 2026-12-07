"""扫描 api_version = "2" 插件目录。一个插件失败不会阻止其他插件。"""

from pathlib import Path

from xianwen.core.events.base_content import BASE_SEEDS
from xianwen.plugins.config import resolve_enabled_plugin_ids
from xianwen.plugins.errors import PluginLoadError
from xianwen.plugins.models import LoadedSeedPlugin, SeedPluginRegistry
from xianwen.plugins.seed_loader import load_seed_plugin


def load_seed_plugins(
    root: Path,
    *,
    enabled: frozenset[str] | None = None,
    location_ids: frozenset[str] | None = None,
) -> SeedPluginRegistry:
    """按目录名顺序加载 root 下的 v2 插件。不修改基础事件。

    ``enabled`` 为 None 时读取 ``root/plugins.toml``；配置文件不存在则全部启用。
    显式传入的集合优先于配置文件。location_ids 默认使用基础地点。
    """
    if not root.is_dir():
        raise PluginLoadError("", "plugin root is not a directory")

    allowed = resolve_enabled_plugin_ids(root, enabled)
    plugins: list[LoadedSeedPlugin] = []
    errors: list[PluginLoadError] = []
    disabled: list[str] = []
    seen_plugin_ids: set[str] = set()
    seen_event_ids: set[str] = {seed.id for seed in BASE_SEEDS}
    directories = sorted(path for path in root.iterdir() if path.is_dir())
    for directory in directories:
        if allowed is not None and directory.name not in allowed:
            disabled.append(directory.name)
            continue
        try:
            loaded = load_seed_plugin(
                directory,
                reserved_event_ids=frozenset(seen_event_ids),
                location_ids=location_ids,
            )
        except PluginLoadError as exc:
            errors.append(exc)
            continue
        except OSError:
            errors.append(PluginLoadError(directory.name, "cannot read plugin files"))
            continue
        if loaded.id in seen_plugin_ids:
            errors.append(PluginLoadError(loaded.id, "plugin id is already registered"))
            continue
        seen_plugin_ids.add(loaded.id)
        seen_event_ids.update(event.id for event in loaded.events)
        plugins.append(loaded)
    return SeedPluginRegistry(
        plugins=tuple(plugins),
        errors=tuple(errors),
        disabled=tuple(disabled),
        missing=tuple(sorted(allowed.difference(path.name for path in directories)))
        if allowed is not None
        else (),
    )
