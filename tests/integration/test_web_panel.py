"""通用插件面板渲染测试：只依赖文档样例，不依赖插件运行时。"""

import json
from pathlib import Path
from typing import Any

import pytest

from xianwen.web.panel import PanelViewError, build_panel_view
from xianwen.web.routes import templates

SAMPLE_PATH = (
    Path(__file__).resolve().parents[2] / "docs" / "examples" / "alan-plugin-spi.json"
)


@pytest.fixture()
def example() -> dict[str, Any]:
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


def _render(view: Any) -> str:
    return templates.env.get_template("_panel.html").render(view=view)


def test_panel_view_matches_sample(example: dict[str, Any]) -> None:
    view = build_panel_view(example["ui"], example["panel_before"])

    assert view.title == "人物系统"
    assert view.plugin_id == "alan-example"
    assert view.state_version == 12
    assert len(view.items) == 1

    item = view.items[0]
    assert item.primary == "阿岚"
    assert item.secondary == "青石村口的采药人"
    assert [value.label for value in item.values] == ["好感", "委托"]

    affinity = item.values[0]
    assert affinity.kind == "meter"
    assert affinity.value == 2
    assert affinity.maximum == 5
    assert affinity.percent == 40
    assert item.buttons[0].enabled is True


def test_panel_html_renders_meter_and_enabled_action(example: dict[str, Any]) -> None:
    view = build_panel_view(example["ui"], example["panel_before"])
    talk = next(button for button in view.items[0].buttons if button.id == "talk")
    assert talk.enabled is True

    html = _render(view)
    assert "好感" in html
    assert "2 / 5" in html
    assert 'style="width: 40%"' in html
    assert "交谈" in html


def test_disabled_action_shows_reason(example: dict[str, Any]) -> None:
    view = build_panel_view(example["ui"], example["talk_success"]["view"])

    button = view.items[0].buttons[0]
    assert button.enabled is False
    assert button.reason == "本年已交谈，请来年再访。"

    html = _render(view)
    assert "disabled" in html
    assert "本年已交谈，请来年再访。" in html


def test_panel_text_is_escaped(example: dict[str, Any]) -> None:
    payload = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
    payload["panel_before"]["characters"][0]["name"] = "<script>alert(1)</script>"

    html = _render(build_panel_view(payload["ui"], payload["panel_before"]))

    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_panel_rejects_wrong_meter_type(example: dict[str, Any]) -> None:
    example["panel_before"]["characters"][0]["affinity"] = "2"

    with pytest.raises(PanelViewError):
        build_panel_view(example["ui"], example["panel_before"])


def test_panel_rejects_mismatched_panel_id(example: dict[str, Any]) -> None:
    example["panel_before"]["panel_id"] = "other"

    with pytest.raises(PanelViewError):
        build_panel_view(example["ui"], example["panel_before"])
