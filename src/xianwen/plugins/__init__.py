"""纯数据插件加载入口。

v1（api_version = "1"）编译成 legacy Event，服务旧网页回合；
v2（api_version = "2"）编译成 SeedEvent，服务新种子回合。

启停配置：插件根目录的 ``plugins.toml`` 写 ``enabled = [...]``；
显式传给 ``load_plugins`` / ``load_seed_plugins`` 的 ``enabled`` 优先。
"""

from xianwen.plugins.config import (
    CONFIG_FILENAME,
    PluginConfig,
    load_plugin_config,
)
from xianwen.plugins.errors import PluginConfigError, PluginLoadError
from xianwen.plugins.loader import load_plugin
from xianwen.plugins.models import (
    LoadedPlugin,
    LoadedSeedPlugin,
    PluginRegistry,
    SeedPluginRegistry,
)
from xianwen.plugins.person_panel import (
    PluginPanelError,
    list_plugin_ui,
    read_person_panel,
)
from xianwen.plugins.registry import load_plugins
from xianwen.plugins.seed_loader import load_seed_plugin
from xianwen.plugins.seed_registry import load_seed_plugins

__all__ = [
    "CONFIG_FILENAME",
    "LoadedPlugin",
    "LoadedSeedPlugin",
    "PluginConfig",
    "PluginConfigError",
    "PluginLoadError",
    "PluginPanelError",
    "PluginRegistry",
    "SeedPluginRegistry",
    "list_plugin_ui",
    "load_plugin",
    "load_plugin_config",
    "load_plugins",
    "load_seed_plugin",
    "load_seed_plugins",
    "read_person_panel",
]
