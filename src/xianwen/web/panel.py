"""把插件面板声明与查询结果转换为通用模板结构。

这一层只认识字典，不 import 插件模块：插件接口合并后，路由把声明和查询结果
传进来即可渲染；在此之前测试可以直接用文档样例作为输入。
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


class PanelViewError(ValueError):
    """面板声明与数据不一致，供路由映射为 4xx。"""


@dataclass(frozen=True, slots=True)
class PanelValue:
    """面板上的一个展示字段。"""

    key: str
    label: str
    kind: str
    text: str = ""
    value: int = 0
    maximum: int = 0
    percent: int = 0


@dataclass(frozen=True, slots=True)
class PanelButton:
    """面板上的一个行动按钮及其可用性。"""

    id: str
    label: str
    style: str
    enabled: bool
    reason: str


@dataclass(frozen=True, slots=True)
class PanelItem:
    """面板列表中的一项，例如一个人物。"""

    id: str
    primary: str
    secondary: str
    values: tuple[PanelValue, ...]
    buttons: tuple[PanelButton, ...]


@dataclass(frozen=True, slots=True)
class PanelView:
    """模板只需要这一个结构，不接触插件原始字段。"""

    title: str
    plugin_id: str
    panel_id: str
    state_version: int
    items: tuple[PanelItem, ...]


def build_panel_view(
    declaration: Mapping[str, Any], snapshot: Mapping[str, Any]
) -> PanelView:
    """用插件 ui 声明和面板查询结果生成模板视图。"""
    panel = _mapping(declaration, "panel")
    panel_id = _text(panel, "id")
    if _text(snapshot, "panel_id") != panel_id:
        raise PanelViewError("面板查询结果与声明不一致")
    items_key = _text(panel, "items_key")
    raw_items = snapshot.get(items_key)
    if not isinstance(raw_items, list):
        raise PanelViewError(f"面板缺少列表字段：{items_key}")

    fields = _sequence(panel, "fields")
    actions = _sequence(panel, "actions")
    items = tuple(
        _build_item(item, panel, fields, actions, index)
        for index, item in enumerate(raw_items)
    )
    return PanelView(
        title=_text(panel, "title"),
        plugin_id=_text(snapshot, "plugin_id"),
        panel_id=panel_id,
        state_version=_integer(snapshot, "state_version"),
        items=items,
    )


def _build_item(
    item: object,
    panel: Mapping[str, Any],
    fields: list[object],
    actions: list[object],
    index: int,
) -> PanelItem:
    entry = _as_mapping(item, f"人物 {index}")
    item_id = _text(entry, "id")
    values = tuple(_build_value(entry, field, item_id) for field in fields)
    return PanelItem(
        id=item_id,
        primary=_text(entry, _text(panel, "primary_key")),
        secondary=_text(entry, _text(panel, "secondary_key")),
        values=values,
        buttons=_build_buttons(entry, actions, item_id),
    )


def _build_value(item: Mapping[str, Any], field: object, item_id: str) -> PanelValue:
    spec = _as_mapping(field, f"{item_id} 的字段")
    key = _text(spec, "key")
    label = _text(spec, "label")
    kind = _text(spec, "kind")
    raw = item.get(key)
    if kind == "meter":
        if type(raw) is not int:
            raise PanelViewError(f"{item_id} 的 {key} 必须是整数")
        maximum = _integer(spec, "max")
        if maximum <= 0:
            raise PanelViewError(f"{key} 的 max 必须是正整数")
        clipped = max(0, min(raw, maximum))
        return PanelValue(
            key=key,
            label=label,
            kind=kind,
            value=raw,
            maximum=maximum,
            percent=clipped * 100 // maximum,
        )
    if not isinstance(raw, str):
        raise PanelViewError(f"{item_id} 的 {key} 必须是字符串")
    return PanelValue(key=key, label=label, kind=kind, text=raw)


def _build_buttons(
    item: Mapping[str, Any], actions: list[object], item_id: str
) -> tuple[PanelButton, ...]:
    statuses = _mapping(item, "actions")
    buttons: list[PanelButton] = []
    for action in actions:
        spec = _as_mapping(action, f"{item_id} 的行动")
        action_id = _text(spec, "id")
        status = _as_mapping(statuses.get(action_id), f"{item_id} 的 {action_id}")
        enabled = status.get("enabled")
        if type(enabled) is not bool:
            raise PanelViewError(f"{item_id} 的 {action_id} 缺少 enabled")
        reason = status.get("reason")
        if reason is not None and not isinstance(reason, str):
            raise PanelViewError(f"{item_id} 的 {action_id} 原因必须是字符串")
        buttons.append(
            PanelButton(
                id=action_id,
                label=_text(spec, "label"),
                style=_text(spec, "style"),
                enabled=enabled,
                reason=reason or "",
            )
        )
    return tuple(buttons)


def _as_mapping(value: object, where: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise PanelViewError(f"{where} 必须是对象")
    return value


def _mapping(source: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    return _as_mapping(source.get(key), key)


def _sequence(source: Mapping[str, Any], key: str) -> list[object]:
    value = source.get(key)
    if not isinstance(value, (list, tuple)):
        raise PanelViewError(f"{key} 必须是列表")
    return list(value)


def _text(source: Mapping[str, Any], key: str) -> str:
    value = source.get(key)
    if not isinstance(value, str) or not value:
        raise PanelViewError(f"{key} 必须是非空字符串")
    return value


def _integer(source: Mapping[str, Any], key: str) -> int:
    value = source.get(key)
    if type(value) is not int:
        raise PanelViewError(f"{key} 必须是整数")
    return value
