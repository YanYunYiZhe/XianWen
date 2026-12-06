"""Web 接入人物插件的集成测试：入口、面板查询与失败关闭。"""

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


def _start(client: TestClient) -> str:
    response = client.post("/game/start")
    assert response.status_code == 200
    return response.text


def _open_panel(client: TestClient, page: str, plugin_id: str, panel_id: str):
    return client.post(
        "/game/panel",
        data={
            "save": _hidden(page, "save"),
            "plugin_id": plugin_id,
            "panel_id": panel_id,
        },
    )


def test_navigation_shows_person_entry(client: TestClient) -> None:
    page = _start(client)

    assert 'action="/game/panel"' in page
    assert "人物系统" in page
    assert 'name="plugin_id" value="alan-example"' in page


def test_panel_page_renders_character_and_meter(client: TestClient) -> None:
    response = _open_panel(client, _start(client), "alan-example", "people")

    assert response.status_code == 200
    assert "阿岚" in response.text
    assert "青石村口的采药人" in response.text
    assert "2 / 5" in response.text
    assert 'style="width: 40%"' in response.text
    assert "交谈" in response.text


def test_panel_query_is_read_only(client: TestClient) -> None:
    first = _open_panel(client, _start(client), "alan-example", "people")
    assert first.status_code == 200

    second = _open_panel(client, first.text, "alan-example", "people")
    assert second.status_code == 200

    versions = re.findall(r"第 (\d+) 版", first.text)
    assert versions == re.findall(r"第 (\d+) 版", second.text)


def test_unknown_plugin_is_unavailable(client: TestClient) -> None:
    response = _open_panel(client, _start(client), "nobody", "people")

    assert response.status_code == 404
    assert "本局未启用该插件" in response.text
    assert "回到当前回合" in response.text


def test_disabled_plugin_keeps_not_enabled_reason(client: TestClient) -> None:
    page = client.post("/game/start", data={"plugin_choice": "1"}).text
    panel = _open_panel(client, page, "alan-example", "people")

    assert panel.status_code == 404
    assert "本局未启用该插件" in panel.text

    action = client.post(
        "/game/plugins/actions",
        json={
            "save": _hidden(page, "save"),
            "request": {
                "plugin_id": "alan-example",
                "panel_id": "people",
                "action_id": "talk",
                "target_id": "alan",
                "expected_version": 0,
            },
        },
    )
    assert action.status_code == 404
    assert action.json()["reason"] == "not_enabled"


def test_unknown_panel_returns_404(client: TestClient) -> None:
    response = _open_panel(client, _start(client), "alan-example", "missing")

    assert response.status_code == 404
    assert "没有找到此人物面板" in response.text


def test_broken_save_returns_400(client: TestClient) -> None:
    response = client.post(
        "/game/panel",
        data={"save": "{", "plugin_id": "alan-example", "panel_id": "people"},
    )

    assert response.status_code == 400
    assert "存档格式无效" in response.text


def test_save_writes_nested_plugin_state(client: TestClient) -> None:
    document = json.loads(_hidden(_start(client), "save"))

    entry = document["plugin_state"]["alan-example"]
    assert entry["version"] == "0.1.0"
    assert entry["api_version"] == "2"
    assert entry["state_schema"] == 1
    assert entry["character_state"] == {}
    assert document["plugin_versions"] == {"alan-example": "0.1.0"}


def test_restore_recovers_plugin_progress(client: TestClient) -> None:
    document = json.loads(_hidden(_start(client), "save"))
    document["plugin_state"]["alan-example"]["character_state"] = {
        "alan-example.alan": {"affinity": 3, "talked_year": 1}
    }

    resumed = client.post("/game/resume", data={"save": json.dumps(document)})
    assert resumed.status_code == 200

    panel = _open_panel(client, resumed.text, "alan-example", "people")
    assert panel.status_code == 200
    assert "3 / 5" in panel.text
    assert "本年已交谈" in panel.text


def test_invalid_nested_plugin_state_returns_400(client: TestClient) -> None:
    document = json.loads(_hidden(_start(client), "save"))
    document["plugin_state"]["alan-example"]["state_schema"] = "1"

    response = client.post(
        "/game/panel",
        data={
            "save": json.dumps(document),
            "plugin_id": "alan-example",
            "panel_id": "people",
        },
    )

    assert response.status_code == 400
    assert "存档格式无效" in response.text
