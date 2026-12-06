"""新版 Web 闭环集成测试。

覆盖：开始页、正式回合流程、非法输入、存档往返与安全字段。
测试不调用真实模型服务，也不允许网络连接。
"""

import html
import json
import re
import socket
from dataclasses import asdict
from pathlib import Path
from threading import Event, Lock, Thread
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from xianwen.ai.deepseek import DeepSeekTurnGenerator
from xianwen.ai.mock import MockTurnGenerator
from xianwen.core import (
    BASE_SEEDS,
    make_turn_rng,
    prepare_turn,
    start_new_game,
    submit_choice,
)
from xianwen.web import model
from xianwen.web.plugins import PLUGIN_ROOT_ENV
from xianwen.web.save import (
    SaveFormatError,
    dump_save,
    load_save,
    load_save_document,
)

_PLUGIN_FIXTURE_ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "plugins"

_HIDDEN_FIELD = r'name="{name}"\s+value="([^"]+)"'


def _hidden(page: str, name: str) -> str:
    match = re.search(_HIDDEN_FIELD.format(name=name), page, re.S)
    assert match is not None, f"页面缺少隐藏字段 {name}"
    return html.unescape(match.group(1))


def _choices(page: str) -> list[str]:
    return re.findall(r'name="choice_id" value="([^"]+)"', page)


def _choose(client: TestClient, page: str) -> httpx.Response:
    """选择页面上第一个合法选项。"""
    choice_ids = _choices(page)
    assert choice_ids, "页面没有可选项"
    return client.post(
        "/game/choice",
        data={
            "save": _hidden(page, "save"),
            "event_id": _hidden(page, "event_id"),
            "expected_version": _hidden(page, "expected_version"),
            "choice_id": choice_ids[0],
        },
    )


def _next_turn(client: TestClient, page: str) -> httpx.Response:
    return client.post("/game/next", data={"save": _hidden(page, "save")})


def _start_state():
    state = start_new_game(world_seed=7)
    return prepare_turn(state, make_turn_rng(state))


def test_index_page_has_start_button(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "开始游戏" in response.text


def test_start_game_shows_first_turn(client: TestClient) -> None:
    response = client.post("/game/start")
    assert response.status_code == 200
    assert "第 1 年" in response.text
    assert "修为 0" in response.text
    assert "此刻，你作何选择" in response.text
    assert len(_choices(response.text)) >= 2


def test_choice_shows_result_then_next_turn(client: TestClient) -> None:
    page = client.post("/game/start").text
    result = _choose(client, page)
    assert result.status_code == 200
    assert "本年结算" in result.text
    assert "进入第 2 年" in result.text

    next_page = _next_turn(client, result.text)
    assert next_page.status_code == 200
    assert "第 2 年" in next_page.text
    assert "此刻，你作何选择" in next_page.text


def test_turn_runs_without_key_or_network(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("XIANWEN_MODEL_API_KEY", raising=False)
    connection_attempts: list[object] = []

    def reject_connection(_socket: socket.socket, address: object) -> int:
        connection_attempts.append(address)
        raise OSError("Network connections are disabled during this test")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)
    monkeypatch.setattr(socket.socket, "connect_ex", reject_connection)

    page = client.post("/game/start").text
    response = _choose(client, page)
    assert response.status_code == 200
    assert not connection_attempts


@pytest.mark.parametrize(
    ("used_tokens", "expected_calls"),
    [(1_000, 2), (60_000, 1)],
    ids=["budget-remaining", "budget-exhausted"],
)
def test_web_model_restores_generated_content_and_keeps_budget(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    used_tokens: int,
    expected_calls: int,
) -> None:
    calls = 0
    mock = MockTurnGenerator()

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.headers["Authorization"] == "Bearer synthetic-key"
        messages = json.loads(request.content)["messages"]
        candidate = json.loads(messages[-1]["content"])["candidates"][0]
        content = {
            "seed_id": candidate["seed_id"],
            "scene_text": f"【模拟扩写】{candidate['scene_text']}",
            "choices": candidate["choices"],
        }
        if calls == 1:
            seed = next(seed for seed in BASE_SEEDS if seed.id == candidate["seed_id"])
            draft = mock.generate_content(seed)
            assert draft is not None
            content["content_draft"] = asdict(draft)
        return httpx.Response(
            200,
            json={
                "usage": {"total_tokens": used_tokens},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(content)},
                    }
                ],
            },
        )

    monkeypatch.setenv("XIANWEN_MODEL_API_KEY", "synthetic-key")
    monkeypatch.setattr(model, "_sessions", {})
    with httpx.Client(transport=httpx.MockTransport(respond)) as model_client:
        monkeypatch.setattr(model, "_client", model_client)
        opened = client.post("/game/start", data={"plugin_choice": "1"})
        assert opened.status_code == 200
        assert "【模拟扩写】" in opened.text
        save = _hidden(opened.text, "save")
        assert "synthetic-key" not in save
        generated = load_save(save).world.dynamic.generated_content
        assert len(generated.events) == 1

        resumed = client.post("/game/resume", data={"save": save})
        assert resumed.status_code == 200
        assert load_save(_hidden(resumed.text, "save")) == load_save(save)
        assert calls == 1
        settled = _choose(client, resumed.text)
        assert settled.status_code == 200
        next_page = _next_turn(client, settled.text)
        assert next_page.status_code == 200
        assert ("【模拟扩写】" in next_page.text) == (expected_calls == 2)
        assert load_save(
            _hidden(next_page.text, "save")
        ).world.dynamic.generated_content == (generated)
        assert calls == expected_calls


