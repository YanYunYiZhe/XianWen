"""纯数据插件加载入口。

v1（api_version = "1"）编译成 legacy Event，服务旧网页回合；
v2（api_version = "2"）编译成 SeedEvent，服务新种子回合。
"""

from xianwen.plugins.errors import PluginLoadError
from xianwen.plugins.loader import load_plugin
from xianwen.plugins.models import (
    LoadedPlugin,
    LoadedSeedPlugin,
    PluginRegistry,
    SeedPluginRegistry,
)
from xianwen.plugins.registry import load_plugins
from xianwen.plugins.seed_loader import load_seed_plugin
from xianwen.plugins.seed_registry import load_seed_plugins

__all__ = [
    "LoadedPlugin",
    "LoadedSeedPlugin",
    "PluginLoadError",
    "PluginRegistry",
    "SeedPluginRegistry",
    "load_plugin",
    "load_plugins",
    "load_seed_plugin",
    "load_seed_plugins",
]
