"""确定性回合生成器。不访问网络，供测试和无 Key 路径使用。"""

from xianwen.core.events.narrative import NarrativeChoice, NarrativeDraft
from xianwen.core.events.seed import SeedEvent
from xianwen.core.generation.models import (
    CharacterDraft,
    ChoiceDraft,
    ContentGenerationDraft,
    EffectDraft,
    EventDraft,
    LocationDraft,
)
from xianwen.core.state.foreshadow import ForeshadowAssessment, ForeshadowProposal

MOCK_GENERATOR_VERSION = "mock.1"


class MockTurnGenerator:
    """把种子后备文本加上标记，并提交一条合法的最小内容提案。"""

    generator_version = MOCK_GENERATOR_VERSION

    def generate_narrative(
        self,
        candidates: tuple[SeedEvent, ...],
    ) -> NarrativeDraft:
        seed = candidates[0]
        return NarrativeDraft(
            seed_id=seed.id,
            scene_text=f"【模拟扩写】{seed.fallback_scene_text}",
            choices=tuple(
                NarrativeChoice(
                    choice_id=choice.id,
                    display_text=f"【模拟】{choice.fallback_label}",
                    result_text=f"【模拟】{choice.fallback_result_text}",
                )
                for choice in seed.choices
            ),
        )

    def generate_content(
        self,
        seed: SeedEvent,
    ) -> ContentGenerationDraft | None:
        return ContentGenerationDraft(
            derived_from_seed_id=seed.id,
            locations=(
                LocationDraft(
                    local_id="loc.shed",
                    name="炭棚",
                    description="村口槐树后头的半间炭棚，堆着未干的松枝。",
                    location_type="shed",
                    tags=("village", "shed"),
                    connected_to=("base.village",),
                ),
            ),
            characters=(
                CharacterDraft(
                    local_id="char.porter",
                    name="挑炭汉",
                    role="过路苦力",
                    faction_id=None,
                    description="从北面山路下来歇脚的挑炭人。",
                    traits=("tired",),
                    relationship_hint=None,
                ),
            ),
            events=(
                EventDraft(
                    local_id="event.ask_porter",
                    derived_from_seed_id=seed.id,
                    title="炭棚歇脚",
                    scene_text="槐树后的炭棚里，挑炭汉放下担子揉肩。",
                    location_id="loc.shed",
                    character_ids=("char.porter",),
                    choices=(
                        ChoiceDraft(
                            local_id="ask",
                            label="问一问北面山路",
                            result_text="他含糊说了几句雾气，便不愿再提。",
                            effects=(
                                EffectDraft(
                                    effect_type="cultivation_delta",
                                    amount=1,
                                ),
                            ),
                        ),
                        ChoiceDraft(
                            local_id="leave",
                            label="点头离开",
                            result_text="你没多问，转身回石坪。",
                        ),
                    ),
                ),
            ),
        )


class MockForeshadowAssessor:
    """固定给过线分数，供无模型和测试使用。"""

    def assess(self, proposal: ForeshadowProposal) -> ForeshadowAssessment:
        del proposal
        return ForeshadowAssessment(
            world_consistency=80,
            causal_clarity=80,
            payoff_feasibility=80,
            narrative_value=70,
            spoiler_risk=20,
            total_score=80,
            recommendation="accept",
            reason="本地 Mock 固定通过。",
        )
