"""校验、提交人物行动并投影提交后的面板。"""

from dataclasses import dataclass
from typing import Literal

from xianwen.core import (
    GameState,
    InvalidPluginStateUpdateError,
    PluginStateRecord,
    StandardEffect,
    StateVersionConflictError,
    commit_plugin_updates,
)
from xianwen.core.state.world_state import CharacterRecord
from xianwen.plugins.models import SeedPluginRegistry
from xianwen.plugins.people import (
    Declaration,
    Increment,
    Key,
    MeterField,
    Positive,
    SetYear,
    StateValue,
    Text,
)
from xianwen.plugins.person_panel import (
    action_unavailable_reason,
    read_person_panel,
    read_person_state,
    require_person_panel,
    stored_person_state,
)

_STALE_VERSION_MESSAGE = "游戏状态已更新，请重新打开人物面板。"


class PersonActionRequest(Declaration):
    """正式人物行动的 JSON 请求，所有字段均为必填。"""

    plugin_id: Text
    panel_id: Key
    action_id: Key
    target_id: Text
    expected_version: Positive


class PluginActionError(ValueError):
    """稳定的行动错误码及可展示的失败原因。"""

    def __init__(
        self,
        code: Literal[
            "stale_version",
            "invalid_action",
            "invalid_target",
            "condition_not_met",
            "game_ended",
            "action_failed",
        ],
        message: str,
    ) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class PersonActionPlan:
    """只有核心成功提交后，宿主才能展示结果并生成新存档。"""

    plugin_id: str
    expected_version: int
    updates: tuple[PluginStateRecord, ...]
    result_text: str
    reward: StandardEffect | None = None


@dataclass(frozen=True, slots=True)
class PersonActionResult:
    """同一份核心提交快照及其公开面板。"""

    state: GameState
    view: dict[str, object]
    result_text: str


def prepare_person_action(
    registry: SeedPluginRegistry, state: GameState, request: PersonActionRequest
) -> PersonActionPlan:
    """复核当前快照并生成提交计划，不改变版本、回合或私有状态。"""
    character_plugin = require_person_panel(
        registry, request.plugin_id, request.panel_id
    )
    version = state.world.core.state_version
    if request.expected_version != version:
        raise PluginActionError("stale_version", _STALE_VERSION_MESSAGE)
    if state.ended:
        raise PluginActionError("game_ended", "本局已结束。")

    panel = character_plugin.ui.panel
    if not any(button.id == request.action_id for button in panel.actions):
        raise PluginActionError("invalid_action", "此面板没有该行动。")
    people = character_plugin.people
    action = next(action for action in people.actions if action.id == request.action_id)
    person = next(
        (person for person in people.characters if person.id == request.target_id), None
    )
    if person is None or person.id not in action.target_ids:
        raise PluginActionError("invalid_target", "该人物不支持此行动。")

    stored = stored_person_state(state, request.plugin_id)
    values = read_person_state(people.state_defaults, person, stored)
    reason = action_unavailable_reason(action, person, values, state)
    if reason is not None:
        raise PluginActionError("condition_not_met", reason)

    changes: dict[str, StateValue] = {}
    for update in action.updates:
        if isinstance(update, Increment):
            current = changes.get(update.key, values[update.key])
            if type(current) is not int:
                raise PluginActionError("action_failed", "人物字段必须是整数。")
            value: StateValue = current + update.amount
        elif isinstance(update, SetYear):
            value = state.world.core.year
        else:
            value = update.value
        changes[update.key] = value

    for field in panel.fields:
        if isinstance(field, MeterField) and field.key in changes:
            changed = changes[field.key]
            if type(changed) is not int or not 0 <= changed <= field.max:
                raise PluginActionError(
                    "action_failed", "行动计算的数值超出人物字段范围。"
                )

    updates = tuple(
        PluginStateRecord(request.plugin_id, f"{person.id}.{key}", value)
        for key, value in changes.items()
    )
    reward = None
    if action.standard_effects:
        effect = action.standard_effects[0]
        reward = StandardEffect(effect_type=effect.effect_type, amount=effect.amount)
    return PersonActionPlan(
        request.plugin_id, version, updates, action.result_text, reward
    )


def execute_person_action(
    registry: SeedPluginRegistry, state: GameState, request: PersonActionRequest
) -> PersonActionResult:
    """执行行动并返回候选新状态；宿主成功保存后才可接纳该状态。"""
    plan = prepare_person_action(registry, state, request)
    people = require_person_panel(registry, request.plugin_id, request.panel_id).people
    person = next(
        person for person in people.characters if person.id == request.target_id
    )
    try:
        updated = commit_plugin_updates(
            state,
            plugin_id=plan.plugin_id,
            expected_version=plan.expected_version,
            updates=plan.updates,
            reward=plan.reward,
            character=CharacterRecord(person.id, person.name, person.subtitle),
            action_id=request.action_id,
            action_label=next(
                button.label[:80]
                for button in require_person_panel(
                    registry, request.plugin_id, request.panel_id
                ).ui.panel.actions
                if button.id == request.action_id
            ),
        )
    except StateVersionConflictError as exc:
        raise PluginActionError("stale_version", _STALE_VERSION_MESSAGE) from exc
    except InvalidPluginStateUpdateError as exc:
        raise PluginActionError("action_failed", "无法提交人物行动。") from exc

    view = read_person_panel(registry, updated, request.plugin_id, request.panel_id)
    return PersonActionResult(state=updated, view=view, result_text=plan.result_text)
