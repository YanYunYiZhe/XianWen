"""面向 Web 的人物入口和面板查询。"""

from typing import Literal

from xianwen.core.state.game_state import GameState
from xianwen.core.state.world_state import JsonScalar
from xianwen.plugins.models import SeedPluginRegistry
from xianwen.plugins.people import (
    PUBLIC_STATE_TEXT_FIELDS,
    AtLeast,
    AtLocation,
    BelowLimit,
    Condition,
    DifferentYear,
    MeterField,
    Person,
    PersonAction,
    PersonPlugin,
    PluginUI,
    StateValue,
    YearAtLeast,
)


class PluginPanelError(LookupError):
    """提供可映射为面板 HTTP 错误的稳定标识。"""

    def __init__(
        self,
        code: Literal["plugin_unavailable", "invalid_panel", "action_failed"],
        message: str,
        *,
        reason: Literal["not_enabled", "missing", "incompatible", "runtime_error"]
        | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.reason = reason


def list_plugin_ui(registry: SeedPluginRegistry) -> tuple[PluginUI, ...]:
    """列出通过加载校验的人物入口，按 SPI 的顺序排列。"""
    return tuple(
        sorted(
            (
                plugin.person.ui
                for plugin in registry.plugins
                if plugin.person is not None
            ),
            key=lambda ui: (ui.entry.slot, ui.entry.order, ui.plugin_id, ui.entry.id),
        )
    )


def list_plugin_entries(registry: SeedPluginRegistry) -> tuple[PluginUI, ...]:
    """列出全部导航入口，人物面板与地图面板共用同一条排序规则。

    宿主在还没有地图页面时继续用 ``list_plugin_ui``；接入地图后改用本函数，
    否则地图插件的入口不会出现在顶栏。
    """
    entries: list[PluginUI] = []
    for plugin in registry.plugins:
        if plugin.person is not None:
            entries.append(plugin.person.ui)
        elif plugin.map_plugin is not None:
            entries.append(plugin.map_plugin.ui)
    return tuple(
        sorted(
            entries,
            key=lambda ui: (ui.entry.slot, ui.entry.order, ui.plugin_id, ui.entry.id),
        )
    )


def read_person_panel(
    registry: SeedPluginRegistry, state: GameState, plugin_id: str, panel_id: str
) -> dict[str, object]:
    """从当前快照投影面板。查询不修改游戏或插件状态。"""
    person_plugin = require_person_panel(registry, plugin_id, panel_id)
    panel = person_plugin.panel
    people = person_plugin.people
    actions = {action.id: action for action in people.actions}
    stored = stored_person_state(state, plugin_id)
    location_names = {
        location.id: location.name for location in state.world.dynamic.locations
    }
    items: list[dict[str, object]] = []
    for person in people.characters:
        values = read_person_state(people.state_defaults, person, stored)
        text = {
            "name": person.name,
            "subtitle": person.subtitle,
            "location_name": location_names.get(person.location_id, person.location_id),
        }
        item: dict[str, object] = {
            "id": person.id,
            panel.primary_key: text[panel.primary_key],
            panel.secondary_key: text[panel.secondary_key],
        }
        for field in panel.fields:
            if isinstance(field, MeterField) or field.key in PUBLIC_STATE_TEXT_FIELDS:
                item[field.key] = values[field.key]
            else:
                item[field.key] = text[field.key]
        statuses = {}
        for button in panel.actions:
            reason_text = action_unavailable_reason(
                actions[button.id], person, values, state
            )
            statuses[button.id] = {
                "enabled": reason_text is None,
                "reason": reason_text,
            }
        item["actions"] = statuses
        items.append(item)
    return {
        "plugin_id": plugin_id,
        "panel_id": panel_id,
        "state_version": state.world.core.state_version,
        panel.items_key: items,
    }


def require_person_panel(
    registry: SeedPluginRegistry, plugin_id: str, panel_id: str
) -> PersonPlugin:
    """使用本局注册结果查找已启用的人物面板。"""
    plugin = next((item for item in registry.plugins if item.id == plugin_id), None)
    if plugin is None:
        reason: Literal["not_enabled", "missing", "incompatible"] = "not_enabled"
        if plugin_id in registry.missing:
            reason = "missing"
        elif any(error.plugin_id == plugin_id for error in registry.errors):
            reason = "incompatible"
        raise PluginPanelError(
            "plugin_unavailable", "本局的人物插件不可用。", reason=reason
        )
    person_plugin = plugin.person
    if person_plugin is None or person_plugin.panel.id != panel_id:
        raise PluginPanelError("invalid_panel", "没有找到此人物面板。")
    return person_plugin


def stored_person_state(state: GameState, plugin_id: str) -> dict[str, JsonScalar]:
    """只取指定插件命名空间中的私有状态。"""
    return {
        record.key: record.value
        for record in state.world.dynamic.plugin_states
        if record.plugin_id == plugin_id
    }


def read_person_state(
    defaults: dict[str, StateValue], person: Person, stored: dict[str, JsonScalar]
) -> dict[str, StateValue]:
    """按声明初值与已持久化记录还原人物私有状态。"""
    values = {**defaults, **person.state_defaults}
    for key in values:
        record_key = f"{person.id}.{key}"
        if record_key not in stored:
            continue
        override = stored[record_key]
        if override is None or type(override) is not type(values[key]):
            raise PluginPanelError(
                "action_failed", "人物进度格式无效。", reason="runtime_error"
            )
        values[key] = override
    return values


def action_unavailable_reason(
    action: PersonAction,
    person: Person,
    values: dict[str, StateValue],
    state: GameState,
) -> str | None:
    """使用同一动作条件语义判断首个阻止行动的原因。"""
    if state.ended:
        return "本局已结束。"
    if person.id not in action.target_ids:
        return "该人物不支持此行动。"
    return first_unmet_condition(action.conditions, person, values, state)


def first_unmet_condition(
    conditions: tuple[Condition, ...],
    person: Person,
    values: dict[str, StateValue],
    state: GameState,
) -> str | None:
    """行动按钮和候选事件共用当前快照中的条件。"""
    for condition in conditions:
        match condition:
            case AtLocation():
                satisfied = state.player.location_id == person.location_id
            case DifferentYear():
                satisfied = values[condition.key] != state.world.core.year
            case BelowLimit():
                value = values[condition.key]
                satisfied = type(value) is int and value < condition.value
            case AtLeast():
                value = values[condition.key]
                satisfied = type(value) is int and value >= condition.value
            case YearAtLeast():
                satisfied = state.world.core.year >= condition.value
            case _:
                satisfied = values[condition.key] == condition.value
        if not satisfied:
            return condition.reason
    return None
