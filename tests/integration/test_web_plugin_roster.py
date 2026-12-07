"""本局插件名单、读档兼容校验与通用人物入口。"""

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

FIXTURE_ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "plugins"
EXTRA_ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "extra-plugins"

_SAVE_FIELD = re.compile(r'name="save" value="([^"]*)"', re.S)
_SAVE_HOLDER = re.compile(r'id="save-data"[^>]*value="([^"]*)"', re.S)
_EXPECTED_VERSION = re.compile(r'data-expected="(\d+)"')


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(FIXTURE_ROOT))
    return TestClient(app)


def _hidden(page: str) -> str:
    match = _SAVE_FIELD.search(page) or _SAVE_HOLDER.search(page)
    assert match is not None, "页面缺少存档隐藏字段"
    return html.unescape(match.group(1))


def _document(page: str) -> dict:
    return json.loads(_hidden(page))


def _start(client: TestClient, *plugin_ids: str, choose: bool = True) -> str:
    data: dict[str, object] = {"plugin_choice": "1"} if choose else {}
    if plugin_ids:
        data["plugins"] = list(plugin_ids)
    response = client.post("/game/start", data=data)
    assert response.status_code == 200
    return response.text


def test_game_page_has_single_person_panel_entry(client: TestClient) -> None:
    page = _start(client, "alan-example")

    assert "查看人物志" not in page
    assert page.count('action="/game/panel"') == 1


def test_seen_characters_include_plugin_after_talk(client: TestClient) -> None:
    page = _start(client, "alan-example")

    action = client.post(
        "/game/plugins/actions",
        json={
            "save": _hidden(page),
            "request": {
                "plugin_id": "alan-example",
                "panel_id": "people",
                "action_id": "talk",
                "target_id": "alan-example.alan",
                "expected_version": load_save(_hidden(page)).world.core.state_version,
            },
        },
    )
    assert action.status_code == 200

    resumed = client.post("/game/resume", data={"save": action.json()["save"]})

    assert resumed.status_code == 200
    assert "已见人物" in resumed.text
    assert "阿岚" in resumed.text


def test_seen_characters_use_chronicle_and_deep_progress_keys(
    client: TestClient,
) -> None:
    from dataclasses import replace

    from xianwen.core import PluginStateRecord, start_new_game
    from xianwen.core.state.chronicle import ChronicleEntry
    from xianwen.web.plugins import load_registry
    from xianwen.web.routes import _seen_characters

    registry = load_registry()
    entry = ChronicleEntry(
        id="chronicle.1",
        turn=1,
        year=1,
        event_id="base.morning_training",
        choice_id="practice",
        location_id="base.village",
        involved_character_ids=("alan-example.alan",),
        summary="",
        applied_effects=(),
        summary_source="fallback",
    )
    state = start_new_game()
    dynamic = replace(
        state.world.dynamic,
        plugin_states=(
            PluginStateRecord(
                plugin_id="alan-example",
                key="alan-example.alan.quest.status",
                value="accepted",
            ),
        ),
    )
    state = replace(
        state, chronicle=(entry,), world=replace(state.world, dynamic=dynamic)
    )

    assert _seen_characters(state, registry) == ("阿岚",)


def test_start_page_lists_installed_plugins(client: TestClient) -> None:
    page = client.get("/").text

    assert 'name="plugin_choice"' in page
    assert 'value="alan-example"' in page
    assert "山间人情" in page


def test_start_with_selected_plugins_writes_only_that_list(
    client: TestClient,
) -> None:
    page = _start(client, "alan-example")

    assert set(_document(page)["plugin_state"]) == {"alan-example"}
    assert "人物系统" in page


def test_start_without_plugins_writes_empty_list(client: TestClient) -> None:
    page = _start(client)

    assert _document(page)["plugin_state"] == {}
    assert "人物系统" not in page


