"""核心事件簿模板摘要。AI 只能润色，不能改这里生成的事实句。"""

from xianwen.core.state.game_state import GameState
from xianwen.core.state.world_state import StandardEffect

UNKNOWN_LOCATION = "未知之地"


def build_fallback_summary(
    *,
    year: int,
    location_name: str,
    choice_label: str,
    effects: tuple[StandardEffect, ...],
) -> str:
    """用已结算事实生成一到两句后备摘要。"""
    return (
        f"第{year}年，在{location_name}选择{choice_label}，{_effect_clause(effects)}。"
    )


def location_display_name(state: GameState, location_id: str | None) -> str:
    """从动态地点表取显示名；尚未登记时退回未知之地。"""
    if location_id is None or not location_id.strip():
        return UNKNOWN_LOCATION
    for location in state.world.dynamic.locations:
        if location.id == location_id:
            return location.name
    return UNKNOWN_LOCATION


def _effect_clause(effects: tuple[StandardEffect, ...]) -> str:
    parts: list[str] = []
    for effect in effects:
        if effect.effect_type != "cultivation_delta" or effect.amount is None:
            continue
        amount = effect.amount
        signed = f"+{amount}" if amount >= 0 else str(amount)
        parts.append(f"修为 {signed}")
    if not parts:
        return "未改修为"
    return "，".join(parts)
