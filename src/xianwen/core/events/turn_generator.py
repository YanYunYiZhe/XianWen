"""准备回合可插入的叙事与内容生成接口。

真实模型由 AI 层实现；核心只依赖该协议，失败时自行回退。
"""

from typing import Protocol, runtime_checkable

from xianwen.core.events.context import WorldNarrativeContext
from xianwen.core.events.narrative import NarrativeDraft
from xianwen.core.events.seed import SeedEvent
from xianwen.core.generation.models import ContentGenerationDraft


class TurnGenerator(Protocol):
    """单回合叙事与可选内容提案。不得返回 GameState 或效果结算结果。"""

    def generate_narrative(
        self,
        candidates: tuple[SeedEvent, ...],
    ) -> NarrativeDraft:
        """从候选中选择一条并扩写展示文字。"""
        ...

    def generate_content(
        self,
        seed: SeedEvent,
    ) -> ContentGenerationDraft | None:
        """围绕锁定种子提出新地点、人物和事件；无提案时返回 None。"""
        ...


@runtime_checkable
class WorldContextReceiver(Protocol):
    """可选能力：旧生成器无需实现，核心只提供公开事实投影。"""

    def set_world_context(self, context: WorldNarrativeContext) -> None: ...