def test_resume_uses_saved_list_instead_of_installed_plugins(
    client: TestClient,
) -> None:
    page = _start(client)

    resumed = client.post("/game/resume", data={"save": _hidden(page)})

    assert resumed.status_code == 200
    assert "人物系统" not in resumed.text
    assert _document(resumed.text)["plugin_state"] == {}


def test_incompatible_schema_hides_entry_and_keeps_progress(
    client: TestClient,
) -> None:
    page = _start(client, "alan-example")
    document = _document(page)
    entry = document["plugin_state"]["alan-example"]
    entry["state_schema"] = 2
    entry["character_state"] = {"alan-example.alan": {"affinity": 4, "talked_year": 1}}

    resumed = client.post("/game/resume", data={"save": json.dumps(document)})

    assert resumed.status_code == 200
    assert "人物系统" not in resumed.text
    saved = _document(resumed.text)["plugin_state"]["alan-example"]
    assert saved["state_schema"] == 2
    assert saved["character_state"]["alan-example.alan"]["affinity"] == 4

    panel = client.post(
        "/game/panel",
        data={
            "save": _hidden(resumed.text),
            "plugin_id": "alan-example",
            "panel_id": "people",
        },
    )
    assert panel.status_code == 404
    assert "不兼容" in panel.text

    action = client.post(
        "/game/plugins/actions",
        json={
            "save": _hidden(resumed.text),
            "request": {
                "plugin_id": "alan-example",
                "panel_id": "people",
                "action_id": "talk",
                "target_id": "alan-example.alan",
                "expected_version": 1,
            },
        },
    )
    assert action.status_code == 404
    assert action.json()["reason"] == "incompatible"


def test_missing_plugin_directory_reports_missing_reason(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "plugins"
    shutil.copytree(FIXTURE_ROOT / "alan-example", root / "alan-example")
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(root))
    client = TestClient(app)
    page = _start(client, "alan-example")

    shutil.move(str(root / "alan-example"), str(tmp_path / "alan-example-moved"))
    resumed = client.post("/game/resume", data={"save": _hidden(page)})
    assert resumed.status_code == 200
    assert "人物系统" not in resumed.text

    panel = client.post(
        "/game/panel",
        data={
            "save": _hidden(resumed.text),
            "plugin_id": "alan-example",
            "panel_id": "people",
        },
    )
    assert panel.status_code == 404
    assert "插件目录缺失" in panel.text

    action = client.post(
        "/game/plugins/actions",
        json={
            "save": _hidden(resumed.text),
            "request": {
                "plugin_id": "alan-example",
                "panel_id": "people",
                "action_id": "talk",
                "target_id": "alan-example.alan",
                "expected_version": 1,
            },
        },
    )
    assert action.status_code == 404
    assert action.json()["reason"] == "missing"


def test_api_version_mismatch_hides_entry(client: TestClient) -> None:
    page = _start(client, "alan-example")
    document = _document(page)
    document["plugin_state"]["alan-example"]["api_version"] = "9"

    resumed = client.post("/game/resume", data={"save": json.dumps(document)})

    assert resumed.status_code == 200
    assert "人物系统" not in resumed.text
    assert "不兼容" not in resumed.text

    panel = client.post(
        "/game/panel",
        data={
            "save": _hidden(resumed.text),
            "plugin_id": "alan-example",
            "panel_id": "people",
        },
    )
    assert panel.status_code == 404
    assert "不兼容" in panel.text


def test_compatible_package_version_refreshes_on_write(client: TestClient) -> None:
    page = _start(client, "alan-example")
    document = _document(page)
    document["plugin_state"]["alan-example"]["version"] = "0.0.9"

    resumed = client.post("/game/resume", data={"save": json.dumps(document)})

    assert resumed.status_code == 200
    saved = _document(resumed.text)["plugin_state"]["alan-example"]
    assert saved["version"] == "0.1.0"


