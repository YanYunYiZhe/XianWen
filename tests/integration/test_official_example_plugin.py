"""官方示例插件集成测试（api_version="2" 种子回合）。

对应任务书 §6.4。插件目录为仓库内 ``plugins/official-example``，
加载器与 v2 内容注册已合入 develop；禁用配置（M4，PR #13）已开放，
用例 2 已按显式 ``enabled`` 名单实现；存档恢复（M2/D3）尚未开放，
用例 4 保持 skip，不伪造运行成功结果。
"""

from pathlib import Path

import pytest

from xianwen.core.events.base_content import MORNING_TRAINING
from xianwen.core.events.narrative import render_fallback_event
from xianwen.core.events.seed_turn import apply_seed_choice
from xianwen.core.events.selection import is_seed_eligible
from xianwen.core.events.start import start_new_game
from xianwen.plugins import load_seed_plugin, load_seed_plugins

PLUGIN_DIR = Path(__file__).resolve().parents[2] / "plugins" / "official-example"

_MANIFEST = """\
[plugin]
id = "road-notes"
name = "路途札记"
version = "0.1.0"
api_version = "2"
"""

_EVENTS = """\
[[events]]
id = "road-notes.meet_traveler"
fallback_scene_text = "山道旁有人留下几行手札。"

[[events.choices]]
id = "read"
fallback_label = "展开手札一观"
fallback_result_text = "札记上记着一处采药的去处。"
effect = { cultivation_delta = 1 }

[[events.choices]]
id = "pass"
fallback_label = "收好继续赶路"
fallback_result_text = "你没有停留，继续向前。"
effect = { cultivation_delta = 0 }
"""


def test_plugin_event_registered_when_enabled() -> None:
    """§6.4-1: 启用插件后，注册表中出现插件事件。"""
    registry = load_seed_plugins(PLUGIN_DIR.parent)

    # 多插件共存时（例如 plugins/ 同时放入 alan-example），只按 ID 断言目标插件，
    # 不假设目录内只有 official-example，也不依赖扫描顺序。
    target = next(p for p in registry.plugins if p.id == "official-example")
    assert target.api_version == "2"
    assert not [e for e in registry.errors if e.plugin_id == "official-example"]
    seed = next(e for e in registry.events if e.id == "official-example.meet_traveler")
    assert seed.source_plugin_id == "official-example"
    assert [choice.id for choice in seed.choices] == ["talk", "leave"]
    assert seed.choices[0].effects[0].amount == 1


def test_plugin_event_excluded_when_disabled() -> None:
    """§6.4-2: 禁用插件后，插件事件不参与候选，基础事件仍可用。

    依赖 M4 启停配置（PR #13）：``load_seed_plugins`` 支持显式 ``enabled``
    名单；被排除的插件不加载、不校验、不产生事件，目录名记入
    ``registry.disabled``；名单中不存在的 ID 记入 ``registry.missing``。
    """
    # 显式空名单：official-example 被禁用，事件池为空，disabled 记录目录名。
    empty_registry = load_seed_plugins(PLUGIN_DIR.parent, enabled=frozenset())
    assert empty_registry.plugins == ()
    assert empty_registry.events == ()
    assert empty_registry.errors == ()
    # 空名单会禁用目录内全部插件；只断言目标插件在禁用集合中，不假设元组唯一。
    assert "official-example" in empty_registry.disabled
    assert empty_registry.missing == ()

    # 显式只启用 official-example：正常加载，disabled/missing 均为空。
    enabled_registry = load_seed_plugins(
        PLUGIN_DIR.parent,
        enabled=frozenset({"official-example"}),
    )
    assert [plugin.id for plugin in enabled_registry.plugins] == ["official-example"]
    assert [event.id for event in enabled_registry.events] == [
        "official-example.meet_traveler"
    ]
    # 显式启用 official-example：它不在禁用名单；其他未启用插件（如 alan-example）
    # 可能出现在 disabled 中，因此只断言目标插件未被禁用，不要求 disabled 为空。
    assert "official-example" not in enabled_registry.disabled
    assert enabled_registry.missing == ()

    # 名单含不存在的插件 id：真实插件照常加载，未知 id 进 missing（排序）。
    missing_registry = load_seed_plugins(
        PLUGIN_DIR.parent,
        enabled=frozenset({"official-example", "not-a-real-plugin"}),
    )
    assert [plugin.id for plugin in missing_registry.plugins] == ["official-example"]
    assert [event.id for event in missing_registry.events] == [
        "official-example.meet_traveler"
    ]
    # 多插件共存时，未在启用名单内的其他插件（如 alan-example）也会进入 disabled；
    # 这里只断言目标插件 official-example 未被禁用，不要求 disabled 为空。
    assert "official-example" not in missing_registry.disabled
    assert missing_registry.missing == ("not-a-real-plugin",)


def test_plugin_event_completes_state_transition() -> None:
    """§6.4-3: 插件事件经种子回合完成一次状态迁移（talk → 修为 +1）。"""
    seed = load_seed_plugin(PLUGIN_DIR).events[0]
    state = start_new_game()

    rendered = render_fallback_event(seed)
    result = apply_seed_choice(
        state,
        seed,
        rendered,
        "talk",
        expected_version=state.world.core.state_version,
    )

    assert result.state.player.cultivation == 1
    assert result.state.chronicle[-1].event_id == seed.id
    assert result.result_text == (
        "旅人笑了笑，与你论了几句吐纳之道，你只觉灵台清朗，修为隐隐有所增长。"
    )


def test_plugin_state_survives_save_reload() -> None:
    """§6.4-4: 保存并重新加载后，插件标识和必要状态仍存在。"""
    pytest.skip(reason="等待 M2 私有状态与 D 的存档迁移开放")


def test_broken_plugin_does_not_crash_base_game(tmp_path: Path) -> None:
    """§6.4-5: 坏插件被隔离，不影响其他插件和基础开局。"""
    good = tmp_path / "road-notes"
    (good / "content").mkdir(parents=True)
    (good / "plugin.toml").write_text(_MANIFEST, encoding="utf-8")
    (good / "content" / "events.toml").write_text(_EVENTS, encoding="utf-8")

    bad = tmp_path / "official-example"
    (bad / "content").mkdir(parents=True)
    (bad / "plugin.toml").write_text(
        _MANIFEST.replace("road-notes", "official-example"), encoding="utf-8"
    )
    bad_events = _EVENTS.replace("fallback_scene_text", "scene").replace(
        "road-notes", "official-example"
    )
    (bad / "content" / "events.toml").write_text(bad_events, encoding="utf-8")

    registry = load_seed_plugins(tmp_path)

    assert [plugin.id for plugin in registry.plugins] == ["road-notes"]
    assert registry.errors[0].plugin_id == "official-example"
    assert [event.id for event in registry.events] == ["road-notes.meet_traveler"]

    # 基础开局不受坏插件影响：基础种子在当前状态仍可进入候选池
    state = start_new_game()
    assert is_seed_eligible(state, MORNING_TRAINING)