def test_locked_turn_is_not_redrawn(client: TestClient) -> None:
    page = client.post("/game/start").text
    event_id = _hidden(page, "event_id")

    again = _next_turn(client, page)
    assert again.status_code == 200
    assert _hidden(again.text, "event_id") == event_id
    assert "此刻，你作何选择" in again.text


def test_invalid_choice_returns_error(client: TestClient) -> None:
    page = client.post("/game/start").text
    response = client.post(
        "/game/choice",
        data={
            "save": _hidden(page, "save"),
            "event_id": _hidden(page, "event_id"),
            "expected_version": _hidden(page, "expected_version"),
            "choice_id": "no.such.choice",
        },
    )
    assert response.status_code == 400
    assert "无效" in response.text


def test_broken_save_returns_error(client: TestClient) -> None:
    response = client.post(
        "/game/choice",
        data={
            "save": "{not json}",
            "event_id": "base.morning_training",
            "expected_version": "1",
            "choice_id": "cultivate",
        },
    )
    assert response.status_code == 400
    assert "存档" in response.text


def test_save_round_trip_and_fields() -> None:
    state = _start_state()
    assert load_save(dump_save(state)) == state

    payload = json.loads(dump_save(state))
    assert payload["schema_version"] == 3
    assert set(payload) == {
        "schema_version",
        "game",
        "plugin_state",
        "plugin_versions",
        "usage",
    }
    assert "api_key" not in dump_save(state).lower()


def test_save_rejects_api_key_field() -> None:
    payload = json.loads(dump_save(_start_state()))
    payload["api_key"] = "sk-test"
    with pytest.raises(SaveFormatError):
        load_save(json.dumps(payload))


def test_save_rejects_unknown_type_and_version() -> None:
    payload = json.loads(dump_save(_start_state()))
    payload["game"]["type"] = "os.system"
    with pytest.raises(SaveFormatError):
        load_save(json.dumps(payload))

    payload = json.loads(dump_save(_start_state()))
    payload["schema_version"] = 1
    with pytest.raises(SaveFormatError):
        load_save(json.dumps(payload))

    # 旧扁平 plugin_state 同样是 v2，升版后统一拒绝，不做静默迁移。
    payload = json.loads(dump_save(_start_state()))
    payload["schema_version"] = 2
    with pytest.raises(SaveFormatError, match="不支持的存档版本"):
        load_save(json.dumps(payload))