def _checked(page: str, plugin_id: str) -> bool:
    match = re.search(
        rf'<input type="checkbox" name="plugins" value="{re.escape(plugin_id)}"[^>]*>',
        page,
        re.S,
    )
    assert match is not None, f"开始页缺少插件 {plugin_id}"
    return "checked" in match.group(0)


@pytest.mark.parametrize(
    ("config_text", "expected"),
    [
        (None, {"alan-example", "mu-example"}),
        ("enabled = []\n", set()),
        ('enabled = ["mu-example"]\n', {"mu-example"}),
    ],
)
def test_start_page_preselection_follows_static_config(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    config_text: str | None,
    expected: set[str],
) -> None:
    root = tmp_path / "plugins"
    shutil.copytree(FIXTURE_ROOT / "alan-example", root / "alan-example")
    shutil.copytree(EXTRA_ROOT / "mu-example", root / "mu-example")
    if config_text is not None:
        (root / "plugins.toml").write_text(config_text, encoding="utf-8")
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(root))
    client = TestClient(app)

    page = client.get("/").text

    checked = {
        plugin_id
        for plugin_id in ("alan-example", "mu-example")
        if _checked(page, plugin_id)
    }
    assert checked == expected


def test_declared_state_schema_is_written_on_start(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "plugins"
    shutil.copytree(FIXTURE_ROOT / "alan-example", root / "alan-example")
    people_path = root / "alan-example" / "content" / "people.json"
    people = json.loads(people_path.read_text(encoding="utf-8"))
    people["state_schema"] = 2
    people_path.write_text(json.dumps(people, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(root))
    client = TestClient(app)

    page = _start(client, "alan-example")

    assert "人物系统" in page
    entry = _document(page)["plugin_state"]["alan-example"]
    assert entry["state_schema"] == 2

    panel = client.post(
        "/game/panel",
        data={
            "save": _hidden(page),
            "plugin_id": "alan-example",
            "panel_id": "people",
        },
    )
    assert panel.status_code == 200


def test_invalid_progress_keeps_entry_and_hides_plugin(client: TestClient) -> None:
    page = _start(client, "alan-example")
    document = _document(page)
    entry = document["plugin_state"]["alan-example"]
    entry["version"] = "0.0.9"
    entry["character_state"] = {"alan-example.alan": {"affinity": "3"}}

    resumed = client.post("/game/resume", data={"save": json.dumps(document)})

    assert resumed.status_code == 200
    assert "人物系统" not in resumed.text
    saved = _document(resumed.text)["plugin_state"]["alan-example"]
    assert saved["version"] == "0.0.9"
    assert saved["character_state"]["alan-example.alan"]["affinity"] == "3"

    panel = client.post(
        "/game/panel",
        data={
            "save": _hidden(resumed.text),
            "plugin_id": "alan-example",
            "panel_id": "people",
        },
    )
    assert panel.status_code == 404
    assert "不兼容" in panel.text


@pytest.mark.parametrize("value", [-1, 99, True])
def test_out_of_range_or_mistyped_progress_hides_plugin(
    client: TestClient, value: object
) -> None:
    page = _start(client, "alan-example")
    document = _document(page)
    entry = document["plugin_state"]["alan-example"]
    entry["version"] = "0.0.9"
    entry["character_state"] = {"alan-example.alan": {"affinity": value}}

    resumed = client.post("/game/resume", data={"save": json.dumps(document)})

    assert resumed.status_code == 200
    assert "人物系统" not in resumed.text
    saved = _document(resumed.text)["plugin_state"]["alan-example"]
    assert saved["version"] == "0.0.9"
    assert saved["character_state"]["alan-example.alan"]["affinity"] == value

    panel = client.post(
        "/game/panel",
        data={
            "save": _hidden(resumed.text),
            "plugin_id": "alan-example",
            "panel_id": "people",
        },
    )
    assert panel.status_code == 404
    assert "不兼容" in panel.text


def test_invalid_static_config_warns_and_preselects_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "plugins"
    shutil.copytree(FIXTURE_ROOT / "alan-example", root / "alan-example")
    (root / "plugins.toml").write_text("enabled = 123\n", encoding="utf-8")
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(root))
    client = TestClient(app)

    page = client.get("/").text

    assert "plugins.toml 无效" in page
    assert not _checked(page, "alan-example")


def test_invalid_config_without_plugins_starts_base_game(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "plugins"
    root.mkdir()
    (root / "plugins.toml").write_text("enabled = 123\n", encoding="utf-8")
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(root))
    client = TestClient(app)

    assert "plugins.toml 无效" in client.get("/").text

    response = client.post("/game/start")

    assert response.status_code == 200
    assert _document(response.text)["plugin_state"] == {}


def test_missing_plugin_root_reports_missing_reason(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "plugins"
    shutil.copytree(FIXTURE_ROOT / "alan-example", root / "alan-example")
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(root))
    client = TestClient(app)
    page = _start(client, "alan-example")

    shutil.move(str(root), str(tmp_path / "plugins-moved"))
    resumed = client.post("/game/resume", data={"save": _hidden(page)})
    assert resumed.status_code == 200
    assert "人物系统" not in resumed.text

    panel = client.post(
        "/game/panel",
        data={
            "save": _hidden(resumed.text),
            "plugin_id": "alan-example",
            "panel_id": "people",
        },
    )
    assert panel.status_code == 404
    assert "插件目录缺失" in panel.text


def test_broken_save_page_still_offers_plugin_choices(client: TestClient) -> None:
    response = client.post("/game/resume", data={"save": "{}"})

    assert response.status_code == 400
    assert 'name="plugin_choice"' in response.text
    assert 'value="alan-example"' in response.text


def test_second_person_plugin_needs_no_page_change(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "plugins"
    shutil.copytree(FIXTURE_ROOT / "alan-example", root / "alan-example")
    shutil.copytree(EXTRA_ROOT / "mu-example", root / "mu-example")
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(root))
    client = TestClient(app)

    page = client.post("/game/start").text
    assert "人物系统" in page
    assert "旧友系统" in page

    panel = client.post(
        "/game/panel",
        data={
            "save": _hidden(page),
            "plugin_id": "mu-example",
            "panel_id": "friends",
        },
    )
    assert panel.status_code == 200
    assert "阿木" in panel.text
    assert "1 / 3" in panel.text

    version = _EXPECTED_VERSION.search(panel.text)
    assert version is not None
    action = client.post(
        "/game/plugins/actions",
        json={
            "save": _hidden(panel.text),
            "request": {
                "plugin_id": "mu-example",
                "panel_id": "friends",
                "action_id": "greet",
                "target_id": "mu-example.mu",
                "expected_version": int(version.group(1)),
            },
        },
    )
    assert action.status_code == 200
    mu_result = action.json()
    assert mu_result["view"]["items"][0]["values"][0]["value"] == 2
    mu_save = json.loads(mu_result["save"])["plugin_state"]
    assert mu_save["mu-example"]["character_state"] == {
        "mu-example.mu": {"affinity": 2}
    }
    assert mu_save["alan-example"]["character_state"] == {}

    alan_action = client.post(
        "/game/plugins/actions",
        json={
            "save": mu_result["save"],
            "request": {
                "plugin_id": "alan-example",
                "panel_id": "people",
                "action_id": "talk",
                "target_id": "alan-example.alan",
                "expected_version": mu_result["state_version"],
            },
        },
    )
    assert alan_action.status_code == 200
    alan_save = alan_action.json()["save"]
    expected_plugins = json.loads(alan_save)["plugin_state"]
    assert expected_plugins["mu-example"] == mu_save["mu-example"]
    assert expected_plugins["alan-example"]["character_state"] == {
        "alan-example.alan": {"affinity": 3, "talked_year": 1}
    }

    resumed = client.post("/game/resume", data={"save": alan_save})
    assert resumed.status_code == 200
    assert _document(resumed.text)["plugin_state"] == expected_plugins
