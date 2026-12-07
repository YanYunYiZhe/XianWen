"""地图地点查询与不推进年度的玩家移动。"""

from dataclasses import dataclass, replace

from xianwen.core.state.chronicle import ChronicleEntry
from xianwen.core.state.game_state import GameState
from xianwen.core.state.world_state import (
    StandardEffect,
    StateVersionConflictError,
    apply_state_transition,
    build_state_transition,
)


class InvalidMapMoveError(ValueError):
    """地图移动目标或当前游戏阶段不允许移动。"""


@dataclass(frozen=True, slots=True)
class MapLocation:
    id: str
    name: str
    description: str
    is_current: bool
    can_travel: bool
    unavailable_reason: str | None


@dataclass(frozen=True, slots=True)
class MapView:
    current_location_id: str | None
    locations: tuple[MapLocation, ...]


@dataclass(frozen=True, slots=True)
class MapMoveResult:
    state: GameState
    from_location_id: str | None
    target_location_id: str


def get_map_view(state: GameState) -> MapView:
    """从已登记地点投影地图；查询不改变游戏状态。"""
    locations = []
    for location in state.world.dynamic.locations:
        reason = _unavailable_reason(state, location.id)
        locations.append(
            MapLocation(
                id=location.id,
                name=location.name,
                description=location.description,
                is_current=location.id == state.player.location_id,
                can_travel=reason is None,
                unavailable_reason=reason,
            )
        )
    return MapView(state.player.location_id, tuple(locations))


def move_player(
    state: GameState, target_location_id: str, *, expected_version: int
) -> MapMoveResult:
    """移动到已登记地点；保持年度和回合，原子提交位置与事件簿。"""
    current_version = state.world.core.state_version
    if type(expected_version) is not int or expected_version != current_version:
        raise StateVersionConflictError(
            f"Expected version {expected_version}, current version is {current_version}"
        )
    if not isinstance(target_location_id, str) or not target_location_id.strip():
        raise InvalidMapMoveError("target location id must not be empty")
    target = next(
        (
            item
            for item in state.world.dynamic.locations
            if item.id == target_location_id
        ),
        None,
    )
    if target is None:
        raise InvalidMapMoveError("target is not a registered location")
    reason = _unavailable_reason(state, target_location_id)
    if reason is not None:
        raise InvalidMapMoveError(reason)

    origin = next(
        (
            item
            for item in state.world.dynamic.locations
            if item.id == state.player.location_id
        ),
        None,
    )
    origin_name = origin.name if origin is not None else "未知地点"
    effect = StandardEffect(effect_type="move", target_id=target_location_id)
    transition = build_state_transition(
        state.world, expected_version=expected_version, applied_effects=(effect,)
    )
    new_world = apply_state_transition(state.world, transition)
    entry = ChronicleEntry(
        id=f"core.map_travel.{new_world.core.state_version}",
        turn=state.world.core.turn,
        year=state.world.core.year,
        event_id="core.map_travel",
        choice_id=target_location_id,
        location_id=target_location_id,
        involved_character_ids=(),
        summary=f"你从{origin_name}前往{target.name}。",
        applied_effects=(effect,),
        summary_source="fallback",
    )
    new_state = replace(
        state,
        player=replace(state.player, location_id=target_location_id),
        world=new_world,
        chronicle=(*state.chronicle, entry),
    )
    return MapMoveResult(new_state, state.player.location_id, target_location_id)


def _unavailable_reason(state: GameState, target_location_id: str) -> str | None:
    if state.ended:
        return "本局已结束，不能移动。"
    if state.pending is not None:
        return "请先完成当前事件，再前往其他地点。"
    if target_location_id == state.player.location_id:
        return "你已经在此地。"
    return None
