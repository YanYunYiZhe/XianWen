"""Web 侧的插件注册表装配。

浏览器只处理已通过加载校验的插件：目录缺失时返回空注册表，
基础游戏照常运行，不会因为插件问题打不开页面。
"""

import os
from pathlib import Path

from xianwen.plugins import (
    PluginLoadError,
    SeedPluginRegistry,
    list_plugin_ui,
    load_seed_plugins,
)
from xianwen.plugins.people import PluginUI

PLUGIN_ROOT_ENV = "XIANWEN_PLUGIN_ROOT"
DEFAULT_PLUGIN_ROOT = "plugins"


def plugin_root() -> Path:
    """插件根目录，可用环境变量覆盖，便于测试与部署。"""
    return Path(os.environ.get(PLUGIN_ROOT_ENV, DEFAULT_PLUGIN_ROOT))


def load_registry(root: Path | None = None) -> SeedPluginRegistry:
    """读取插件目录；目录不存在或整个根目录不可读时返回空注册表。"""
    target = plugin_root() if root is None else root
    if not target.is_dir():
        return SeedPluginRegistry()
    try:
        return load_seed_plugins(target)
    except PluginLoadError:
        return SeedPluginRegistry()


def navigation_entries(registry: SeedPluginRegistry) -> tuple[PluginUI, ...]:
    """顶栏可见的人物入口，已按插件的 slot / order 排序。"""
    return list_plugin_ui(registry)
