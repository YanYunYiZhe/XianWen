"""校验人物行动请求，计算交给核心一次提交的私有状态变更。"""

from dataclasses import dataclass
from typing import Literal

from xianwen.core.state.game_state import GameState
from xianwen.core.state.world_state import PluginStateRecord
from xianwen.plugins.models import SeedPluginRegistry
from xianwen.plugins.people import (
    Declaration,
    Increment,
    Key,
    MeterField,
    Positive,
    Text,
)
from xianwen.plugins.person_panel import (
    action_unavailable_reason,
    read_person_state,
    require_person_panel,
    stored_person_state,
)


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


def prepare_person_action(
    registry: SeedPluginRegistry, state: GameState, request: PersonActionRequest
) -> PersonActionPlan:
    """复核当前快照并生成提交计划，不改变版本、回合或私有状态。"""
    character_plugin = require_person_panel(
        registry, request.plugin_id, request.panel_id
    )
    version = state.world.core.state_version
    if request.expected_version != version:
        raise PluginActionError("stale_version", "游戏状态已更新，请重新打开人物面板。")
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

    changes: dict[str, int] = {}
    for update in action.updates:
        if isinstance(update, Increment):
            value = changes.get(update.key, values[update.key]) + update.amount
        else:
            value = state.world.core.year
        changes[update.key] = value

    for field in panel.fields:
        if isinstance(field, MeterField) and field.key in changes:
            if not 0 <= changes[field.key] <= field.max:
                raise PluginActionError(
                    "action_failed", "行动计算的数值超出人物字段范围。"
                )

    updates = tuple(
        PluginStateRecord(request.plugin_id, f"{person.id}.{key}", value)
        for key, value in changes.items()
    )
    return PersonActionPlan(request.plugin_id, version, updates, action.result_text)
