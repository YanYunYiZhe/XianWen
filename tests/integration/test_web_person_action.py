"""人物行动的 HTTP 接口测试：提交、版本冲突、重复交谈与年度回合衔接。"""

import html
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from xianwen.main import app
from xianwen.web.plugins import PLUGIN_ROOT_ENV

FIXTURE_ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "plugins"


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(FIXTURE_ROOT))
    return TestClient(app)


def _hidden(page: str, name: str) -> str:
    match = re.search(rf'name="{name}" value="([^"]*)"', page, re.S)
    assert match is not None, f"页面缺少 {name} 隐藏字段"
    return html.unescape(match.group(1))


def _panel(client: TestClient) -> str:
    start = client.post("/game/start").text
    response = client.post(
        "/game/panel",
        data={
            "save": _hidden(start, "save"),
            "plugin_id": "alan-example",
            "panel_id": "people",
        },
    )
    assert response.status_code == 200
    return response.text


def _version(page: str) -> int:
    match = re.search(r"第 (\d+) 版", page)
    assert match is not None
    return int(match.group(1))


def _payload(page: str, version: int | None = None, target: str = "alan-example.alan"):
    return {
        "save": _hidden(page, "save"),
        "request": {
            "plugin_id": "alan-example",
            "panel_id": "people",
            "action_id": "talk",
            "target_id": target,
            "expected_version": _version(page) if version is None else version,
        },
    }


def test_talk_updates_affinity_and_returns_new_save(client: TestClient) -> None:
    page = _panel(client)
    before = _version(page)

    response = client.post("/game/plugins/actions", json=_payload(page))

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert "好感" in data["message"]
    assert data["state_version"] == before + 1
    assert data["prepared_version"] is not None
    assert data["summary"]["year"] == 1
    assert data["summary"]["cultivation"] == 0
    assert data["summary"]["location_name"] == "青石村口"
    assert data["summary"]["realm"]

    item = data["view"]["items"][0]
    assert item["id"] == "alan-example.alan"
    assert item["values"][0]["value"] == 3
    assert item["values"][0]["maximum"] == 5
    assert item["values"][0]["percent"] == 60
    assert item["buttons"][0]["label"] == "交谈"
    assert item["buttons"][0]["enabled"] is False
    assert "本年已交谈" in item["buttons"][0]["reason"]

    document = json.loads(data["save"])
    entry = document["plugin_state"]["alan-example"]
    assert entry["character_state"]["alan-example.alan"]["affinity"] == 3
    assert entry["character_state"]["alan-example.alan"]["talked_year"] == 1


def test_talk_twice_in_same_year_is_rejected(client: TestClient) -> None:
    first = client.post("/game/plugins/actions", json=_payload(_panel(client))).json()
    assert first["ok"] is True

    response = client.post(
        "/game/plugins/actions",
        json={
            "save": first["save"],
            "request": {
                "plugin_id": "alan-example",
                "panel_id": "people",
                "action_id": "talk",
                "target_id": "alan-example.alan",
                "expected_version": first["state_version"],
            },
        },
    )

    assert response.status_code == 409
    assert response.json()["code"] == "condition_not_met"
    assert "本年已交谈" in response.json()["message"]


def test_replaying_old_save_does_not_stack_affinity(client: TestClient) -> None:
    page = _panel(client)
    payload = _payload(page)
    first = client.post("/game/plugins/actions", json=payload).json()
    assert first["ok"] is True

    replay = client.post("/game/plugins/actions", json=payload)

    # 无服务端会话时，重放旧存档只是重算同一快照，好感不会累加成 4。
    assert replay.status_code == 200
    document = json.loads(replay.json()["save"])
    affinity = document["plugin_state"]["alan-example"]["character_state"][
        "alan-example.alan"
    ]["affinity"]
    assert affinity == 3


def test_unknown_target_returns_404(client: TestClient) -> None:
    payload = _payload(_panel(client), target="nobody")

    response = client.post("/game/plugins/actions", json=payload)

    assert response.status_code == 404
    assert response.json()["code"] == "invalid_target"


def test_stale_version_returns_409(client: TestClient) -> None:
    page = _panel(client)

    response = client.post(
        "/game/plugins/actions", json=_payload(page, version=_version(page) + 3)
    )

    assert response.status_code == 409
    assert response.json()["code"] == "stale_version"


def test_unavailable_plugin_returns_404(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    payload = _payload(_panel(client))

    # 存档里的插件不在当前插件目录，按不可用处理。
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(tmp_path))
    response = client.post("/game/plugins/actions", json=payload)

    assert response.status_code == 404
    assert response.json()["code"] == "plugin_unavailable"


def test_core_commit_rejection_returns_503(client: TestClient) -> None:
    payload = _payload(_panel(client))
    document = json.loads(payload["save"])
    document["game"]["fields"]["pending"]["fields"]["prepared_version"] += 1
    payload["save"] = json.dumps(document)

    response = client.post("/game/plugins/actions", json=payload)

    assert response.status_code == 503
    assert response.json()["code"] == "action_failed"


def test_missing_fields_return_400(client: TestClient) -> None:
    page = _panel(client)
    payload = _payload(page)
    payload["request"].pop("panel_id")

    response = client.post("/game/plugins/actions", json=payload)

    assert response.status_code == 400
    assert response.json()["code"] == "invalid_request"


def test_annual_choice_still_submits_after_talk(client: TestClient) -> None:
    start = client.post("/game/start").text
    panel = client.post(
        "/game/panel",
        data={
            "save": _hidden(start, "save"),
            "plugin_id": "alan-example",
            "panel_id": "people",
        },
    ).text
    talk = client.post("/game/plugins/actions", json=_payload(panel)).json()
    assert talk["ok"] is True

    event_id = _hidden(start, "event_id")
    choice_id = re.search(r'name="choice_id" value="([^"]+)"', start).group(1)
    response = client.post(
        "/game/choice",
        data={
            "save": talk["save"],
            "event_id": event_id,
            "choice_id": html.unescape(choice_id),
            "expected_version": str(talk["prepared_version"]),
        },
    )

    assert response.status_code == 200
    assert "本年结算" in response.text
