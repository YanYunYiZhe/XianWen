"""服务端的 Web 单局模型预算与回合准备。"""

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from secrets import randbits
from threading import Lock
from uuid import UUID

import httpx

from xianwen.ai.deepseek import (
    CALL_LIMIT,
    TOKEN_LIMIT,
    TOKEN_WARNING,
    DeepSeekTurnGenerator,
)
from xianwen.core import SeedEvent, make_turn_rng, prepare_turn, start_new_game
from xianwen.core.state.game_state import GameState

_MAX_SESSIONS = 128
_KEY_SET_LIMIT = 256
_client = httpx.Client(trust_env=False)


@dataclass
class _ModelSession:
    generator: DeepSeekTurnGenerator
    lock: Lock = field(default_factory=Lock)
    key_source: str = "env"


@dataclass(frozen=True, slots=True)
class ModelStatus:
    """模型会话与预算的安全投影，不包含 Key 或响应正文。"""

    connected: bool
    session_state: str
    key_source: str
    calls: int
    tokens: int
    token_limit: int
    call_limit: int
    warning: bool
    exhausted: bool
    notice: str | None
    last_error: str | None


_sessions: dict[tuple[str, int], _ModelSession] = {}
_sessions_lock = Lock()
_key_set: dict[tuple[str, int], None] = {}


def normalize_client_id(value: str | None) -> str | None:
    """把浏览器标识规范成小写 UUID；缺失或非法时返回 None。"""
    if not value or len(value) != 36:
        return None
    try:
        return str(UUID(value))
    except (AttributeError, TypeError, ValueError):
        return None


def start_web_game(client_id: str = "", api_key: str | None = None) -> GameState:
    """只有服务端新开局能创建一个新的模型预算；本次输入的 Key 优先。"""
    provided = (api_key or "").strip()
    key = provided or _environment_key()
    if not key:
        return start_new_game()

    with _sessions_lock:
        world_seed = randbits(128)
        slot = (client_id, world_seed)
        while slot in _sessions:
            world_seed = randbits(128)
            slot = (client_id, world_seed)
        if len(_sessions) >= _MAX_SESSIONS:
            del _sessions[next(iter(_sessions))]
        _sessions[slot] = _ModelSession(
            DeepSeekTurnGenerator(_client, key),
            key_source="input" if provided else "env",
        )
        _remember_key_locked(slot)
    return start_new_game(world_seed=world_seed)


def set_model_key(
    state: GameState,
    client_id: str,
    api_key: str,
    usage: Mapping[str, int] | None = None,
) -> None:
    """为当前存档的槽建立或替换 Key，保留已计用量与存档基线。"""
    slot = (client_id, state.world.core.world_seed)
    while True:
        with _sessions_lock:
            old = _sessions.get(slot)
        if old is None:
            with _sessions_lock:
                if _sessions.get(slot) is not None:
                    continue
                if len(_sessions) >= _MAX_SESSIONS:
                    del _sessions[next(iter(_sessions))]
                _sessions[slot] = _ModelSession(
                    _new_generator(api_key, usage=usage),
                    key_source="input",
                )
                _remember_key_locked(slot)
            return
        with old.lock:
            with _sessions_lock:
                if _sessions.get(slot) is not old:
                    continue
                _sessions[slot] = _ModelSession(
                    _new_generator(
                        api_key,
                        calls=old.generator.calls,
                        tokens=old.generator.tokens,
                        usage=usage,
                    ),
                    key_source="input",
                )
                _remember_key_locked(slot)
            return


def _new_generator(
    api_key: str,
    *,
    calls: int = 0,
    tokens: int = 0,
    usage: Mapping[str, int] | None = None,
) -> DeepSeekTurnGenerator:
    generator = DeepSeekTurnGenerator(_client, api_key)
    generator.calls = calls
    generator.tokens = tokens
    _apply_usage_baseline(generator, usage)
    return generator


def prepare_web_turn(
    state: GameState,
    seeds: Sequence[SeedEvent] | None = None,
    client_id: str = "",
    usage: Mapping[str, int] | None = None,
) -> GameState:
    """沿用当前局的预算；较旧的存档仍可用后备文本游玩。

    发请求前先把存档用量并入会话计数，避免存档已达上限、进程内计数仍低时
    继续发起模型请求。
    """
    rng = make_turn_rng(state)
    if state.pending is not None:
        return prepare_turn(state, rng, seeds=seeds)
    slot = (client_id, state.world.core.world_seed)
    while True:
        with _sessions_lock:
            session = _sessions.get(slot)
        if session is None:
            if not client_id:
                return prepare_turn(state, rng, seeds=seeds)
            session = _open_env_session(slot, usage)
            if session is None:
                return prepare_turn(state, rng, seeds=seeds)
        with session.lock:
            with _sessions_lock:
                if _sessions.get(slot) is not session:
                    continue
            _apply_usage_baseline(session.generator, usage)
            return prepare_turn(state, rng, seeds=seeds, generator=session.generator)


def usage_snapshot(
    state: GameState, client_id: str, stored: Mapping[str, int] | None = None
) -> dict[str, int]:
    """把会话计数与存档基线合并成要写回存档的用量。"""
    calls, tokens, _ = _counters(state, client_id, stored)
    return {"calls": calls, "tokens": tokens}


