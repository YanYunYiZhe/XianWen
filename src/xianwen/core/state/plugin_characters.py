"""由宿主提交已校验的插件公开人物，不读取插件加载器或私有状态。"""

from dataclasses import replace

from xianwen.core.state.game_state import GameState
from xianwen.core.state.world_state import (
    CharacterRecord,
    apply_state_transition,
    build_state_transition,
)


def merge_plugin_characters(
    existing: tuple[CharacterRecord, ...],
    plugin_id: str,
    characters: tuple[CharacterRecord, ...],
) -> tuple[CharacterRecord, ...]:
    """只补缺失 ID；已有快照不被安装文件覆盖，跨命名空间引用拒绝。"""
    result = {item.id: item for item in existing}
    for item in characters:
        if not item.id.startswith(plugin_id + ".") or plugin_id == "base":
            raise ValueError("character outside plugin namespace")
        result.setdefault(item.id, item)
    return tuple(result.values())


def register_plugin_characters(
    state: GameState, plugin_id: str, characters: tuple[CharacterRecord, ...]
) -> GameState:
    """幂等补登记；只在有新增人物时提交版本，不推进年份。"""
    merged = merge_plugin_characters(
        state.world.dynamic.characters, plugin_id, characters
    )
    if merged == state.world.dynamic.characters or state.ended:
        return state
    world = apply_state_transition(
        state.world,
        build_state_transition(
            state.world,
            new_dynamic=replace(state.world.dynamic, characters=merged),
            source="plugin",
        ),
    )
    pending = state.pending
    if pending is not None:
        pending = replace(pending, prepared_version=world.core.state_version)
    return replace(state, world=world, pending=pending)
