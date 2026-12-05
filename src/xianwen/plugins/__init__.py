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
from xianwen.plugins.map_action import (
    MapMoveError,
    MapMovePlan,
    MapMoveRequest,
    MapMoveResult,
    execute_map_move,
    prepare_map_move,
)
from xianwen.plugins.map_host import MapHostUnavailable, core_map_view, core_move_player
from xianwen.plugins.map_panel import (
    MapLocationView,
    MapView,
    move_blocked_reason,
    project_map_view,
    read_map_panel,
    require_map_plugin,
)
from xianwen.plugins.models import (
    LoadedPlugin,
    LoadedSeedPlugin,
    PluginRegistry,
    SeedPluginRegistry,
)
from xianwen.plugins.person_action import (
    PersonActionPlan,
    PersonActionRequest,
    PersonActionResult,
    PluginActionError,
    execute_person_action,
    prepare_person_action,
)
from xianwen.plugins.person_events import collect_plugin_seeds
from xianwen.plugins.person_panel import (
    PluginPanelError,
    list_plugin_entries,
    list_plugin_ui,
    read_person_panel,
)
from xianwen.plugins.registry import load_plugins
from xianwen.plugins.seed_loader import load_seed_plugin
from xianwen.plugins.seed_registry import load_seed_plugins
from xianwen.plugins.ui import MapPanel, MapPlugin, PluginUI, is_map_ui

__all__ = [
    "collect_plugin_seeds",
    "CONFIG_FILENAME",
    "MapHostUnavailable",
    "MapLocationView",
    "MapMoveError",
    "MapMovePlan",
    "MapMoveRequest",
    "MapMoveResult",
    "MapPanel",
    "MapPlugin",
    "MapView",
    "LoadedPlugin",
    "LoadedSeedPlugin",
    "PersonActionPlan",
    "PersonActionRequest",
    "PersonActionResult",
    "PluginActionError",
    "PluginConfig",
    "PluginConfigError",
    "PluginLoadError",
    "PluginPanelError",
    "PluginRegistry",
    "PluginUI",
    "SeedPluginRegistry",
    "core_map_view",
    "core_move_player",
    "execute_map_move",
    "execute_person_action",
    "is_map_ui",
    "list_plugin_entries",
    "list_plugin_ui",
    "load_plugin",
    "load_plugin_config",
    "load_plugins",
    "load_seed_plugin",
    "load_seed_plugins",
    "move_blocked_reason",
    "prepare_map_move",
    "prepare_person_action",
    "project_map_view",
    "read_map_panel",
    "read_person_panel",
    "require_map_plugin",
]
