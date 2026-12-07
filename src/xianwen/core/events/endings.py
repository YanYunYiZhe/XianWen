"""十年上限与基础结局判定。

结局由核心根据已玩回合和修为决定，AI 和展示文字不能指定结局。
本步不切换世界线；worldline_id 仍由专用迁移接口负责。
"""

MAX_TURNS = 10  # 可游玩回合为 1 到 10；第 10 次选择后结束
INITIATED_MIN_CULTIVATION = 5  # 十年入门所需的最低修为

ENDING_INITIATED = "base.ending.initiated"  # 十年入门
ENDING_MUNDANE = "base.ending.mundane"  # 十年碌碌


class GameEndedError(ValueError):
    """当局已经结束，不能再准备或结算回合。"""


def should_end_after_turn(played_turn: int) -> bool:
    """刚玩完的回合是否已达到十年上限。"""
    return played_turn >= MAX_TURNS


def resolve_ending(cultivation: int) -> str:
    """按结算后修为选择基础结局。"""
    if cultivation >= INITIATED_MIN_CULTIVATION:
        return ENDING_INITIATED
    return ENDING_MUNDANE
