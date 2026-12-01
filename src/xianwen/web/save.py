"""新版存档：完整 GameState 的 JSON 信封。

存档只保存可序列化为 JSON 的数据；API Key 等秘密字段禁止进入存档。
反序列化只允许白名单中的核心数据结构，未知类型和未知字段一律拒绝。
"""

import dataclasses
import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from xianwen.core.state.chronicle import ChronicleEntry
from xianwen.core.state.foreshadow import (
    ForeshadowAssessment,
    ForeshadowBook,
    ForeshadowRecord,
)
from xianwen.core.state.game_state import GameState
from xianwen.core.state.pending import PendingChoice, PendingTurn
from xianwen.core.state.player_state import (
    PlayerFlag,
    PlayerState,
    RelationshipValue,
    ReputationValue,
)
from xianwen.core.state.world_state import (
    CharacterRecord,
    CoreWorldState,
    DynamicWorldState,
    FactionRecord,
    GeneratedContentRecord,
    GeneratedContentStore,
    ItemRecord,
    LocationRecord,
    PluginStateRecord,
    RelationshipRecord,
    StandardEffect,
    WorldFlag,
    WorldSnapshot,
)

SAVE_SCHEMA_VERSION = 2

# 只允许还原这些不可变数据结构，防止存档构造任意对象。
_ALLOWED_TYPES: tuple[type, ...] = (
    GameState,
    PlayerState,
    ReputationValue,
    RelationshipValue,
    PlayerFlag,
    ItemRecord,
    WorldSnapshot,
    CoreWorldState,
    DynamicWorldState,
    LocationRecord,
    CharacterRecord,
    RelationshipRecord,
    FactionRecord,
    WorldFlag,
    PluginStateRecord,
    GeneratedContentStore,
    GeneratedContentRecord,
    ChronicleEntry,
    ForeshadowBook,
    ForeshadowRecord,
    ForeshadowAssessment,
    PendingTurn,
    PendingChoice,
    StandardEffect,
)

_ALLOWED_BY_NAME: dict[str, type] = {cls.__name__: cls for cls in _ALLOWED_TYPES}


class SaveFormatError(ValueError):
    """当存档无法解析或字段不合法时抛出。"""


class SaveDocument(BaseModel):
    """存档信封：完整游戏状态、插件状态与用量。"""

    model_config = ConfigDict(extra="forbid")

    schema_version: int
    game: dict[str, Any]
    plugin_state: dict[str, dict[str, Any]] = Field(default_factory=dict)
    plugin_versions: dict[str, str] = Field(default_factory=dict)
    usage: dict[str, int] = Field(default_factory=dict)


def _encode(value: object) -> object:
    """把不可变核心状态编码为只含 JSON 标量的结构。"""
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            "type": type(value).__name__,
            "fields": {
                field.name: _encode(getattr(value, field.name))
                for field in dataclasses.fields(value)
            },
        }
    if isinstance(value, tuple):
        return {"tuple": [_encode(item) for item in value]}
    raise SaveFormatError(f"不可序列化的存档值：{type(value).__name__}")


def _decode(value: object) -> object:
    """从 JSON 结构还原白名单内的不可变核心对象。"""
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, dict):
        if "tuple" in value:
            items = value["tuple"]
            if not isinstance(items, list):
                raise SaveFormatError("元组字段必须是数组")
            return tuple(_decode(item) for item in items)
        type_name = value.get("type")
        fields = value.get("fields")
        if not isinstance(type_name, str) or not isinstance(fields, dict):
            raise SaveFormatError("存档节点缺少类型或字段")
        cls = _ALLOWED_BY_NAME.get(type_name)
        if cls is None:
            raise SaveFormatError(f"不允许的存档类型：{type_name}")
        expected = {field.name for field in dataclasses.fields(cls)}
        if set(fields) != expected:
            raise SaveFormatError(f"{type_name} 的字段不匹配")
        return cls(**{name: _decode(fields[name]) for name in expected})
    raise SaveFormatError(f"无法解析的存档值：{type(value).__name__}")


def _plugin_state_projection(state: GameState) -> dict[str, dict[str, Any]]:
    """把插件私有状态投影成按插件 ID 分组的只读视图。"""
    projection: dict[str, dict[str, Any]] = {}
    for record in state.world.dynamic.plugin_states:
        projection.setdefault(record.plugin_id, {})[record.key] = record.value
    return projection


def build_save(state: GameState) -> SaveDocument:
    """把完整核心状态包装成可保存的存档信封。"""
    encoded = _encode(state)
    if not isinstance(encoded, dict):
        raise SaveFormatError("根状态必须是对象")
    return SaveDocument(
        schema_version=SAVE_SCHEMA_VERSION,
        game=encoded,
        plugin_state=_plugin_state_projection(state),
    )


def restore_state(save: SaveDocument) -> GameState:
    """把存档信封还原为完整核心状态。"""
    try:
        state = _decode(save.game)
    except (TypeError, ValueError) as exc:
        if isinstance(exc, SaveFormatError):
            raise
        raise SaveFormatError("存档字段不合法") from exc
    if not isinstance(state, GameState):
        raise SaveFormatError("存档根节点必须是 GameState")
    return state


def dump_save(state: GameState) -> str:
    """序列化为 JSON 字符串，供页面隐藏字段或浏览器本地存储使用。"""
    return build_save(state).model_dump_json()


def load_save(text: str) -> GameState:
    """从 JSON 字符串恢复状态；非法存档抛出 SaveFormatError。"""
    try:
        payload: object = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SaveFormatError("存档不是合法 JSON") from exc
    if not isinstance(payload, dict):
        raise SaveFormatError("存档必须是 JSON 对象")
    try:
        save = SaveDocument.model_validate(payload)
    except ValidationError as exc:
        raise SaveFormatError("存档字段不合法") from exc
    if save.schema_version != SAVE_SCHEMA_VERSION:
        raise SaveFormatError(f"不支持的存档版本：{save.schema_version}")
    return restore_state(save)
