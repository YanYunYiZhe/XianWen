"""新版存档：完整 GameState 的 JSON 信封。

存档只保存可序列化为 JSON 的数据；API Key 等秘密字段禁止进入存档。
反序列化只允许白名单中的核心数据结构，未知类型和未知字段一律拒绝。
"""

import dataclasses
import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from dataclasses import field as dataclass_field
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
from xianwen.state_fields import is_credential_field

SAVE_SCHEMA_VERSION = 3
MAX_SAVE_DEPTH = 64
PLUGIN_STATE_SCHEMA = 1

_PLUGIN_ENTRY_KEYS = {"version", "api_version", "state_schema", "character_state"}


@dataclass(frozen=True, slots=True)
class PluginMeta:
    """本局锁定名单中的插件安装信息。"""

    version: str
    api_version: str
    state_schema: int = PLUGIN_STATE_SCHEMA


@dataclass(frozen=True, slots=True)
class LoadedSave:
    """读档结果：完整状态、存档声明的本局插件名单与模型用量。"""

    state: GameState
    plugins: dict[str, PluginMeta]
    usage: dict[str, int] = dataclass_field(default_factory=dict)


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
        if cls is PendingTurn:
            fields = dict(fields)
            fields.setdefault("source_plugin_id", None)
            fields.setdefault("seed_fingerprint", None)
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
            if is_credential_field(key, item):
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
    if pending.source_plugin_id is not None and not isinstance(
        pending.source_plugin_id, str
    ):
        raise SaveFormatError("pending.source_plugin_id 必须是字符串或空值")
    if pending.seed_fingerprint is not None and (
        not isinstance(pending.seed_fingerprint, str)
        or len(pending.seed_fingerprint) != 64
        or any(c not in "0123456789abcdef" for c in pending.seed_fingerprint)
    ):
        raise SaveFormatError("pending.seed_fingerprint 格式无效")
    if not isinstance(pending.scene_text, str):
        raise SaveFormatError("pending.scene_text 必须是字符串")
    if not isinstance(pending.prepared_version, int):
        raise SaveFormatError("pending.prepared_version 必须是整数")
    if not isinstance(pending.choices, tuple) or not pending.choices:
        raise SaveFormatError("pending.choices 必须是非空序列")
    if not all(isinstance(choice, PendingChoice) for choice in pending.choices):
        raise SaveFormatError("pending 含非法选项")


def _character_state(state: GameState, plugin_id: str) -> dict[str, dict[str, Any]]:
    """把插件的扁平记录按人物 ID 分组，得到存档使用的嵌套结构。"""
    grouped: dict[str, dict[str, Any]] = {}
    for record in state.world.dynamic.plugin_states:
        if record.plugin_id != plugin_id:
            continue
        person_id, separator, field = record.key.rpartition(".")
        if not separator or not person_id or not field:
            raise SaveFormatError(f"插件记录键不合法：{record.key}")
        grouped.setdefault(person_id, {})[field] = record.value
    return grouped


def _parse_plugin_state(
    plugin_state: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[str, PluginMeta], tuple[PluginStateRecord, ...]]:
    """校验嵌套插件状态，同时得到锁定名单与核心使用的扁平记录。"""
    plugins: dict[str, PluginMeta] = {}
    records: list[PluginStateRecord] = []
    for plugin_id, entry in plugin_state.items():
        if not isinstance(plugin_id, str) or not plugin_id:
            raise SaveFormatError("插件 ID 必须是非空字符串")
        if not isinstance(entry, dict) or set(entry) != _PLUGIN_ENTRY_KEYS:
            raise SaveFormatError(f"插件 {plugin_id} 的存档节点字段不匹配")
        for key in ("version", "api_version"):
            value = entry[key]
            if not isinstance(value, str) or not value:
                raise SaveFormatError(f"插件 {plugin_id} 的 {key} 必须是非空字符串")
        schema = entry["state_schema"]
        if not isinstance(schema, int) or isinstance(schema, bool) or schema < 1:
            raise SaveFormatError(f"插件 {plugin_id} 的 state_schema 必须是正整数")
        plugins[plugin_id] = PluginMeta(entry["version"], entry["api_version"], schema)
        character_state = entry["character_state"]
        if not isinstance(character_state, dict):
            raise SaveFormatError(f"插件 {plugin_id} 的 character_state 必须是对象")
        for person_id, fields in character_state.items():
            if not isinstance(person_id, str) or not person_id:
                raise SaveFormatError("人物 ID 必须是非空字符串")
            if not isinstance(fields, dict):
                raise SaveFormatError(f"人物 {person_id} 的进度必须是对象")
            for field, value in fields.items():
                if not isinstance(field, str) or not field:
                    raise SaveFormatError("人物字段名必须是非空字符串")
                if value is not None and not isinstance(value, (str, int, bool)):
                    raise SaveFormatError(f"人物 {person_id} 的字段值不合法")
                records.append(
                    PluginStateRecord(plugin_id, f"{person_id}.{field}", value)
                )
    return plugins, tuple(records)


