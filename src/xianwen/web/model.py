"""服务端的 Web 单局模型预算与回合准备。"""

import os
from collections.abc import Sequence
from dataclasses import dataclass, field
from secrets import randbits
from threading import Lock

import httpx

from xianwen.ai.deepseek import DeepSeekTurnGenerator
from xianwen.core import SeedEvent, make_turn_rng, prepare_turn, start_new_game
from xianwen.core.state.game_state import GameState

_MAX_SESSIONS = 128
_client = httpx.Client(trust_env=False)


@dataclass
class _ModelSession:
    generator: DeepSeekTurnGenerator
    lock: Lock = field(default_factory=Lock)


_sessions: dict[int, _ModelSession] = {}
_sessions_lock = Lock()


def start_web_game() -> GameState:
    """只有服务端新开局能创建一个新的模型预算。"""
    key = os.environ.get("XIANWEN_MODEL_API_KEY", "").strip()
    if not key or key == "YOUR_API_KEY_HERE":
        return start_new_game()

    with _sessions_lock:
        world_seed = randbits(128)
        while world_seed in _sessions:
            world_seed = randbits(128)
        if len(_sessions) >= _MAX_SESSIONS:
            del _sessions[next(iter(_sessions))]
        _sessions[world_seed] = _ModelSession(DeepSeekTurnGenerator(_client, key))
    return start_new_game(world_seed=world_seed)


def prepare_web_turn(
    state: GameState, seeds: Sequence[SeedEvent] | None = None
) -> GameState:
    """沿用当前局的预算；较旧的存档仍可用后备文本游玩。"""
    rng = make_turn_rng(state)
    if state.pending is not None:
        return prepare_turn(state, rng, seeds=seeds)
    with _sessions_lock:
        session = _sessions.get(state.world.core.world_seed)
    if session is None:
        return prepare_turn(state, rng, seeds=seeds)
    with session.lock:
        return prepare_turn(state, rng, seeds=seeds, generator=session.generator)


def describe_model_session(state: GameState) -> str:
    """只展示当前服务端会话状态，不输出 Key 或模型响应。"""
    with _sessions_lock:
        session = _sessions.get(state.world.core.world_seed)
    if session is None:
        return "叙事来源：后备文本（本局没有可用模型会话，请配置 Key 后新开一局）"
    with session.lock:
        generator = session.generator
        if getattr(generator, "used_model", False):
            status = getattr(generator, "content_status", "")
            return f"叙事来源：DeepSeek（本回合扩写成功）；{status}"
        reason = getattr(generator, "last_error", None) or "本回合未成功调用模型"
        return f"叙事来源：后备文本（{reason}）"
