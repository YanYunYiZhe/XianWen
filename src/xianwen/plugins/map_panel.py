"""地图面板的只读投影：已登记地点、当前位置和不可移动原因。

地点与原因全部来自核心 ``map_travel.get_map_view``：平台不复制地点表，也不
另算一套“能不能走”的规则，只把核心视图翻译成面板声明的键。插件不得自带
地点表。

投影不写状态，也不产生新版本；出错时抛 ``PluginPanelError``，与人物面板
使用同一套错误码。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from xianwen.core.state.game_state import GameState
from xianwen.plugins.map_host import core_map_view
from xianwen.plugins.models import SeedPluginRegistry
from xianwen.plugins.person_panel import PluginPanelError
from xianwen.plugins.ui import MapPlugin

# 只在整块封锁（panel.blocked_reason）时使用；地点级的“不可前往”原因一律
# 用核心给出的原文。tests/unit/test_map_plugin_contract.py 有逐字一致性断言。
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
    """把核心地图视图翻译成面板投影；顺序、地点与原因都不改写。"""
    core_view = core_map_view(state)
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
