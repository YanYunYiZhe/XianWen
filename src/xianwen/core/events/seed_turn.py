"""新种子回合的最小原子结算入口。

该模块只接受可信 SeedEvent 和已校验 RenderedEvent。
AI 文本只用于展示，不能决定效果。
"""

from dataclasses import dataclass, replace

from xianwen.core.events.chronicle_text import (
    build_fallback_summary,
    location_display_name,
)
from xianwen.core.events.narrative import RenderedChoice, RenderedEvent
from xianwen.core.events.seed import SeedChoice, SeedEvent
from xianwen.core.state.chronicle import ChronicleEntry
from xianwen.core.state.game_state import GameState
from xianwen.core.state.player_state import PlayerState
from xianwen.core.state.world_state import StandardEffect, advance_world


class InvalidSeedTurnError(ValueError):
    """请求的事件、选项或效果不符合可信种子契约。"""


class UnsupportedStandardEffectError(ValueError):
    """当前最小回合尚不支持该 StandardEffect 类型。"""


@dataclass(frozen=True, slots=True)
class SeedTurnResult:
    """新种子回合完成后的完整结果。

    该类型暂时与旧 TurnResult 并存。旧 TurnResult 继续服务
    LegacyGameState；新种子回合使用 GameState。
    """

    state: GameState  # 完成结算后的完整新状态
    event_id: str  # 实际执行的可信种子 ID
    choice_id: str  # 玩家实际选择的固定选项 ID
    result_text: str  # 展示给玩家的已校验结果文字


def apply_seed_choice(
    state: GameState,
    seed: SeedEvent,
    rendered_event: RenderedEvent,
    choice_id: str,
    *,
    expected_version: int,
) -> SeedTurnResult:
    """结算一次新种子回合。

    原子性来自不可变状态：
    - 先校验展示事件和选项；
    - 再从可信 SeedEvent 读取效果；
    - 计算完整的新 PlayerState 和 WorldSnapshot；
    - 只有全部成功后，才组成并返回新 GameState。

    任一校验失败或版本冲突都会抛异常，不会返回半个状态。
    """
    _validate_rendered_event(seed, rendered_event)

    seed_choice = _resolve_seed_choice(seed, choice_id)
    rendered_choice = _resolve_rendered_choice(rendered_event, choice_id)

    new_player, applied_effects = _apply_player_effects(
        state.player,
        seed_choice.effects,
        known_location_ids=_known_location_ids(state),
    )

    new_world = advance_world(
        state.world,
        expected_version=expected_version,
        applied_effects=applied_effects,
        source="core",
    )

    chronicle_entry = ChronicleEntry(
        id=_chronicle_id(state.world.core.turn, seed.id, seed_choice.id),
        turn=state.world.core.turn,
        year=state.world.core.year,
        event_id=seed.id,
        choice_id=seed_choice.id,
        location_id=new_player.location_id,
        involved_character_ids=seed.character_ids,
        summary=build_fallback_summary(
            year=state.world.core.year,
            location_name=location_display_name(state, new_player.location_id),
            choice_label=seed_choice.fallback_label,
            effects=applied_effects,
            state=state,
        ),
        applied_effects=applied_effects,
        summary_source="fallback",
        tags=seed.tags or (seed.category,),
    )

    new_state = GameState(
        player=new_player,
        world=new_world,
        chronicle=(*state.chronicle, chronicle_entry),
        foreshadows=state.foreshadows,
    )

    return SeedTurnResult(
        state=new_state,
        event_id=seed.id,
        choice_id=seed_choice.id,
        result_text=rendered_choice.result_text,
    )


def _validate_rendered_event(
    seed: SeedEvent,
    rendered_event: RenderedEvent,
) -> None:
    """确认展示事件确实来自指定种子，不能被客户端篡改。

    RenderedEvent 可以来自后备渲染，也可以来自通过校验的 AI 草稿。
    但进入状态结算前必须再次核对 seed_id、选项数量和选项顺序。
    """
    if rendered_event.seed_id != seed.id:
        raise InvalidSeedTurnError(
            f"rendered event seed_id does not match seed: {rendered_event.seed_id!r}"
        )

    if not rendered_event.scene_text.strip():
        raise InvalidSeedTurnError("rendered event scene_text must not be empty")

    if len(rendered_event.choices) != len(seed.choices):
        raise InvalidSeedTurnError(
            "rendered event choice count must match the seed event"
        )

    for expected, actual in zip(seed.choices, rendered_event.choices, strict=True):
        if actual.choice_id != expected.id:
            raise InvalidSeedTurnError(
                "rendered event choice ids must match seed choices in order"
            )
        if not actual.display_text.strip():
            raise InvalidSeedTurnError("rendered choice display_text must not be empty")
        if not actual.result_text.strip():
            raise InvalidSeedTurnError("rendered choice result_text must not be empty")


def _resolve_seed_choice(seed: SeedEvent, choice_id: str) -> SeedChoice:
    """只从可信种子中查找规则选项。"""
    for choice in seed.choices:
        if choice.id == choice_id:
            return choice
    raise InvalidSeedTurnError(f"unknown choice id {choice_id!r} for seed {seed.id!r}")


def _resolve_rendered_choice(
    rendered_event: RenderedEvent,
    choice_id: str,
) -> RenderedChoice:
    """从已校验展示事件中查找对应文字。"""
    for choice in rendered_event.choices:
        if choice.choice_id == choice_id:
            return choice
    raise InvalidSeedTurnError(f"unknown choice id {choice_id!r} for rendered event")


def _known_location_ids(state: GameState) -> frozenset[str]:
    """本局已经登记、可以移动前往的地点。"""
    return frozenset(location.id for location in state.world.dynamic.locations)


