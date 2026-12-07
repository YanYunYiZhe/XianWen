"""已登记生成地点没有年度候选时的确定性退路，不自动发放奖励。"""

from xianwen.core.events.seed import NarrativeBrief, SeedChoice, SeedEvent
from xianwen.core.state.world_state import StandardEffect

TRAVEL_REST = SeedEvent(
    id="base.travel_rest",
    category="daily",
    fallback_scene_text="此地暂没有新的际遇。你可以停留歇息，或返回青石村口。",
    ai_prompt="描写短暂歇息或返村，不虚构人物、经历或奖励。",
    narrative_brief=NarrativeBrief(
        premise="旅途中暂无新的际遇。",
        tone="平静",
        required_beats=(),
        allowed_improvisation=(),
        forbidden_content=("不得声称获得修为或物品",),
    ),
    choices=(
        SeedChoice(
            id="wait",
            fallback_label="留在此地歇息",
            result_hint="停留歇息，没有属性奖励。",
            fallback_result_text="你在此歇息，平静度过了一年。",
        ),
        SeedChoice(
            id="return",
            fallback_label="返回青石村口",
            result_hint="返回青石村口，没有属性奖励。",
            fallback_result_text="你收拾行装，沿路回到了青石村口。",
            effects=(StandardEffect(effect_type="move", target_id="base.village"),),
        ),
    ),
)
