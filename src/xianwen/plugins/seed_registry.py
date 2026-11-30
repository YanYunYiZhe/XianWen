"""扫描 api_version = "2" 插件目录。一个插件失败不会阻止其他插件。"""

from pathlib import Path

from xianwen.core.events.base_content import BASE_SEEDS
from xianwen.plugins.errors import PluginLoadError
from xianwen.plugins.models import LoadedSeedPlugin, SeedPluginRegistry
from xianwen.plugins.seed_loader import load_seed_plugin


def load_seed_plugins(root: Path) -> SeedPluginRegistry:
    """按目录名顺序加载 root 下的 v2 插件。不修改基础事件。"""
    if not root.is_dir():
        raise PluginLoadError("", "plugin root is not a directory")

    plugins: list[LoadedSeedPlugin] = []
    errors: list[PluginLoadError] = []
    seen_plugin_ids: set[str] = set()
    seen_event_ids: set[str] = {seed.id for seed in BASE_SEEDS}
    for directory in sorted(path for path in root.iterdir() if path.is_dir()):
        try:
            loaded = load_seed_plugin(
                directory,
                reserved_event_ids=frozenset(seen_event_ids),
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
    return SeedPluginRegistry(plugins=tuple(plugins), errors=tuple(errors))
