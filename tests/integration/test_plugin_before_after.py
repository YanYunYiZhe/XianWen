"""接入前后对比：同一存档基线、同一随机源，差别只在插件在不在。

任务书要求「可用同一组样例比较接入前后结果」。本文件把这件事固定成
可重复的断言，避免用两局不同的随机局去比：

1. 同一个 ``GameState``（``world_seed = 7``）与同一个 ``Random(7)``；
2. 关闭插件时插件种子为空，候选池与抽中结果等于核心基线；
3. 接入三插件后，候选池多出来的恰好是插件事件，且只有它们会带出人物入口。
"""

from __future__ import annotations

from pathlib import Path
from random import Random

from xianwen.core import BASE_SEEDS, make_turn_rng, prepare_turn, start_new_game
from xianwen.core.events.pool import collect_seed_pool
from xianwen.core.events.selection import is_seed_eligible
from xianwen.plugins import collect_plugin_seeds, list_plugin_ui, load_seed_plugins

PLUGINS_ROOT = Path(__file__).resolve().parents[2] / "plugins"
ENABLED = frozenset({"alan-example", "official-example", "map-example"})


def _registry(enabled):
    registry = load_seed_plugins(PLUGINS_ROOT, enabled=enabled)
    assert not [e for e in registry.errors if e.plugin_id in ENABLED]
    return registry


def _eligible_ids(pool, state):
    return {
        seed.id for seed in pool if seed.weight > 0 and is_seed_eligible(state, seed)
    }


def test_same_state_same_seed_only_plugin_layer_differs():
    off = _registry(frozenset())
    on = _registry(ENABLED)

    state = start_new_game(world_seed=7)
    seeds_off = collect_plugin_seeds(off, state)
    seeds_on = collect_plugin_seeds(on, state)

    assert seeds_off == ()
    assert {seed.id for seed in seeds_on} == {
        "alan-example.herb_talk",
        "alan-example.final_bond",
        "official-example.meet_traveler",
    }

    # 同一状态、同一随机源：接入前就是「不传额外种子」，与只给基础种子等价
    baseline = prepare_turn(state, Random(7))
    same = prepare_turn(state, Random(7), BASE_SEEDS)
    assert baseline.pending is not None and same.pending is not None
    assert baseline.pending.seed_id == same.pending.seed_id

    # 候选池的差集就是插件事件本身，没有任何别的变化
    pool_off = collect_seed_pool(state, seeds_off)
    pool_on = collect_seed_pool(state, seeds_on)
    assert {s.id for s in pool_on} - {s.id for s in pool_off} == {
        seed.id for seed in seeds_on
    }

    # 第 1 年青石村口，两个插件事件都合格；核心基线里没有任何 alan 事件
    plugin_ids = {seed.id for seed in seeds_on}
    assert _eligible_ids(pool_off, state).isdisjoint(plugin_ids)
    assert _eligible_ids(pool_on, state) - _eligible_ids(pool_off, state) == {
        "alan-example.herb_talk",
        "official-example.meet_traveler",
    }


def test_plugin_layer_decides_entries_not_core():
    """入口也只看插件层：关闭时没有人物面板入口。"""
    off = _registry(frozenset())
    on = _registry(ENABLED)

    assert list_plugin_ui(off) == ()
    # list_plugin_ui 只列人物面板；地图面板走 /game/panel 的另一条通路
    entries = {ui.entry.id: ui.plugin_id for ui in list_plugin_ui(on)}
    assert entries == {"people": "alan-example"}


def test_same_seed_prepare_with_plugin_seeds_changes_nothing_else():
    """把插件种子传进同一随机源时，核心事件的抽选范围不被改写。"""
    on = _registry(ENABLED)
    state = start_new_game(world_seed=7)
    seeds = collect_plugin_seeds(on, state)

    baseline = prepare_turn(state, make_turn_rng(state))
    with_plugins = prepare_turn(state, make_turn_rng(state), seeds)
    assert baseline.pending is not None and with_plugins.pending is not None
    # 同一 world_seed 下核心随机流一致，抽中的是同一档事件，除非插件事件排在前面
    assert with_plugins.pending.seed_id in {
        baseline.pending.seed_id,
        *(seed.id for seed in seeds),
    }