def test_ten_turns_reach_ending(client: TestClient) -> None:
    page = client.post("/game/start").text
    for _ in range(10):
        response = _choose(client, page)
        assert response.status_code == 200
        if "结局" not in response.text:
            response = _next_turn(client, response.text)
            assert response.status_code == 200
        page = response.text

    assert "结局" in page
    assert "重新体验" in page


def _save_payload(client: TestClient) -> dict:
    page = client.post("/game/start").text
    return json.loads(_hidden(page, "save"))


def test_save_rejects_wrong_field_type(client: TestClient) -> None:
    payload = _save_payload(client)
    payload["schema_version"] = "3"
    response = client.post("/game/next", data={"save": json.dumps(payload)})
    assert response.status_code == 400
    assert "存档" in response.text


def test_save_rejects_nested_credential(client: TestClient) -> None:
    payload = _save_payload(client)
    payload["plugin_state"] = {"demo": {"nested": {"Api-Key": "sk-test"}}}
    response = client.post("/game/next", data={"save": json.dumps(payload)})
    assert response.status_code == 400


def test_save_rejects_credential_in_usage(client: TestClient) -> None:
    payload = _save_payload(client)
    payload["usage"] = {"api_key": 1}
    response = client.post("/game/next", data={"save": json.dumps(payload)})
    assert response.status_code == 400


def test_save_allows_token_counter_but_rejects_secret() -> None:
    payload = json.loads(dump_save(_start_state()))
    payload["usage"] = {"tokens": 128}
    assert load_save_document(json.dumps(payload)).usage == {"tokens": 128}

    payload["usage"] = {"tokens": "sk-secret"}
    with pytest.raises(SaveFormatError):
        load_save_document(json.dumps(payload))


def test_save_rejects_broken_node_structure(client: TestClient) -> None:
    payload = _save_payload(client)
    core = payload["game"]["fields"]["world"]["fields"]["core"]
    core["fields"]["state_version"] = "0"
    response = client.post("/game/next", data={"save": json.dumps(payload)})
    assert response.status_code == 400


def test_save_rejects_missing_player_node(client: TestClient) -> None:
    payload = _save_payload(client)
    payload["game"]["fields"]["player"] = None
    response = client.post("/game/next", data={"save": json.dumps(payload)})
    assert response.status_code == 400


def test_static_save_script_is_served(client: TestClient) -> None:
    response = client.get("/static/app.js")
    assert response.status_code == 200
    assert "xianwen.save" in response.text