def _without_plugin_states(state: GameState) -> GameState:
    """插件进度只写进嵌套 plugin_state，避免在 game 里重复保存一份。"""
    dynamic = replace(state.world.dynamic, plugin_states=())
    world = replace(state.world, dynamic=dynamic)
    return replace(state, world=world)


def build_save(
    state: GameState,
    plugins: Mapping[str, PluginMeta] | None = None,
    *,
    usage: Mapping[str, int] | None = None,
) -> SaveDocument:
    """把完整核心状态包装成可保存的存档信封。

    plugin_state 的键就是本局锁定名单：传入的插件即使尚无进度也会写入条目。
    usage 缺失时保持空字典，现有调用无需改动。
    """
    plugin_state: dict[str, dict[str, Any]] = {}
    plugin_versions: dict[str, str] = {}
    for plugin_id, meta in (plugins or {}).items():
        plugin_state[plugin_id] = {
            "version": meta.version,
            "api_version": meta.api_version,
            "state_schema": meta.state_schema,
            "character_state": _character_state(state, plugin_id),
        }
        plugin_versions[plugin_id] = meta.version
    if not plugin_state and state.world.dynamic.plugin_states:
        raise SaveFormatError("缺少插件安装信息，无法写入插件进度")

    encoded = _encode(_without_plugin_states(state))
    if not isinstance(encoded, dict):
        raise SaveFormatError("根状态必须是对象")
    document = SaveDocument(
        schema_version=SAVE_SCHEMA_VERSION,
        game=encoded,
        plugin_state=plugin_state,
        plugin_versions=plugin_versions,
        usage=dict(usage or {}),
    )
    _reject_credentials(document.model_dump())
    return document


def _restore_document(save: SaveDocument) -> LoadedSave:
    """把存档信封还原为完整状态，并取出本局锁定的插件名单。"""
    try:
        state = _decode(save.game)
    except (TypeError, ValueError) as exc:
        if isinstance(exc, SaveFormatError):
            raise
        raise SaveFormatError("存档字段不合法") from exc
    if not isinstance(state, GameState):
        raise SaveFormatError("存档根节点必须是 GameState")
    plugins, records = _parse_plugin_state(save.plugin_state)
    dynamic = replace(state.world.dynamic, plugin_states=records)
    world = replace(state.world, dynamic=dynamic)
    return LoadedSave(
        state=replace(state, world=world),
        plugins=plugins,
        usage=dict(save.usage),
    )


def restore_state(save: SaveDocument) -> GameState:
    """把存档信封还原为完整核心状态。"""
    return _restore_document(save).state


def dump_save(
    state: GameState,
    plugins: Mapping[str, PluginMeta] | None = None,
    *,
    usage: Mapping[str, int] | None = None,
) -> str:
    """序列化为 JSON 字符串，供页面隐藏字段或浏览器本地存储使用。"""
    return build_save(state, plugins, usage=usage).model_dump_json()


def load_save_document(text: str) -> LoadedSave:
    """恢复状态与锁定名单；任何非法存档都抛出 SaveFormatError。"""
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
        raise SaveFormatError(
            f"不支持的存档版本：{save.schema_version}（当前为 {SAVE_SCHEMA_VERSION}）"
        )

    try:
        loaded = _restore_document(save)
        _validate_structure(loaded.state)
    except SaveFormatError:
        raise
    except (TypeError, ValueError, KeyError, RecursionError) as exc:
        raise SaveFormatError("存档节点结构不合法") from exc
    return loaded


def load_save(text: str) -> GameState:
    """只取完整状态的便捷入口；需要锁定名单时用 load_save_document。"""
    return load_save_document(text).state
