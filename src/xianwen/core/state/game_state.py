"""当前局完整不可变快照。"""

from dataclasses import dataclass, field

from xianwen.core.state.chronicle import ChronicleEntry
from xianwen.core.state.foreshadow import ForeshadowBook
from xianwen.core.state.pending import PendingTurn
from xianwen.core.state.player_state import PlayerState
from xianwen.core.state.world_state import WorldSnapshot


@dataclass(frozen=True, slots=True)
class GameState:
    """新 PRD 定义的完整局状态。"""

    player: PlayerState = field(default_factory=PlayerState)
    world: WorldSnapshot = field(default_factory=WorldSnapshot)

    # 已发生事件的结构化历史
    chronicle: tuple[ChronicleEntry, ...] = ()

    # 玩家不可见的伏笔账本
    foreshadows: ForeshadowBook = field(default_factory=ForeshadowBook)

    # 当前等待玩家选择的回合；开局或结算后为空
    pending: PendingTurn | None = None

    # 当局是否已经走到结局；结束后不可再准备或提交
    ended: bool = False
    ending_id: str | None = None  # 核心判定的结局 ID；未结束时为空

    def __post_init__(self) -> None:
        if self.ended:
            if self.ending_id is None or not self.ending_id.strip():
                raise ValueError("ended game must have ending_id")
        elif self.ending_id is not None:
            raise ValueError("ending_id is only allowed when the game has ended")
