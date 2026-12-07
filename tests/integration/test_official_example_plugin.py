"""官方示例插件集成测试（api_version="2" 种子回合）。

对应任务书 §6.4。插件目录为仓库内 ``plugins/official-example``，
加载器与 v2 内容注册已合入 develop；禁用配置（M4，PR #13）已开放，
用例 2 按显式 ``enabled`` 名单断言并补一次基础回合结算；存档恢复
（M2/D3，PR #24）已开放，用例 4 通过 ``web.save`` 验证插件锁定名单、
安装 meta 与事件后核心状态的存档往返；坏插件用例同样走一次基础回合。
"""

from pathlib import Path
from random import Random

from xianwen.core import (
    apply_seed_choice,
    prepare_turn,
    render_fallback_event,
    start_new_game,
    submit_choice,
)
from xianwen.plugins import load_seed_plugin, load_seed_plugins
from xianwen.web.save import PluginMeta, dump_save, load_save_document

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


def _play_one_base_turn() -> None:
    """用 ``xianwen.core`` 公开入口走一次基础事件的准备、选择与结算。

    禁用或隔离插件后，核心内置种子仍可完成完整回合，证明基础游戏可继续。
    """
    locked = prepare_turn(start_new_game(), Random(1))
    assert locked.pending is not None
    result = submit_choice(
        locked,
        locked.pending.seed_id,
        locked.pending.choices[0].choice_id,
        locked.pending.prepared_version,
    )
    assert result.state.world.core.turn == 2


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

    # 禁用全部插件后，核心基础事件仍能完成一次“准备→选择→结算”，
    # 证明禁用插件不会让基础游戏停摆（走 xianwen.core 公开入口）。
    _play_one_base_turn()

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
    # 结果文案取自插件声明，避免改文案就打断行为断言。
    chosen = next(choice for choice in seed.choices if choice.id == "talk")
    assert result.result_text == chosen.fallback_result_text


def test_plugin_state_survives_save_reload() -> None:
    """§6.4-4: 保存并重新加载后，插件标识和必要状态仍存在。

    #24 嵌套存档已开放：``dump_save`` 把本局锁定名单与安装 meta 写入
    ``plugin_state``，``load_save_document`` 恢复名单；official-example 是
    纯事件插件（无人物私有进度），即使 ``character_state`` 为空，名单条目
    仍保留，事件选择后的核心状态（修为、事件簿）也一并恢复。
    """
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

    save_text = dump_save(
        result.state,
        {"official-example": PluginMeta(version="0.2.0", api_version="2")},
    )
    loaded = load_save_document(save_text)

    # 插件启用标识（本局锁定名单与安装 meta）经存档恢复。
    assert "official-example" in loaded.plugins
    meta = loaded.plugins["official-example"]
    assert meta.version == "0.2.0"
    assert meta.api_version == "2"
    assert meta.state_schema == 1

    # 事件选择后的必要核心状态保留。
    assert loaded.state.player.cultivation == 1
    assert loaded.state.chronicle[-1].event_id == seed.id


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

    # 坏插件被隔离后，基础游戏仍能完成一次完整回合（准备→选择→结算）。
    _play_one_base_turn()
