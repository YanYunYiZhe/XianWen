"""加载成功后的插件快照。"""

from dataclasses import dataclass

from xianwen.core.events.seed import SeedEvent
from xianwen.core.legacy.models import Event
from xianwen.plugins.errors import PluginLoadError
from xianwen.plugins.people import PersonPlugin
from xianwen.plugins.ui import MapPlugin


@dataclass(frozen=True, slots=True)
class LoadedPlugin:
    """一份已通过校验的纯数据插件。"""

    id: str
    name: str
    version: str
    api_version: str
    events: tuple[Event, ...]


@dataclass(frozen=True, slots=True)
class PluginRegistry:
    """一次目录扫描的结果。失败插件不会进入 plugins。"""

    plugins: tuple[LoadedPlugin, ...] = ()
    errors: tuple[PluginLoadError, ...] = ()
    disabled: tuple[str, ...] = ()  # 被启停配置排除、未加载的插件 ID
    missing: tuple[str, ...] = ()  # 启用名单中没有对应目录的插件 ID

    @property
    def events(self) -> tuple[Event, ...]:
        """已注册的插件事件，不包含基础事件。"""
        return tuple(event for plugin in self.plugins for event in plugin.events)


@dataclass(frozen=True, slots=True)
class LoadedSeedPlugin:
    """一份编译成新种子回合事件的纯数据插件。

    person 与 map_plugin 互斥：人物插件带 people.json，地图插件只有地图面板。
    事件、人物、地图面板三者至少要有一个，由加载器保证。
    """

    id: str
    name: str
    version: str
    api_version: str
    events: tuple[SeedEvent, ...]
    person: PersonPlugin | None = None
    map_plugin: MapPlugin | None = None


@dataclass(frozen=True, slots=True)
class SeedPluginRegistry:
    """api_version = "2" 插件的一次目录扫描结果。"""

    plugins: tuple[LoadedSeedPlugin, ...] = ()
    errors: tuple[PluginLoadError, ...] = ()
    disabled: tuple[str, ...] = ()  # 被启停配置排除、未加载的插件 ID
    missing: tuple[str, ...] = ()  # 启用名单中没有对应目录的插件 ID

    @property
    def events(self) -> tuple[SeedEvent, ...]:
        """已注册的插件种子事件，不包含基础事件。"""
        return tuple(event for plugin in self.plugins for event in plugin.events)