def test_index_exposes_resume_entry(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert 'action="/game/resume"' in response.text
    assert 'id="resume-button"' in response.text
    assert "/static/app.js" in response.text


def test_turn_pages_persist_save(client: TestClient) -> None:
    page = client.post("/game/start").text
    assert 'id="save-data"' in page
    assert "/static/app.js" in page

    result = _choose(client, page).text
    assert 'id="save-data"' in result


def test_resume_restores_locked_turn(client: TestClient) -> None:
    page = client.post("/game/start").text
    event_id = _hidden(page, "event_id")

    resumed = client.post("/game/resume", data={"save": _hidden(page, "save")})
    assert resumed.status_code == 200
    assert _hidden(resumed.text, "event_id") == event_id


def test_resume_after_result_prepares_next_turn(client: TestClient) -> None:
    page = client.post("/game/start").text
    result = _choose(client, page).text
    assert "本年结算" in result

    resumed = client.post("/game/resume", data={"save": _hidden(result, "save")})
    assert resumed.status_code == 200
    assert "第 2 年" in resumed.text
    assert "此刻，你作何选择" in resumed.text


def test_resume_ended_save_shows_ending(client: TestClient) -> None:
    state = _start_state()
    while not state.ended:
        pending = state.pending
        assert pending is not None
        choice_id = pending.choices[0].choice_id
        state = submit_choice(
            state,
            pending.seed_id,
            choice_id,
            pending.prepared_version,
        ).state
        if not state.ended:
            state = prepare_turn(state, make_turn_rng(state))

    resumed = client.post("/game/resume", data={"save": dump_save(state)})
    assert resumed.status_code == 200
    assert "结局" in resumed.text
    assert 'data-clear-save="1"' in resumed.text


def test_game_page_has_top_nav(client: TestClient) -> None:
    page = client.post("/game/start").text
    assert "首页" in page
    assert "游历" not in page
    assert 'id="chronicle-open"' in page
    assert 'id="chronicle-dialog"' in page
    assert "设置" in page


def test_start_page_forces_save_write(client: TestClient) -> None:
    page = client.post("/game/start").text

    assert 'data-force-write="1"' in page


def test_resume_page_keeps_save_write_guard(client: TestClient) -> None:
    page = client.post("/game/start").text
    resumed = client.post("/game/resume", data={"save": _hidden(page, "save")}).text

    assert 'data-force-write="1"' not in resumed


def test_game_page_shows_seen_sections(client: TestClient) -> None:
    page = client.post("/game/start").text

    assert "足迹" in page
    assert "青石村口" in page
    assert "已见人物" in page
    assert "尚未遇见他人" in page

    result = _choose(client, page).text
    assert "足迹" in result
    assert "已见人物" in result


def test_seen_characters_prefers_registered_name() -> None:
    from dataclasses import replace

    from xianwen.core import CharacterRecord, start_new_game
    from xianwen.plugins import SeedPluginRegistry
    from xianwen.web.routes import _seen_characters

    state = start_new_game()
    dynamic = replace(
        state.world.dynamic,
        characters=(CharacterRecord(id="base.ferryman", name="渡口老张"),),
    )
    state = replace(state, world=replace(state.world, dynamic=dynamic))

    assert _seen_characters(state, SeedPluginRegistry()) == ()
    from xianwen.core import ChronicleEntry

    state = replace(
        state,
        chronicle=(
            ChronicleEntry(
                id="seen",
                turn=1,
                year=1,
                event_id="base.talk",
                choice_id="talk",
                location_id=state.player.location_id,
                involved_character_ids=("base.ferryman",),
                summary="交谈。",
                applied_effects=(),
                summary_source="fallback",
            ),
        ),
    )
    assert _seen_characters(state, SeedPluginRegistry()) == ("渡口老张",)


def test_chronicle_lists_choice_and_year_filter(client: TestClient) -> None:
    page = client.post("/game/start").text
    assert "这一年尚未写下任何一笔" in page

    result = _choose(client, page).text
    assert "修行事件簿" in result
    assert "第 1 年 · 回合 1" in result
    assert 'data-year="1"' in result
    assert 'id="chronicle-year"' in result


def test_resume_preserves_locked_plugin_list(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(_PLUGIN_FIXTURE_ROOT))
    page = client.post("/game/start").text
    save = _hidden(page, "save")

    # 插件目录消失后继续游戏：名单与条目由存档决定，不被空注册表清掉。
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(tmp_path))
    resumed = client.post("/game/resume", data={"save": save})
    assert resumed.status_code == 200
    payload = json.loads(_hidden(resumed.text, "save"))
    assert set(payload["plugin_state"]) == {"alan-example"}


def test_resume_does_not_refill_empty_plugin_list(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(tmp_path))
    page = client.post("/game/start").text
    save = _hidden(page, "save")
    assert json.loads(save)["plugin_state"] == {}

    # 之后安装插件并继续游戏，空名单也不能被当前注册表重新填入。
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(_PLUGIN_FIXTURE_ROOT))
    resumed = client.post("/game/resume", data={"save": save})
    assert resumed.status_code == 200
    payload = json.loads(_hidden(resumed.text, "save"))
    assert payload["plugin_state"] == {}


