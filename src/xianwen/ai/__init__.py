"""AI 层。当前只提供本地 Mock；真实模型由 E 接入。"""

from xianwen.ai.mock import MockForeshadowAssessor, MockTurnGenerator

__all__ = ["MockForeshadowAssessor", "MockTurnGenerator"]
