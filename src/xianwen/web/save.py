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
MAX_SAVE_DEPTH = 64

# 任意层级出现这些片段都视为凭据，禁止进入存档。
_CREDENTIAL_FRAGMENTS = (
    "api_key",
    "apikey",
    "api-key",
    "token",
    "secret",
    "password",
    "passwd",
    "authorization",
    "credential",
)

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

    model_config = ConfigDict(extra="forbid", strict=True)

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


def _reject_credentials(value: object, depth: int = 0) -> None:
    """递归拒绝任意层级的凭据字段，并限制嵌套深度。"""
    if depth > MAX_SAVE_DEPTH:
        raise SaveFormatError("存档嵌套层级过深")
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise SaveFormatError("存档的键必须是字符串")
            normalized = key.lower().replace("-", "_")
            if any(fragment in normalized for fragment in _CREDENTIAL_FRAGMENTS):
                raise SaveFormatError(f"存档不得包含凭据字段：{key}")
            _reject_credentials(item, depth + 1)
        return
    if isinstance(value, list):
        for item in value:
            _reject_credentials(item, depth + 1)


def _validate_structure(state: GameState) -> None:
    """校验还原后的节点结构与关键字段类型。"""
    if not isinstance(state.player, PlayerState):
        raise SaveFormatError("player 节点缺失或类型错误")
    if not isinstance(state.world, WorldSnapshot):
        raise SaveFormatError("world 节点缺失或类型错误")
    core = state.world.core
    if not isinstance(core, CoreWorldState):
        raise SaveFormatError("world.core 节点缺失或类型错误")
    if not isinstance(core.state_version, int) or core.state_version < 0:
        raise SaveFormatError("world.core.state_version 必须是非负整数")
    if not isinstance(core.year, int) or core.year < 1:
        raise SaveFormatError("world.core.year 必须是正整数")
    if not isinstance(state.world.dynamic, DynamicWorldState):
        raise SaveFormatError("world.dynamic 节点缺失或类型错误")
    if not isinstance(state.chronicle, tuple):
        raise SaveFormatError("chronicle 必须是事件序列")
    if not all(isinstance(entry, ChronicleEntry) for entry in state.chronicle):
        raise SaveFormatError("chronicle 含非法事件条目")
    if not isinstance(state.foreshadows, ForeshadowBook):
        raise SaveFormatError("foreshadows 节点缺失或类型错误")
    if not isinstance(state.ended, bool):
        raise SaveFormatError("ended 必须是布尔值")
    if state.ending_id is not None and not isinstance(state.ending_id, str):
        raise SaveFormatError("ending_id 必须是字符串或空值")

    pending = state.pending
    if pending is None:
        return
    if not isinstance(pending, PendingTurn):
        raise SaveFormatError("pending 节点类型错误")
    if not isinstance(pending.seed_id, str) or not pending.seed_id:
        raise SaveFormatError("pending.seed_id 必须是非空字符串")
    if not isinstance(pending.scene_text, str):
        raise SaveFormatError("pending.scene_text 必须是字符串")
    if not isinstance(pending.prepared_version, int):
        raise SaveFormatError("pending.prepared_version 必须是整数")
    if not isinstance(pending.choices, tuple) or not pending.choices:
        raise SaveFormatError("pending.choices 必须是非空序列")
    if not all(isinstance(choice, PendingChoice) for choice in pending.choices):
        raise SaveFormatError("pending 含非法选项")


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
    document = SaveDocument(
        schema_version=SAVE_SCHEMA_VERSION,
        game=encoded,
        plugin_state=_plugin_state_projection(state),
    )
    _reject_credentials(document.model_dump())
    return document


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
    """从 JSON 字符串恢复状态；任何非法存档都抛出 SaveFormatError。"""
    try:
        payload: object = json.loads(text)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise SaveFormatError("存档不是合法 JSON") from exc
    if not isinstance(payload, dict):
        raise SaveFormatError("存档必须是 JSON 对象")

    _reject_credentials(payload)

    try:
        save = SaveDocument.model_validate(payload)
    except (ValidationError, TypeError, ValueError) as exc:
        raise SaveFormatError("存档字段类型不合法") from exc
    if save.schema_version != SAVE_SCHEMA_VERSION:
        raise SaveFormatError(f"不支持的存档版本：{save.schema_version}")

    try:
        state = restore_state(save)
        _validate_structure(state)
    except SaveFormatError:
        raise
    except (TypeError, ValueError, KeyError, RecursionError) as exc:
        raise SaveFormatError("存档节点结构不合法") from exc
    return state