def describe_model_session(state: GameState, client_id: str = "") -> str:
    """只展示当前服务端会话状态，不输出 Key 或模型响应。"""
    with _sessions_lock:
        session = _sessions.get((client_id, state.world.core.world_seed))
    if session is None:
        return "叙事来源：后备文本（本局没有可用模型会话，请配置 Key 后新开一局）"
    with session.lock:
        generator = session.generator
        if getattr(generator, "used_model", False):
            status = getattr(generator, "content_status", "")
            return f"叙事来源：DeepSeek（本回合扩写成功）；{status}"
        reason = getattr(generator, "last_error", None) or "本回合未成功调用模型"
        return f"叙事来源：后备文本（{reason}）"


def describe_model_status(
    state: GameState, client_id: str, stored: Mapping[str, int] | None = None
) -> ModelStatus:
    """投影当前槽的会话状态和预算；只返回安全分类。"""
    slot = (client_id, state.world.core.world_seed)
    with _sessions_lock:
        session = _sessions.get(slot)
        remembered = slot in _key_set
    calls, tokens, last_error = _counters(state, client_id, stored)
    exhausted = calls >= CALL_LIMIT or tokens >= TOKEN_LIMIT

    if session is None:
        expired = calls > 0 or tokens > 0 or remembered
        return ModelStatus(
            connected=False,
            session_state="expired" if expired else "absent",
            key_source="none",
            calls=calls,
            tokens=tokens,
            token_limit=TOKEN_LIMIT,
            call_limit=CALL_LIMIT,
            warning=tokens >= TOKEN_WARNING,
            exhausted=exhausted,
            notice=(
                "本局的模型会话已失效，当前使用后备文本；重新填写 Key 后可继续。"
                if expired
                else (
                    "本进程没有本局的模型会话，当前使用后备文本；"
                    "如需模型生成，请重新填写 Key。"
                )
            ),
            last_error=None,
        )

    if exhausted:
        notice = "本局模型预算已耗尽，当前使用后备文本。"
    elif last_error is not None:
        notice = f"最近一次模型请求失败：{last_error}。当前使用后备文本。"
    else:
        notice = None
    return ModelStatus(
        connected=True,
        session_state="active",
        key_source=getattr(session, "key_source", "env"),
        calls=calls,
        tokens=tokens,
        token_limit=TOKEN_LIMIT,
        call_limit=CALL_LIMIT,
        warning=tokens >= TOKEN_WARNING,
        exhausted=exhausted,
        notice=notice,
        last_error=last_error,
    )


def _counters(
    state: GameState, client_id: str, stored: Mapping[str, int] | None
) -> tuple[int, int, str | None]:
    """会话计数与存档基线取较大值，并取出最近一次安全错误分类。"""
    calls = _usage_int(stored, "calls")
    tokens = _usage_int(stored, "tokens")
    with _sessions_lock:
        session = _sessions.get((client_id, state.world.core.world_seed))
    if session is None:
        return calls, tokens, None
    with session.lock:
        calls = max(calls, getattr(session.generator, "calls", 0))
        tokens = max(tokens, getattr(session.generator, "tokens", 0))
        last_error = getattr(session.generator, "last_error", None)
    return calls, tokens, last_error


def _usage_int(stored: Mapping[str, int] | None, key: str) -> int:
    if not stored:
        return 0
    value = stored.get(key, 0)
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _apply_usage_baseline(
    generator: DeepSeekTurnGenerator, stored: Mapping[str, int] | None
) -> None:
    """把存档基线并入会话计数，确保预算判断发生在请求之前。"""
    if not stored:
        return
    calls = _usage_int(stored, "calls")
    tokens = _usage_int(stored, "tokens")
    if calls > generator.calls:
        generator.calls = calls
    if tokens > generator.tokens:
        generator.tokens = tokens


def _environment_key() -> str:
    key = os.environ.get("XIANWEN_MODEL_API_KEY", "").strip()
    return "" if key == "YOUR_API_KEY_HERE" else key


def _open_env_session(
    slot: tuple[str, int], usage: Mapping[str, int] | None
) -> _ModelSession | None:
    """服务重启后，续档在有环境变量 Key 时按原槽重建会话。"""
    key = _environment_key()
    if not key:
        return None
    with _sessions_lock:
        existing = _sessions.get(slot)
        if existing is not None:
            return existing
        if len(_sessions) >= _MAX_SESSIONS:
            del _sessions[next(iter(_sessions))]
        generator = DeepSeekTurnGenerator(_client, key)
        _apply_usage_baseline(generator, usage)
        session = _ModelSession(generator, key_source="env")
        _sessions[slot] = session
        _remember_key_locked(slot)
    return session


def _remember_key_locked(slot: tuple[str, int]) -> None:
    """记录提供过 Key 的槽，与会话淘汰解耦；超出上限按插入序淘汰。"""
    _key_set[slot] = None
    while len(_key_set) > _KEY_SET_LIMIT:
        _key_set.pop(next(iter(_key_set)))
