"""按人物私有进度筛选已注册的插件种子。"""

from xianwen.core import GameState, SeedEvent
from xianwen.plugins.models import LoadedSeedPlugin, SeedPluginRegistry
from xianwen.plugins.person_panel import (
    PluginPanelError,
    first_unmet_condition,
    read_person_state,
    stored_person_state,
)


def collect_plugin_seeds(
    registry: SeedPluginRegistry, state: GameState
) -> tuple[SeedEvent, ...]:
    """返回本局已启用插件可供核心使用的种子，不含基础种子。"""
    return tuple(
        seed for plugin in registry.plugins for seed in _available_seeds(plugin, state)
    )


def _available_seeds(
    plugin: LoadedSeedPlugin, state: GameState
) -> tuple[SeedEvent, ...]:
    if plugin.person is None or plugin.person.people is None:
        return plugin.events
    people = plugin.person.people
    if not people.event_gates:
        return plugin.events
    people_by_id = {person.id: person for person in people.characters}
    gates = {gate.event_id: gate for gate in people.event_gates}
    played = {entry.event_id for entry in state.chronicle}
    locked_id = state.pending.seed_id if state.pending is not None else None
    stored = stored_person_state(state, plugin.id)
    available = []
    for seed in plugin.events:
        gate = gates.get(seed.id)
        if gate is None or seed.id == locked_id:
            available.append(seed)
            continue
        if seed.id in played:
            continue
        person = people_by_id[gate.target_id]
        try:
            values = read_person_state(people.state_defaults, person, stored)
        except PluginPanelError:
            continue
        if first_unmet_condition(gate.conditions, person, values, state) is None:
            available.append(seed)
    return tuple(available)
