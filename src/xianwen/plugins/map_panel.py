"""地图面板的只读投影：已登记地点、当前位置和不可移动原因。

地点与原因都来自核心：优先用 ``core.get_map_view``（PR39）的视图，核心还没有
该入口时按同一套规则在本地投影。插件不得自带地点表。

投影不写状态，也不产生新版本；出错时抛 ``PluginPanelError``，与人物面板
使用同一套错误码。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from xianwen.core.state.game_state import GameState
from xianwen.core.state.world_state import LocationRecord
from xianwen.plugins.map_host import core_map_view
from xianwen.plugins.models import SeedPluginRegistry
from xianwen.plugins.person_panel import PluginPanelError
from xianwen.plugins.ui import MapPlugin

# 与核心 map_travel._unavailable_reason 保持逐字一致，避免面板与核心各说一套。
ENDED_REASON = "本局已结束，不能移动。"
PENDING_REASON = "请先完成当前事件，再前往其他地点。"
SAME_LOCATION_REASON = "你已经在此地。"
UNKNOWN_ORIGIN_NAME = "未知地点"


@dataclass(frozen=True, slots=True)
class MapLocationView:
    """一个地点的公开投影。"""

    id: str
    name: str
    description: str
    is_current: bool
    can_move_to: bool
    reason: str


@dataclass(frozen=True, slots=True)
class MapView:
    """当前局的地图投影，与核心 MapView 同构。"""

    current_location_id: str | None
    locations: tuple[MapLocationView, ...]

    def location(self, location_id: str) -> MapLocationView | None:
        return next((item for item in self.locations if item.id == location_id), None)


def project_map_view(state: GameState) -> MapView:
    """取核心视图；核心尚未提供 ``get_map_view`` 时用同一规则本地投影。"""
    core_view: Any = core_map_view(state)
    if core_view is not None:
        return MapView(
            current_location_id=core_view.current_location_id,
            locations=tuple(
                MapLocationView(
                    id=item.id,
                    name=item.name,
                    description=item.description,
                    is_current=item.is_current,
                    can_move_to=item.can_travel,
                    reason=item.unavailable_reason or "",
                )
                for item in core_view.locations
            ),
        )
    return _local_view(state, state.world.dynamic.locations)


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
) -> dict[str, object]:
    """投影地图面板；只读当前快照，不写版本与插件状态。"""
    map_plugin = require_map_plugin(registry, plugin_id, panel_id)
    panel = map_plugin.panel
    view = project_map_view(state)
    blocked = move_blocked_reason(state)
    rows: list[dict[str, object]] = [
        {
            "id": item.id,
            "name": item.name,
            "description": item.description,
            "is_current": item.is_current,
            "can_move_to": item.can_move_to,
            "reason": item.reason,
        }
        for item in view.locations
    ]
    return {
        "plugin_id": plugin_id,
        "panel_id": panel_id,
        "data_source": "map",
        "title": panel.title,
        "state_version": state.world.core.state_version,
        panel.current_key: view.current_location_id or "",
        panel.locations_key: rows,
        panel.blocked_key: blocked,
        "move": {
            "id": panel.move.id,
            "label": panel.move.label,
            "enabled": not blocked,
            "reason": blocked,
        },
    }


def _local_view(
    state: GameState, locations: tuple[LocationRecord, ...]
) -> MapView:
    """核心没有地图视图时的等价投影，规则与 PR39 保持一致。"""
    rows: list[MapLocationView] = []
    for place in locations:
        is_current = place.id == state.player.location_id
        reason = _unavailable_reason(state, place.id)
        rows.append(
            MapLocationView(
                id=place.id,
                name=place.name,
                description=place.description,
                is_current=is_current,
                can_move_to=reason == "",
                reason=reason,
            )
        )
    return MapView(state.player.location_id, tuple(rows))


def _unavailable_reason(state: GameState, target_location_id: str) -> str:
    if state.ended:
        return ENDED_REASON
    if state.pending is not None:
        return PENDING_REASON
    if target_location_id == state.player.location_id:
        return SAME_LOCATION_REASON
    return ""
