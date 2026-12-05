"""地图面板的只读投影：已登记地点、当前位置和不可移动原因。

地点来源只有核心：基础地点表加本局已登记地点，插件不得自带地点表。
投影不写状态，也不产生新版本；出错时抛 ``PluginPanelError``，与人物面板
使用同一套错误码。
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

from xianwen.core.events.base_content import BASE_LOCATIONS
from xianwen.core.state.game_state import GameState
from xianwen.core.state.world_state import LocationRecord
from xianwen.plugins.models import SeedPluginRegistry
from xianwen.plugins.person_panel import PluginPanelError
from xianwen.plugins.ui import MapPlugin

ENDED_REASON = "本局已结束。"
PENDING_REASON = "本年事件尚未结算，暂时无法动身。"
SAME_LOCATION_REASON = "你已在此地。"


def list_map_locations(state: GameState) -> tuple[LocationRecord, ...]:
    """基础地点在前，本局登记的地点在后；同名 ID 以本局记录为准。"""
    known: dict[str, LocationRecord] = {place.id: place for place in BASE_LOCATIONS}
    for place in state.world.dynamic.locations:
        known[place.id] = place
    current = state.player.location_id
    if current is not None and current not in known:
        known[current] = LocationRecord(id=current, name=current)
    return tuple(known.values())


def move_blocked_reason(state: GameState) -> str:
    """整块地图的移动封锁原因；空字符串表示可以动身。"""
    if state.ended:
        return ENDED_REASON
    if state.pending is not None:
        return PENDING_REASON
    return ""


def require_map_plugin(
    registry: SeedPluginRegistry, plugin_id: str, panel_id: str
) -> MapPlugin:
    """在本局注册结果里查找已启用的地图面板。"""
    plugin = next((item for item in registry.plugins if item.id == plugin_id), None)
    if plugin is None:
        reason: Literal["not_enabled", "missing", "incompatible"] = "not_enabled"
        if plugin_id in registry.missing:
            reason = "missing"
        elif any(error.plugin_id == plugin_id for error in registry.errors):
            reason = "incompatible"
        raise PluginPanelError(
            "plugin_unavailable", "本局的地图插件不可用。", reason=reason
        )
    map_plugin = plugin.map_plugin
    if map_plugin is None or map_plugin.panel.id != panel_id:
        raise PluginPanelError("invalid_panel", "没有找到此地图面板。")
    return map_plugin


def read_map_panel(
    registry: SeedPluginRegistry,
    state: GameState,
    plugin_id: str,
    panel_id: str,
    *,
    locations: Iterable[LocationRecord] | None = None,
) -> dict[str, object]:
    """投影地图面板；``locations`` 由宿主传入核心地图视图时优先使用。"""
    map_plugin = require_map_plugin(registry, plugin_id, panel_id)
    panel = map_plugin.panel
    current = state.player.location_id
    blocked = move_blocked_reason(state)
    rows: list[dict[str, object]] = []
    for place in locations if locations is not None else list_map_locations(state):
        is_current = place.id == current
        if blocked:
            can_move, reason = False, blocked
        elif is_current:
            can_move, reason = False, SAME_LOCATION_REASON
        else:
            can_move, reason = True, ""
        rows.append(
            {
                "id": place.id,
                "name": place.name,
                "description": place.description,
                "is_current": is_current,
                "can_move_to": can_move,
                "reason": reason,
            }
        )
    return {
        "plugin_id": plugin_id,
        "panel_id": panel_id,
        "data_source": "map",
        "title": panel.title,
        "state_version": state.world.core.state_version,
        panel.current_key: current or "",
        panel.locations_key: rows,
        panel.blocked_key: blocked,
        "move": {
            "id": panel.move.id,
            "label": panel.move.label,
            "enabled": not blocked,
            "reason": blocked,
        },
    }
