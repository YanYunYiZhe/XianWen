"""由核心提交插件私有键值，不解释插件的业务字段。"""

import re
from dataclasses import replace

from xianwen.core.state.game_state import GameState
from xianwen.core.state.world_state import (
    PluginStateRecord,
    StateVersionConflictError,
    apply_state_transition,
    build_state_transition,
)
from xianwen.state_fields import is_credential_field

_PLUGIN_ID = re.compile(r"^[a-z][a-z0-9-]*$")
_MAX_UPDATES = 64
_MAX_RECORDS_PER_PLUGIN = 256
_MAX_KEY_LENGTH = 256
_MAX_TEXT_LENGTH = 4096
_MAX_SAFE_INTEGER = 2**53 - 1


class InvalidPluginStateUpdateError(ValueError):
    """整批私有状态变更不合法，原状态保持不变。"""


def commit_plugin_updates(
    state: GameState,
    *,
    plugin_id: str,
    expected_version: int,
    updates: tuple[PluginStateRecord, ...],
) -> GameState:
    """按键覆盖本插件记录，并生成不推进年度的新快照。

    宿主须从已加载插件确定 plugin_id，并在同一局的串行提交边界内调用。
    updates 是插件平台算出的最终值，核心不解释字段含义。
    """
    if state.ended:
        raise InvalidPluginStateUpdateError("ended game cannot update plugin state")
    current_version = state.world.core.state_version
    if type(expected_version) is not int or expected_version != current_version:
        raise StateVersionConflictError(
            f"Expected version {expected_version}, current version is {current_version}"
        )
    if (
        not isinstance(plugin_id, str)
        or plugin_id == "base"
        or is_credential_field(plugin_id, None)
        or not _PLUGIN_ID.fullmatch(plugin_id)
    ):
        raise InvalidPluginStateUpdateError("invalid plugin id")
    if not isinstance(updates, tuple) or not 1 <= len(updates) <= _MAX_UPDATES:
        raise InvalidPluginStateUpdateError("invalid number of plugin updates")
    if state.pending is not None and state.pending.prepared_version != current_version:
        raise InvalidPluginStateUpdateError("pending version does not match game state")

    changes: dict[tuple[str, str], PluginStateRecord] = {}
    for record in updates:
        if not isinstance(record, PluginStateRecord) or record.plugin_id != plugin_id:
            raise InvalidPluginStateUpdateError(
                "plugin update is outside its namespace"
            )
        _validate_record(record)
        identity = (record.plugin_id, record.key)
        if identity in changes:
            raise InvalidPluginStateUpdateError("duplicate plugin update key")
        changes[identity] = record

    merged: dict[tuple[str, str], PluginStateRecord] = {}
    for record in state.world.dynamic.plugin_states:
        identity = (record.plugin_id, record.key)
        if identity in merged:
            raise InvalidPluginStateUpdateError("duplicate stored plugin state key")
        merged[identity] = changes.pop(identity, record)
    merged.update(changes)
    if (
        sum(record.plugin_id == plugin_id for record in merged.values())
        > _MAX_RECORDS_PER_PLUGIN
    ):
        raise InvalidPluginStateUpdateError("too many plugin state records")

    new_dynamic = replace(state.world.dynamic, plugin_states=tuple(merged.values()))
    transition = build_state_transition(
        state.world,
        expected_version=expected_version,
        new_dynamic=new_dynamic,
        source="plugin",
    )
    new_world = apply_state_transition(state.world, transition)
    pending = state.pending
    if pending is not None:
        pending = replace(pending, prepared_version=new_world.core.state_version)
    return replace(state, world=new_world, pending=pending)


def _validate_record(record: PluginStateRecord) -> None:
    key = record.key
    if (
        not isinstance(key, str)
        or not key
        or key != key.strip()
        or len(key) > _MAX_KEY_LENGTH
        or any(ord(character) < 32 for character in key)
    ):
        raise InvalidPluginStateUpdateError("invalid plugin state key")
    value = record.value
    if is_credential_field(key, value):
        raise InvalidPluginStateUpdateError("plugin state cannot contain credentials")
    if isinstance(value, str):
        if len(value) > _MAX_TEXT_LENGTH:
            raise InvalidPluginStateUpdateError("plugin state text is too long")
    elif type(value) is int:
        if not -_MAX_SAFE_INTEGER <= value <= _MAX_SAFE_INTEGER:
            raise InvalidPluginStateUpdateError("plugin state integer is out of range")
    elif value is not None and type(value) is not bool:
        raise InvalidPluginStateUpdateError("plugin state value must be a JSON scalar")
