"""候选种子筛选。

该模块只判断哪些 SeedEvent 可以进入当前回合候选池，并抽出最多 3 个。
它不修改 GameState，不应用效果，也不决定最终展示给玩家的那一条事件。
"""

from collections.abc import Sequence
from typing import Protocol

from xianwen.core.events.seed import SeedEvent, StateRequirement
from xianwen.core.state.game_state import GameState
from xianwen.core.state.player_state import PlayerState
from xianwen.core.state.world_state import TIME_SLOTS


class RandomSource(Protocol):
    """可注入随机源。测试传入 random.Random(固定种子)；禁止用全局 random。"""

    def random(self) -> float:
        """返回 [0.0, 1.0) 中的一个浮点数。"""
        ...


class NoEligibleSeedError(ValueError):
    """当前状态没有任何合格事件。这是内容或规则错误，不能静默给空列表。"""


def is_seed_eligible(state: GameState, seed: SeedEvent) -> bool:
    """判断一条种子以当前局状态能否进入候选池。不掷骰。"""
    core = state.world.core
    player = state.player

    if seed.worldline_id is not None and seed.worldline_id != core.worldline_id:
        return False

    if seed.stage is not None and seed.stage != core.worldline_stage:
        return False

    if seed.location_ids:
        if player.location_id is None or player.location_id not in seed.location_ids:
            return False

    # 条件 DSL 尚未冻结：非空 conditions 一律排除，避免未识别规则被当成永远可触发。
    if seed.conditions:
        return False

    # 空 time_slots 不限制。未知时段或与本年时段不符则不合格。
    if seed.time_slots:
        if any(slot not in TIME_SLOTS for slot in seed.time_slots):
            return False
        if core.time_slot not in seed.time_slots:
            return False

    return _matches_required_state(player, core.year, seed.required_state)


def select_candidate_seeds(
    state: GameState,
    seeds: Sequence[SeedEvent],
    rng: RandomSource,
    *,
    max_candidates: int = 3,
) -> tuple[SeedEvent, ...]:
    """优先未玩过的合格事件；全部玩过时选最久未出现的一批。"""
    eligible = tuple(seed for seed in seeds if is_seed_eligible(state, seed))
    drawable = [seed for seed in eligible if seed.weight > 0]
    if not drawable:
        raise NoEligibleSeedError("no eligible seed for current game state")

    last_played: dict[str, int] = {}
    for entry in state.chronicle:
        if not entry.event_id.startswith("core."):
            last_played[entry.event_id] = max(
                entry.turn, last_played.get(entry.event_id, 0)
            )

    unplayed = [seed for seed in drawable if seed.id not in last_played]
    if unplayed:
        remaining = unplayed
    else:
        oldest_turn = min(last_played[seed.id] for seed in drawable)
        remaining = [seed for seed in drawable if last_played[seed.id] == oldest_turn]

    chosen: list[SeedEvent] = []
    take = min(max_candidates, len(remaining))
    for _ in range(take):
        total = sum(seed.weight for seed in remaining)
        if total <= 0:
            raise NoEligibleSeedError("no eligible seed for current game state")
        pick = rng.random() * total
        cursor = 0.0
        for current_index, seed in enumerate(remaining):
            cursor += seed.weight
            if pick < cursor:
                chosen.append(remaining.pop(current_index))
                break
        else:
            chosen.append(remaining.pop())
    return tuple(chosen)


def _matches_required_state(
    player: PlayerState,
    year: int,
    req: StateRequirement | None,
) -> bool:
    """检查年份、修为和玩家标记门槛。"""
    if req is None:
        return True
    if req.min_year is not None and year < req.min_year:
        return False
    if req.max_year is not None and year > req.max_year:
        return False
    if req.min_cultivation is not None and player.cultivation < req.min_cultivation:
        return False
    if req.max_cultivation is not None and player.cultivation > req.max_cultivation:
        return False

    flags = {flag.key for flag in player.flags if flag.value}
    if any(name not in flags for name in req.required_flags):
        return False
    if any(name in flags for name in req.forbidden_flags):
        return False
    return True
