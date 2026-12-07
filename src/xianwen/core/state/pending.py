"""当前正在等待玩家选择的回合。

该结构保存展示文字、锁定 ID、来源与内容指纹。规则效果仍在可信 SeedEvent 中。
放在 state 包内，避免 GameState 依赖 events。
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PendingChoice:
    """已锁定、可以画在按钮上的一个选项。不含效果。"""

    choice_id: str  # 对应可信种子中的选项 ID
    display_text: str  # 按钮上显示的文字
    result_text: str  # 选择后展示的结果文字


@dataclass(frozen=True, slots=True)
class PendingTurn:
    """本回合已经锁定、刷新后仍应显示的事件。"""

    seed_id: str  # 锁定的可信事件 ID
    scene_text: str  # 已确定的场景文字
    choices: tuple[PendingChoice, ...]  # 已确定的选项文字
    prepared_version: int  # 锁定时的状态版本，提交选择时必须核对
    due_foreshadow_ids: tuple[str, ...] = ()  # 这一回必须结清的伏笔 ID
    payoff_seed_id: str | None = None  # 这一回的回收事件；没有到期伏笔时为空
    source_plugin_id: str | None = None  # 锁定时可信种子的来源
    seed_fingerprint: str | None = None  # 锁定时内容指纹，不含可执行效果