def test_result_displays_actual_cultivation_change(client: TestClient) -> None:
    seed = next(seed for seed in BASE_SEEDS if seed.id == "base.morning_training")
    state = prepare_turn(
        start_new_game(), make_turn_rng(start_new_game()), seeds=(seed,)
    )
    assert state.pending is not None
    pending = state.pending
    expected = (
        submit_choice(
            state,
            pending.seed_id,
            pending.choices[0].choice_id,
            pending.prepared_version,
        ).state.player.cultivation
        - state.player.cultivation
    )
    assert expected > 0
    response = client.post(
        "/game/choice",
        data={
            "save": dump_save(state),
            "event_id": pending.seed_id,
            "choice_id": pending.choices[0].choice_id,
            "expected_version": pending.prepared_version,
        },
    )
    assert response.status_code == 200
    shown = f"+{expected}" if expected > 0 else str(expected)
    assert f"本年修为：{shown}" in response.text


def test_ending_memories_do_not_invent_rewards() -> None:
    from xianwen.web.routes import _journey_memories

    assert not any(
        "奖励" in text or "亲历" in text for text in _journey_memories(start_new_game())
    )


@pytest.mark.parametrize("mode", ["success", "unauthorized", "timeout", "invalid"])
def test_model_status_is_visible_without_leaking_key(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    secret = "test-secret-not-for-display"
    monkeypatch.setenv("XIANWEN_MODEL_API_KEY", secret)
    monkeypatch.setattr(model, "_sessions", {})

    def respond(request: httpx.Request) -> httpx.Response:
        if mode == "timeout":
            raise httpx.ReadTimeout(secret)
        if mode == "unauthorized":
            return httpx.Response(401, text=secret)
        candidate = json.loads(json.loads(request.content)["messages"][1]["content"])[
            "candidates"
        ][0]
        payload = (
            {
                "seed_id": candidate["seed_id"],
                "scene_text": "清风拂过山门。",
                "choices": candidate["choices"],
            }
            if mode == "success"
            else {}
        )
        return httpx.Response(
            200,
            json={
                "usage": {"total_tokens": 128},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(payload)},
                    }
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        monkeypatch.setattr(model, "_client", transport)
        response = client.post("/game/start", data={"plugin_choice": "1"})
    assert response.status_code == 200
    assert secret not in response.text
    if mode == "success":
        assert "叙事来源：DeepSeek" in response.text
        assert "本回合未返回内容提案" in response.text
    else:
        assert "叙事来源：后备文本" in response.text
        assert {
            "unauthorized": "HTTP 401",
            "timeout": "模型请求超时",
            "invalid": "模型输出格式或内容校验未通过",
        }[mode] in response.text
    assert "本局已登记生成内容" in response.text


def _start_with_mock_model(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    client_id: str,
    *,
    tokens: int = 128,
) -> str:
    """带模型会话开新局，返回页面隐藏存档。"""
    monkeypatch.setenv("XIANWEN_MODEL_API_KEY", "synthetic-key")
    monkeypatch.setattr(model, "_sessions", {})
    monkeypatch.setattr(model, "_key_set", {})

    def respond(request: httpx.Request) -> httpx.Response:
        candidate = json.loads(json.loads(request.content)["messages"][1]["content"])[
            "candidates"
        ][0]
        content = {
            "seed_id": candidate["seed_id"],
            "scene_text": "清风拂过山门。",
            "choices": candidate["choices"],
        }
        return httpx.Response(
            200,
            json={
                "usage": {"total_tokens": tokens},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(content)},
                    }
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        monkeypatch.setattr(model, "_client", transport)
        response = client.post(
            "/game/start",
            data={"plugin_choice": "1", "client_id": client_id},
        )
    assert response.status_code == 200
    return _hidden(response.text, "save")


def test_model_status_reports_active_usage(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client_id = str(uuid4())
    save = _start_with_mock_model(client, monkeypatch, client_id)
    assert json.loads(save)["usage"] == {"calls": 1, "tokens": 128}

    response = client.post(
        "/game/model/status",
        data={"save": save, "client_id": client_id},
    )
    assert response.status_code == 200
    status = response.json()["status"]
    assert status["connected"] is True
    assert status["session_state"] == "active"
    assert status["key_source"] == "env"
    assert status["calls"] == 1
    assert status["tokens"] == 128
    assert status["exhausted"] is False
    assert "synthetic-key" not in response.text


def test_model_status_requires_valid_client_id(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(model, "_sessions", {})
    save = dump_save(_start_state())

    missing = client.post("/game/model/status", data={"save": save})
    assert missing.status_code == 400
    assert missing.json()["code"] == "invalid_request"

    invalid = client.post(
        "/game/model/status",
        data={"save": save, "client_id": "not-a-uuid"},
    )
    assert invalid.status_code == 400
    assert invalid.json()["code"] == "invalid_request"


def test_model_status_rejects_broken_save(client: TestClient) -> None:
    response = client.post(
        "/game/model/status",
        data={"save": "{not json}", "client_id": str(uuid4())},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_save"


def test_model_status_expired_after_session_loss(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client_id = str(uuid4())
    save = _start_with_mock_model(client, monkeypatch, client_id)
    monkeypatch.setattr(model, "_sessions", {})

    response = client.post(
        "/game/model/status",
        data={"save": save, "client_id": client_id},
    )
    status = response.json()["status"]
    assert status["connected"] is False
    assert status["session_state"] == "expired"
    assert "会话已失效" in status["notice"]


def test_model_status_absent_without_session_or_usage(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(model, "_sessions", {})
    monkeypatch.setattr(model, "_key_set", {})
    response = client.post(
        "/game/model/status",
        data={"save": dump_save(_start_state()), "client_id": str(uuid4())},
    )
    status = response.json()["status"]
    assert status["connected"] is False
    assert status["session_state"] == "absent"
    assert status["calls"] == 0


def test_model_status_isolated_by_client_id(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = str(uuid4())
    save = _start_with_mock_model(client, monkeypatch, owner)

    response = client.post(
        "/game/model/status",
        data={"save": save, "client_id": str(uuid4())},
    )
    status = response.json()["status"]
    assert status["connected"] is False
    assert status["session_state"] == "expired"
    assert status["calls"] == 1


def test_index_and_game_expose_password_key_inputs(client: TestClient) -> None:
    page = client.get("/")
    assert 'name="api_key"' in page.text
    assert 'type="password"' in page.text
    assert 'autocomplete="new-password"' in page.text

    game = client.post("/game/start")
    assert game.status_code == 200
    assert 'id="model-key-form"' in game.text
    assert 'id="model-api-key"' in game.text


def test_model_key_creates_session_without_leaking_key(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(model, "_sessions", {})
    monkeypatch.setattr(model, "_key_set", {})
    client_id = str(uuid4())
    save = dump_save(start_new_game(world_seed=12))

    response = client.post(
        "/game/model/key",
        data={"save": save, "client_id": client_id, "api_key": "sk-input"},
    )
    assert response.status_code == 200
    status = response.json()["status"]
    assert status["connected"] is True
    assert status["session_state"] == "active"
    assert status["key_source"] == "input"
    assert status["calls"] == 0
    assert status["tokens"] == 0
    assert "sk-input" not in response.text


def test_model_key_preserves_existing_usage(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client_id = str(uuid4())
    state = start_new_game(world_seed=13)
    save = dump_save(state, usage={"calls": 5, "tokens": 20})
    generator = DeepSeekTurnGenerator(model._client, "old-key")
    generator.calls = 2
    generator.tokens = 10
    monkeypatch.setattr(
        model,
        "_sessions",
        {
            (client_id, state.world.core.world_seed): SimpleNamespace(
                generator=generator, lock=Lock()
            )
        },
    )
    monkeypatch.setattr(model, "_key_set", {})

    response = client.post(
        "/game/model/key",
        data={"save": save, "client_id": client_id, "api_key": "new-key"},
    )
    assert response.status_code == 200
    status = response.json()["status"]
    assert status["key_source"] == "input"
    assert status["calls"] == 5
    assert status["tokens"] == 20
    assert "new-key" not in response.text


def test_model_key_counts_in_flight_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """换 Key 时旧会话的在途请求完成后，用量必须计入新会话。"""
    client_id = str(uuid4())
    state = start_new_game(world_seed=22)
    entered = Event()
    release = Event()
    errors: list[BaseException] = []

    def respond(request: httpx.Request) -> httpx.Response:
        entered.set()
        assert release.wait(5)
        candidate = json.loads(json.loads(request.content)["messages"][1]["content"])[
            "candidates"
        ][0]
        content = {
            "seed_id": candidate["seed_id"],
            "scene_text": "并发的山风。",
            "choices": candidate["choices"],
        }
        return httpx.Response(
            200,
            json={
                "usage": {"total_tokens": 64},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(content)},
                    }
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as old_client:
        old = DeepSeekTurnGenerator(old_client, "old-key")
        monkeypatch.setattr(
            model,
            "_sessions",
            {
                (client_id, state.world.core.world_seed): SimpleNamespace(
                    generator=old, lock=Lock()
                )
            },
        )
        monkeypatch.setattr(model, "_key_set", {})

        def run_prepare() -> None:
            try:
                model.prepare_web_turn(state, BASE_SEEDS, client_id)
            except BaseException as exc:  # noqa: BLE001 - 线程异常需要带回主线程
                errors.append(exc)

        preparing = Thread(target=run_prepare)
        preparing.start()
        assert entered.wait(5), "旧会话请求没有进入在途状态"

        replacing = Thread(
            target=model.set_model_key, args=(state, client_id, "new-key")
        )
        replacing.start()
        release.set()
        preparing.join(5)
        replacing.join(5)

    assert not errors
    assert not preparing.is_alive()
    assert not replacing.is_alive()
    status = model.describe_model_status(state, client_id)
    assert status.connected is True
    assert status.key_source == "input"
    assert status.calls == 1
    assert status.tokens == 64


def test_model_key_publishes_before_releasing_session_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """复制用量和发布新会话必须在同一个临界区，避免中间窗口漏计。"""
    client_id = str(uuid4())
    state = start_new_game(world_seed=23)
    slot = (client_id, state.world.core.world_seed)
    observed: list[object] = []

    class ObservedLock:
        def __init__(self) -> None:
            self._lock = Lock()

        def __enter__(self) -> "ObservedLock":
            self._lock.acquire()
            return self

        def __exit__(self, *exc: object) -> None:
            observed.append(model._sessions.get(slot))
            self._lock.release()

    old = DeepSeekTurnGenerator(model._client, "old-key")
    old.calls = 3
    old.tokens = 30
    monkeypatch.setattr(
        model,
        "_sessions",
        {slot: SimpleNamespace(generator=old, lock=ObservedLock())},
    )
    monkeypatch.setattr(model, "_key_set", {})

    model.set_model_key(state, client_id, "new-key", {"calls": 5, "tokens": 20})

    new_session = model._sessions[slot]
    assert observed and observed[0] is new_session
    assert new_session.generator.calls == 5
    assert new_session.generator.tokens == 30


def test_model_key_and_status_validate_request(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(model, "_sessions", {})
    client_id = str(uuid4())
    save = dump_save(start_new_game(world_seed=14))

    missing_client = client.post(
        "/game/model/key", data={"save": save, "api_key": "sk-input"}
    )
    assert missing_client.status_code == 400
    assert missing_client.json()["code"] == "invalid_request"

    missing_save = client.post(
        "/game/model/key", data={"client_id": client_id, "api_key": "sk-input"}
    )
    assert missing_save.status_code == 400
    assert missing_save.json()["code"] == "invalid_request"

    empty_key = client.post(
        "/game/model/key", data={"save": save, "client_id": client_id, "api_key": "  "}
    )
    assert empty_key.status_code == 400
    assert empty_key.json()["code"] == "invalid_request"

    broken_save = client.post(
        "/game/model/key",
        data={"save": "{not json}", "client_id": client_id, "api_key": "sk-input"},
    )
    assert broken_save.status_code == 400
    assert broken_save.json()["code"] == "invalid_save"

    status_missing_save = client.post(
        "/game/model/status", data={"client_id": client_id}
    )
    assert status_missing_save.status_code == 400
    assert status_missing_save.json()["code"] == "invalid_request"


def test_start_uses_input_key_before_environment(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XIANWEN_MODEL_API_KEY", "env-key")
    monkeypatch.setattr(model, "_sessions", {})
    monkeypatch.setattr(model, "_key_set", {})
    seen: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["Authorization"])
        candidate = json.loads(json.loads(request.content)["messages"][1]["content"])[
            "candidates"
        ][0]
        content = {
            "seed_id": candidate["seed_id"],
            "scene_text": "山门初开。",
            "choices": candidate["choices"],
        }
        return httpx.Response(
            200,
            json={
                "usage": {"total_tokens": 64},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(content)},
                    }
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        monkeypatch.setattr(model, "_client", transport)
        response = client.post(
            "/game/start",
            data={
                "plugin_choice": "1",
                "client_id": str(uuid4()),
                "api_key": "input-key",
            },
        )

    assert response.status_code == 200
    assert seen == ["Bearer input-key"]
    assert "input-key" not in response.text
    assert "env-key" not in response.text
    save = _hidden(response.text, "save")
    assert "input-key" not in save


def test_resume_rebuilds_environment_session_after_restart(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XIANWEN_MODEL_API_KEY", "env-key")
    monkeypatch.setattr(model, "_sessions", {})
    monkeypatch.setattr(model, "_key_set", {})
    client_id = str(uuid4())
    save = dump_save(start_new_game(world_seed=21))
    seen: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["Authorization"])
        candidate = json.loads(json.loads(request.content)["messages"][1]["content"])[
            "candidates"
        ][0]
        content = {
            "seed_id": candidate["seed_id"],
            "scene_text": "重启后山门依旧。",
            "choices": candidate["choices"],
        }
        return httpx.Response(
            200,
            json={
                "usage": {"total_tokens": 64},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(content)},
                    }
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        monkeypatch.setattr(model, "_client", transport)
        response = client.post(
            "/game/resume",
            data={"save": save, "client_id": client_id},
        )

    assert response.status_code == 200
    assert seen == ["Bearer env-key"]
    assert json.loads(_hidden(response.text, "save"))["usage"] == {
        "calls": 1,
        "tokens": 64,
    }
    status = client.post(
        "/game/model/status",
        data={"save": _hidden(response.text, "save"), "client_id": client_id},
    ).json()["status"]
    assert status["connected"] is True
    assert status["key_source"] == "env"


def test_start_rejects_long_key_and_keeps_plugin_selection(
    client: TestClient,
) -> None:
    response = client.post(
        "/game/start",
        data={
            "plugin_choice": "1",
            "plugins": "alan-example",
            "api_key": "x" * 4097,
        },
    )
    assert response.status_code == 400
    assert "API Key 过长" in response.text
    assert re.search(r'value="alan-example"[^>]*checked', response.text)
    assert re.search(r'name="api_key"[^>]*value="', response.text) is None


def test_stored_usage_blocks_request_before_budget_check(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """存档用量已达上限时，进程内计数再低也不能发模型请求。"""
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(500)

    state = start_new_game(world_seed=11)
    save = dump_save(state, usage={"calls": 25, "tokens": 60_000})
    with httpx.Client(transport=httpx.MockTransport(respond)) as generator_client:
        generator = DeepSeekTurnGenerator(generator_client, "synthetic-key")
        monkeypatch.setattr(
            model,
            "_sessions",
            {
                ("", state.world.core.world_seed): SimpleNamespace(
                    generator=generator, lock=Lock()
                )
            },
        )
        response = client.post("/game/next", data={"save": save})

    assert response.status_code == 200
    assert requests == []
    assert "叙事来源：后备文本" in response.text
    assert json.loads(_hidden(response.text, "save"))["usage"] == {
        "calls": 25,
        "tokens": 60_000,
    }
