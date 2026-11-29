"""伏笔账本数据结构。"""

from dataclasses import dataclass


def _require_text(value: str, field_name: str) -> None:
    if not value.strip():
        raise ValueError(f"{field_name} must not be empty")


def _require_score(value: int, field_name: str) -> None:
    if not 0 <= value <= 100:
        raise ValueError(f"{field_name} must be between 0 and 100")


@dataclass(frozen=True, slots=True)
class ForeshadowProposal:
    """AI 提出的未认证伏笔候选。"""

    source_event_id: str  # 来源事件 ID
    content: str  # 隐藏伏笔内容
    payoff_tags: tuple[str, ...]  # 未来回收事件匹配标签
    proposed_due_turn: int  # 建议到期回合
    source_choice_id: str | None = None  # 触发选项 ID
    stakes: str = "未响应则由核心调度后备回收。"  # 回收后的风险或收益

    def __post_init__(self) -> None:
        _require_text(self.source_event_id, "foreshadow_proposal.source_event_id")
        _require_text(self.content, "foreshadow_proposal.content")
        _require_text(self.stakes, "foreshadow_proposal.stakes")
        if self.source_choice_id is not None:
            _require_text(self.source_choice_id, "foreshadow_proposal.source_choice_id")
        if self.proposed_due_turn < 1:
            raise ValueError("foreshadow_proposal.proposed_due_turn must be at least 1")
        if not self.payoff_tags:
            raise ValueError("foreshadow_proposal.payoff_tags must not be empty")
        for tag in self.payoff_tags:
            _require_text(tag, "foreshadow_proposal.payoff_tags")
        if len(set(self.payoff_tags)) != len(self.payoff_tags):
            raise ValueError("foreshadow_proposal.payoff_tags must be unique")


@dataclass(frozen=True, slots=True)
class ForeshadowAssessment:
    """第二个评审 agent 对伏笔候选的结构化评分。"""

    world_consistency: int  # 0-100，世界观一致性
    causal_clarity: int  # 0-100，因果清晰度
    payoff_feasibility: int  # 0-100，未来回收可行性
    narrative_value: int  # 0-100，叙事价值
    spoiler_risk: int  # 0-100，提前泄露风险
    total_score: int  # 0-100，综合评分
    recommendation: str  # accept / revise / reject
    reason: str  # 评分理由

    def __post_init__(self) -> None:
        _require_score(self.world_consistency, "assessment.world_consistency")
        _require_score(self.causal_clarity, "assessment.causal_clarity")
        _require_score(self.payoff_feasibility, "assessment.payoff_feasibility")
        _require_score(self.narrative_value, "assessment.narrative_value")
        _require_score(self.spoiler_risk, "assessment.spoiler_risk")
        _require_score(self.total_score, "assessment.total_score")
        _require_text(self.reason, "assessment.reason")
        if self.recommendation not in {"accept", "revise", "reject"}:
            raise ValueError(
                "assessment.recommendation must be accept, revise or reject"
            )


@dataclass(frozen=True, slots=True)
class ForeshadowPolicy:
    """伏笔认证阈值与活跃上限。生产默认值仍未冻结。"""

    min_total_score: int
    min_world_consistency: int
    min_payoff_feasibility: int
    max_active: int
    max_due_offset: int

    def __post_init__(self) -> None:
        for name in (
            "min_total_score",
            "min_world_consistency",
            "min_payoff_feasibility",
        ):
            _require_score(getattr(self, name), f"foreshadow_policy.{name}")
        if self.max_active < 1:
            raise ValueError("foreshadow_policy.max_active must be at least 1")
        if self.max_due_offset < 1:
            raise ValueError("foreshadow_policy.max_due_offset must be at least 1")


@dataclass(frozen=True, slots=True)
class ForeshadowRecord:
    """认证后的隐藏伏笔事实。"""

    id: str  # 伏笔记录 ID
    source_event_id: str  # 来源事件 ID
    source_turn: int  # 提出伏笔的回合
    content: str  # 隐藏事实
    payoff_tags: tuple[str, ...]  # 未来回收事件匹配标签
    due_turn: int  # 最晚响应回合
    status: str  # certified / due / resolved / expired
    assessment: ForeshadowAssessment  # 认证评分记录


@dataclass(frozen=True, slots=True)
class ForeshadowBook:
    """当前局所有伏笔记录的隐藏账本。"""

    records: tuple[ForeshadowRecord, ...] = ()
    max_active: int = 0  # 活跃伏笔上限；0 表示尚未配置


def default_foreshadow_policy() -> ForeshadowPolicy:
    """步骤 7 Mock 使用的最小策略。"""
    return ForeshadowPolicy(
        min_total_score=60,
        min_world_consistency=50,
        min_payoff_feasibility=50,
        max_active=2,
        max_due_offset=10,
    )
