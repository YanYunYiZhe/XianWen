"""地图面板的 Web 闭环：打开、展示地点、前往与封锁。"""

import html
import json
import re
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from xianwen.main import app
from xianwen.web.plugins import PLUGIN_ROOT_ENV
from xianwen.web.save import load_save

_EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
_FIELD = r'name="{name}"\s+value="([^"]*)"'
_EXPECTED = re.compile(r'data-expected="(\d+)"')
_CHOICES = re.compile(r'name="choice_id" value="([^"]+)"')


@pytest.fixture()
def map_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "plugins"
    root.mkdir()
    shutil.copytree(_EXAMPLES / "map-example", root / "map-example")
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(root))
    return root


@pytest.fixture()
def map_client(map_root: Path) -> TestClient:
    with TestClient(app) as client:
        yield client


def _hidden(page: str, name: str = "save") -> str:
    match = re.search(_FIELD.format(name=name), page, re.S)
    assert match is not None, f"页面缺少隐藏字段 {name}"
    return html.unescape(match.group(1))


def _start(client: TestClient) -> str:
    response = client.post(
        "/game/start",
        data={"plugin_choice": "1", "plugins": ["map-example"]},
    )
    assert response.status_code == 200
    return response.text


def _open_map(client: TestClient, save: str) -> str:
    response = client.post(
        "/game/panel",
        data={"save": save, "plugin_id": "map-example", "panel_id": "world_map"},
    )
    assert response.status_code == 200
    return response.text


def _settle_first_turn(client: TestClient, page: str) -> str:
    choice = _CHOICES.search(page)
    assert choice is not None
    response = client.post(
        "/game/choice",
        data={
            "save": _hidden(page),
            "event_id": _hidden(page, "event_id"),
            "expected_version": _hidden(page, "expected_version"),
            "choice_id": choice.group(1),
        },
    )
    assert response.status_code == 200
    return response.text


def test_map_panel_shows_locations_and_blocks_pending_turn(
    map_client: TestClient,
) -> None:
    page = _start(map_client)
    assert 'action="/game/panel"' in page

    map_page = _open_map(map_client, _hidden(page))
    assert "山河舆图" in map_page
    assert "青石村口" in map_page
    assert "落霞古涧" in map_page
    assert "请先完成当前事件" in map_page
    assert 'data-location="base.secret_realm"' in map_page
    assert _EXPECTED.search(map_page) is not None


def test_map_move_updates_location_without_advancing_year(
    map_client: TestClient,
) -> None:
    started = _start(map_client)
    result = _settle_first_turn(map_client, started)
    save = _hidden(result)
    before = load_save(save)
    map_page = _open_map(map_client, save)
    match = _EXPECTED.search(map_page)
    assert match is not None
    expected_version = int(match.group(1))
    assert expected_version == before.world.core.state_version
    assert "请先完成当前事件" not in map_page

    action = map_client.post(
        "/game/plugins/actions",
        json={
            "save": save,
            "request": {
                "plugin_id": "map-example",
                "panel_id": "world_map",
                "action_id": "move",
                "target_id": "base.secret_realm",
                "expected_version": expected_version,
            },
        },
    )
    assert action.status_code == 200
    payload = action.json()
    assert payload["ok"] is True
    assert "青石村口" in payload["message"]
    assert "落霞古涧" in payload["message"]
    assert payload["summary"]["location_name"] == "落霞古涧"
    assert payload["prepared_version"] is None
    updated = load_save(payload["save"])
    assert updated.player.location_id == "base.secret_realm"
    assert updated.world.core.state_version == expected_version + 1
    assert updated.world.core.year == before.world.core.year
    assert updated.world.core.turn == before.world.core.turn

    refreshed = _open_map(map_client, payload["save"])
    assert "落霞古涧" in refreshed
    assert "你在这里。" in refreshed

    stale = map_client.post(
        "/game/plugins/actions",
        json={
            "save": payload["save"],
            "request": {
                "plugin_id": "map-example",
                "panel_id": "world_map",
                "action_id": "move",
                "target_id": "base.village",
                "expected_version": expected_version,
            },
        },
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "stale_version"


def test_map_panel_uses_declared_projection_keys(
    map_root: Path, map_client: TestClient
) -> None:
    ui_path = map_root / "map-example" / "ui.json"
    ui = json.loads(ui_path.read_text(encoding="utf-8"))
    ui["panel"].update(
        {
            "locations_key": "places",
            "current_key": "current_place",
            "blocked_key": "travel_block",
        }
    )
    ui_path.write_text(json.dumps(ui), encoding="utf-8")

    started = _start(map_client)
    map_page = _open_map(map_client, _hidden(started))
    assert "青石村口" in map_page
    assert "落霞古涧" in map_page
    assert "请先完成当前事件" in map_page

    result = _settle_first_turn(map_client, started)
    map_page = _open_map(map_client, _hidden(result))
    match = _EXPECTED.search(map_page)
    assert match is not None
    action = map_client.post(
        "/game/plugins/actions",
        json={
            "save": _hidden(result),
            "request": {
                "plugin_id": "map-example",
                "panel_id": "world_map",
                "action_id": "move",
                "target_id": "base.secret_realm",
                "expected_version": int(match.group(1)),
            },
        },
    )
    assert action.status_code == 200
    view = action.json()["view"]
    assert view["blocked_reason"] == ""
    assert any(place["is_current"] for place in view["locations"])
    assert all("id" in place and "can_move_to" in place for place in view["locations"])


def test_map_move_rejects_invalid_expected_version(map_client: TestClient) -> None:
    started = _start(map_client)
    result = _settle_first_turn(map_client, started)
    response = map_client.post(
        "/game/plugins/actions",
        json={
            "save": _hidden(result),
            "request": {
                "plugin_id": "map-example",
                "panel_id": "world_map",
                "action_id": "move",
                "target_id": "base.secret_realm",
                "expected_version": 0,
            },
        },
    )
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_request"