def _apply_player_effects(
    player: PlayerState,
    effects: tuple[StandardEffect, ...],
    *,
    known_location_ids: frozenset[str],
) -> tuple[PlayerState, tuple[StandardEffect, ...]]:
    """应用修为和移动，并返回实际效果。

    未知效果或未登记地点整次拒绝，不返回半个状态。
    修为仍先按请求加总再钳到不少于 0。移动只在地点真正变化时入账。
    """
    _validate_player_effects(effects, known_location_ids)
    cultivation_effects = tuple(
        effect for effect in effects if effect.effect_type == "cultivation_delta"
    )
    cultivation_player, cultivation_applied = _apply_cultivation(
        player,
        cultivation_effects,
    )
    location_id, move_applied = _apply_moves(player.location_id, effects)
    applied = _merge_applied_effects(effects, cultivation_applied, move_applied)
    return (
        replace(
            cultivation_player,
            location_id=location_id,
        ),
        applied,
    )


def _validate_player_effects(
    effects: tuple[StandardEffect, ...],
    known_location_ids: frozenset[str],
) -> None:
    """先检查全部效果。任一不合法则整次结算失败。"""
    for effect in effects:
        if effect.effect_type == "cultivation_delta":
            if effect.target_id not in {None, "player"}:
                raise InvalidSeedTurnError(
                    "cultivation_delta target must be player or None"
                )
            if effect.amount is None:
                raise InvalidSeedTurnError(
                    "cultivation_delta requires an integer amount"
                )
            continue
        if effect.effect_type == "move":
            if effect.target_id not in known_location_ids:
                raise InvalidSeedTurnError(
                    f"move target is not a registered location: {effect.target_id!r}"
                )
            continue
        raise UnsupportedStandardEffectError(
            f"unsupported standard effect: {effect.effect_type!r}"
        )


def _apply_cultivation(
    player: PlayerState,
    effects: tuple[StandardEffect, ...],
) -> tuple[PlayerState, tuple[StandardEffect, ...]]:
    """按请求加总修为，再把低于 0 的结果钳到 0。"""
    cultivation = player.cultivation
    for effect in effects:
        cultivation += effect.amount or 0
    if cultivation < 0:
        cultivation = 0
    new_player = replace(player, cultivation=cultivation)
    applied = _effects_matching_cultivation_delta(
        list(effects),
        actual_delta=new_player.cultivation - player.cultivation,
    )
    return new_player, applied


def _apply_moves(
    location_id: str | None,
    effects: tuple[StandardEffect, ...],
) -> tuple[str | None, tuple[StandardEffect, ...]]:
    """依次移动。已经站在目标地点上的移动不记入实际效果。"""
    applied: list[StandardEffect] = []
    for effect in effects:
        if effect.effect_type != "move":
            continue
        if effect.target_id == location_id:
            continue
        location_id = effect.target_id
        applied.append(effect)
    return location_id, tuple(applied)


def _merge_applied_effects(
    requested: tuple[StandardEffect, ...],
    cultivation_applied: tuple[StandardEffect, ...],
    move_applied: tuple[StandardEffect, ...],
) -> tuple[StandardEffect, ...]:
    """按原选项顺序拼回实际修为和实际移动。"""
    cultivation_cursor = 0
    move_cursor = 0
    applied: list[StandardEffect] = []
    for effect in requested:
        if effect.effect_type == "cultivation_delta":
            applied.append(cultivation_applied[cultivation_cursor])
            cultivation_cursor += 1
        elif effect.effect_type == "move":
            if (
                move_cursor < len(move_applied)
                and move_applied[move_cursor].target_id == effect.target_id
            ):
                applied.append(move_applied[move_cursor])
                move_cursor += 1
    return tuple(applied)


def _effects_matching_cultivation_delta(
    effects: list[StandardEffect],
    *,
    actual_delta: int,
) -> tuple[StandardEffect, ...]:
    """让记录下来的修为变化之和等于玩家修为的实际差值。"""
    if not effects:
        return ()

    requested = sum(effect.amount or 0 for effect in effects)
    adjustment = actual_delta - requested
    if adjustment == 0:
        return tuple(effects)

    last = effects[-1]
    rewritten = replace(last, amount=(last.amount or 0) + adjustment)
    return (*effects[:-1], rewritten)


def apply_foreshadow_lapse(
    state: GameState,
    *,
    turn: int,
    year: int,
) -> GameState:
    """到期未回收时扣 1 点修为，并写入实际效果。不推进年份。"""
    new_player, applied_effects = _apply_player_effects(
        state.player,
        (StandardEffect(effect_type="cultivation_delta", amount=-1),),
        known_location_ids=_known_location_ids(state),
    )
    entry = ChronicleEntry(
        id=f"chronicle.{turn}.core.foreshadow.lapse",
        turn=turn,
        year=year,
        event_id="core.foreshadow.lapse",
        choice_id="core.lapse",
        location_id=new_player.location_id,
        involved_character_ids=(),
        summary=build_fallback_summary(
            year=year,
            location_name=location_display_name(state, new_player.location_id),
            choice_label="应验之期已过",
            effects=applied_effects,
            state=state,
        ),
        applied_effects=applied_effects,
        summary_source="fallback",
        tags=("foreshadow",),
    )
    return replace(
        state,
        player=new_player,
        chronicle=(*state.chronicle, entry),
    )


def _chronicle_id(turn: int, event_id: str, choice_id: str) -> str:
    """生成当前最小实现使用的可追踪事件簿 ID。"""
    return f"chronicle.{turn}.{event_id}.{choice_id}"
