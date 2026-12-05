"""插件界面声明：导航入口、人物列表面板与地图面板。

界面声明只描述“怎么展示、数据来自哪里”，不携带数据本身：

- ``list_detail`` 面板的数据来自插件自己的 people.json；
- ``map_view`` 面板的数据来自核心已登记地点和玩家当前位置，插件只声明
  标题、地点列表字段名和“前往”按钮，不得自带地点表或直接改 GameState。

地图面板因此可以单独成立：只要 ui.json 声明了 ``kind = "map_view"``，
插件就不需要 events.toml 和 people.json。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from string import Formatter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from xianwen.plugins.errors import PluginLoadError

Key = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Positive = Annotated[int, Field(gt=0)]
NonNegative = Annotated[int, Field(ge=0)]

# 面板结果里由宿主填写的保留键，插件不得占用。
RESERVED_PANEL_KEYS = frozenset(
    {"plugin_id", "panel_id", "state_version", "data_source", "title", "move"}
)

# 地图行动结果文案允许使用的占位符。
MAP_RESULT_FIELDS = frozenset({"from_name", "to_name"})


class Declaration(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class Entry(Declaration):
    """顶栏导航入口，人物面板与地图面板共用同一命名空间语义。"""

    id: Key
    label: Text
    slot: Literal["game.navigation"]
    order: NonNegative = 100


class TextField(Declaration):
    key: Key
    label: Text
    kind: Literal["text"]


class MeterField(Declaration):
    key: Key
    label: Text
    kind: Literal["meter"]
    max: Positive


PanelField = Annotated[TextField | MeterField, Field(discriminator="kind")]


class Button(Declaration):
    id: Key
    label: Text
    style: Literal["primary", "secondary"]


class ListDetailPanel(Declaration):
    """人物列表-详述面板，字段取自 people.json 的公开字段。"""

    id: Key
    title: Text
    kind: Literal["list_detail"]
    items_key: Key
    primary_key: Key
    secondary_key: Key
    fields: tuple[PanelField, ...] = Field(max_length=8)
    actions: tuple[Button, ...] = Field(max_length=6)


class MapMove(Declaration):
    """地图面板唯一的地图行动：前往某个已登记地点。"""

    id: Key
    label: Text
    result_text: Text = "你从{from_name}动身，前往{to_name}。"


class MapPanel(Declaration):
    """地图面板：地点列表、当前位置和不可移动原因都由宿主从核心读取。

    ``data_source`` 必须显式写成 ``"map"``，让界面、存档与后端都能判定
    这块面板的数据不是插件私有状态。
    """

    id: Key
    title: Text
    kind: Literal["map_view"]
    data_source: Literal["map"]
    locations_key: Key = "locations"
    current_key: Key = "current_location_id"
    blocked_key: Key = "blocked_reason"
    move: MapMove


Panel = Annotated[ListDetailPanel | MapPanel, Field(discriminator="kind")]


class PluginUI(Declaration):
    plugin_id: Text
    plugin_version: Text
    api_version: Literal["2"]
    entry: Entry
    panel: Panel


@dataclass(frozen=True, slots=True)
class MapPlugin:
    """一份已通过校验的地图界面声明。没有人物内容，也没有私有状态。"""

    ui: PluginUI

    @property
    def panel(self) -> MapPanel:
        panel = self.ui.panel
        if not isinstance(panel, MapPanel):
            raise TypeError("map plugin must declare a map_view panel")
        return panel


def load_plugin_ui(directory: Path, *, plugin_id: str, version: str) -> PluginUI | None:
    """读取并校验 ui.json；没有 ui.json 时返回 None。"""
    ui_file = directory / "ui.json"
    if not ui_file.exists():
        return None
    try:
        ui = PluginUI.model_validate_json(ui_file.read_bytes())
    except OSError as exc:
        raise PluginLoadError(plugin_id, "cannot read ui.json") from exc
    except ValidationError as exc:
        first = exc.errors(include_input=False)[0]
        field = ".".join(map(str, first["loc"]))
        raise PluginLoadError(
            plugin_id, f"invalid ui declaration: {field}: {first['msg']}"
        ) from exc

    if ui.plugin_id != plugin_id or ui.plugin_version != version:
        raise PluginLoadError(plugin_id, "ui metadata does not match plugin.toml")
    if ui.panel.id != ui.entry.id:
        raise PluginLoadError(plugin_id, "invalid panel id or items_key")
    if isinstance(ui.panel, MapPanel):
        validate_map_panel(ui.panel, plugin_id)
    return ui


def validate_map_panel(panel: MapPanel, plugin_id: str) -> None:
    """地图面板不得占用保留键，也不得使用未知的结果占位符。"""
    keys = (panel.locations_key, panel.current_key, panel.blocked_key)
    if len(set(keys)) != len(keys) or set(keys) & RESERVED_PANEL_KEYS:
        raise PluginLoadError(plugin_id, "invalid map panel field key")
    try:
        parts = tuple(Formatter().parse(panel.move.result_text))
    except ValueError as exc:
        raise PluginLoadError(plugin_id, "invalid map result template") from exc
    if any(
        field is not None and (field not in MAP_RESULT_FIELDS or spec or conversion)
        for _, field, spec, conversion in parts
    ):
        raise PluginLoadError(plugin_id, "invalid map result placeholder")


def is_map_ui(ui: PluginUI | None) -> bool:
    """插件是否声明了地图面板。"""
    return ui is not None and isinstance(ui.panel, MapPanel)
