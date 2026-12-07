"""供叙事层读取的有界世界事实投影，不暴露完整状态或隐藏信息。"""

from collections.abc import Sequence
from dataclasses import dataclass

from xianwen.core.events.seed import SeedEvent
from xianwen.core.state.game_state import GameState


@dataclass(frozen=True, slots=True)
class ContextLocation:
    id: str
    name: str
    description: str
    visited: bool


@dataclass(frozen=True, slots=True)
class ContextCharacter:
    id: str
    name: str
    role: str
    description: str
    encountered: bool


@dataclass(frozen=True, slots=True)
class ContextEffect:
    effect_type: str
    target_id: str | None
    amount: int | None


@dataclass(frozen=True, slots=True)
class ContextExperience:
    year: int
    event_id: str
    choice_id: str
    location_id: str | None
    character_ids: tuple[str, ...]
    summary: str
    applied_effects: tuple[ContextEffect, ...]


@dataclass(frozen=True, slots=True)
class WorldNarrativeContext:
    year: int
    turn: int
    cultivation: int
    current_location_id: str | None
    worldline_id: str
    stage: str
    locations: tuple[ContextLocation, ...]
    characters: tuple[ContextCharacter, ...]
    recent_experiences: tuple[ContextExperience, ...]


def build_world_context(
    state: GameState, candidates: Sequence[SeedEvent]
) -> WorldNarrativeContext:
    """最多 5 地点、5 人物、3 条历史；当前地点和本回合候选优先。"""
    recent = state.chronicle[-3:]
    visited = {entry.location_id for entry in state.chronicle}
    visited.add(state.player.location_id)
    encountered = {
        character_id
        for entry in state.chronicle
        for character_id in entry.involved_character_ids
    }
    location_ids = dict.fromkeys(
        (
            state.player.location_id,
            *(location for seed in candidates for location in seed.location_ids),
            *(entry.location_id for entry in reversed(recent)),
        )
    )
    character_ids = dict.fromkeys(
        (
            *(person for seed in candidates for person in seed.character_ids),
            *(
                person
                for entry in reversed(recent)
                for person in entry.involved_character_ids
            ),
        )
    )
    locations_by_id = {item.id: item for item in state.world.dynamic.locations}
    characters_by_id = {item.id: item for item in state.world.dynamic.characters}
    locations = tuple(
        locations_by_id[key] for key in location_ids if key in locations_by_id
    )[:5]
    characters = tuple(
        characters_by_id[key] for key in character_ids if key in characters_by_id
    )[:5]
    return WorldNarrativeContext(
        year=state.world.core.year,
        turn=state.world.core.turn,
        cultivation=state.player.cultivation,
        current_location_id=state.player.location_id,
        worldline_id=state.world.core.worldline_id,
        stage=state.world.core.worldline_stage,
        locations=tuple(
            ContextLocation(
                item.id, item.name[:80], item.description[:160], item.id in visited
            )
            for item in locations
        ),
        characters=tuple(
            ContextCharacter(
                item.id,
                item.name[:80],
                item.role[:80],
                item.description[:160],
                item.id in encountered,
            )
            for item in characters
        ),
        recent_experiences=tuple(
            ContextExperience(
                entry.year,
                entry.event_id,
                entry.choice_id,
                entry.location_id,
                tuple(
                    key
                    for key in entry.involved_character_ids
                    if key in {item.id for item in characters}
                ),
                entry.summary[:240],
                tuple(
                    ContextEffect(effect.effect_type, effect.target_id, effect.amount)
                    for effect in entry.applied_effects
                    if effect.effect_type in {"cultivation_delta", "move"}
                )[:4],
            )
            for entry in recent
        ),
    )
