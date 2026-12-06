"""由核心原子提交插件私有键值与可选任务奖励。"""

import re
from dataclasses import replace

from xianwen.core.state.chronicle import ChronicleEntry
from xianwen.core.state.game_state import GameState
from xianwen.core.state.plugin_characters import merge_plugin_characters
from xianwen.core.state.world_state import (
    CharacterRecord,
    PluginStateRecord,
    StandardEffect,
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
    reward: StandardEffect | None = None,
    character: CharacterRecord | None = None,
    action_id: str | None = None,
    action_label: str = "互动",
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
    reward_amount = _reward_amount(reward) if reward is not None else 0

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

    characters = state.world.dynamic.characters
    if character is not None:
        if (
            not action_id
            or not action_id.isidentifier()
            or not action_id.isascii()
            or not action_label.strip()
            or len(action_label) > 80
        ):
            raise InvalidPluginStateUpdateError("invalid action id")
        try:
            characters = merge_plugin_characters(characters, plugin_id, (character,))
        except ValueError as exc:
            raise InvalidPluginStateUpdateError("invalid action character") from exc
    elif action_id is not None:
        raise InvalidPluginStateUpdateError("action requires a character")
    new_dynamic = replace(
        state.world.dynamic, plugin_states=tuple(merged.values()), characters=characters
    )
    player = state.player
    chronicle = state.chronicle
    effects: tuple[StandardEffect, ...] = ()
    if reward is not None:
        player = replace(player, cultivation=player.cultivation + reward_amount)
        effects = (reward,)
    if reward is not None or character is not None:
        event_id = f"plugin-action.{plugin_id}"
        chronicle = (
            *chronicle,
            ChronicleEntry(
                id=f"{event_id}.{current_version + 1}",
                turn=state.world.core.turn,
                year=state.world.core.year,
                event_id=event_id,
                choice_id=action_id or "reward",
                location_id=player.location_id,
                involved_character_ids=(character.id,) if character is not None else (),
                summary=(
                    f"与{character.name}完成{action_label}。"
                    if character is not None
                    else ""
                )
                + (f"获得修为 +{reward_amount}。" if reward is not None else ""),
                applied_effects=effects,
                summary_source="fallback",
            ),
        )
    transition = build_state_transition(
        state.world,
        expected_version=expected_version,
        new_dynamic=new_dynamic,
        applied_effects=effects,
        source="plugin",
    )
    new_world = apply_state_transition(state.world, transition)
    pending = state.pending
    if pending is not None:
        pending = replace(pending, prepared_version=new_world.core.state_version)
    return replace(
        state, player=player, world=new_world, pending=pending, chronicle=chronicle
    )


def _reward_amount(reward: StandardEffect) -> int:
    if (
        not isinstance(reward, StandardEffect)
        or reward.effect_type != "cultivation_delta"
        or reward.target_id not in (None, "player")
        or reward.value is not None
        or type(reward.amount) is not int
        or not 1 <= reward.amount <= 2
    ):
        raise InvalidPluginStateUpdateError("invalid plugin cultivation reward")
    return reward.amount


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
