"""插件事件与「生成地点」的边界（C 侧对 #56 生成地点退路的交叉验证）。

#56 之后，玩家可以前往 AI 生成的登记地点；这类地点的 ID 是运行时产生的，
插件不可能在静态内容里声明。本文件锁定三条插件作者依赖的语义：

1. 插件事件声明的 ``location_ids`` 在生成地点照常生效（不越界触发）；
2. 无合格种子时核心给原地歇息 / 返村退路，传入插件种子不影响该退路成立；
3. 未声明 ``location_ids`` 的事件视为「不限地点」，在生成地点同样可选中，
   并会顶掉核心退路——这是契约里 ``location_ids`` 留空的真实含义。
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from random import Random

from xianwen.ai.mock import MockTurnGenerator
from xianwen.core import (
    BASE_SEEDS,
    advance_world,
    make_turn_rng,
    move_player,
    prepare_turn,
    start_new_game,
    submit_choice,
)
from xianwen.core.events.seed import NarrativeBrief, SeedChoice, SeedEvent
from xianwen.core.events.selection import is_seed_eligible
from xianwen.plugins import collect_plugin_seeds, load_seed_plugins

PLUGINS_ROOT = Path(__file__).resolve().parents[2] / "plugins"
PLUGIN_ID = "alan-example"
FINAL_BOND_ID = "alan-example.final_bond"
TRAVEL_REST_ID = "base.travel_rest"
GENERATED_LOCATION_ID = "gen.location.1.1"


def _registry():
    registry = load_seed_plugins(PLUGINS_ROOT, enabled=frozenset({PLUGIN_ID}))
    assert not [e for e in registry.errors if e.plugin_id == PLUGIN_ID]
    return registry


def _advance_years(state, years: int):
    for _ in range(years):
        state = replace(state, world=advance_world(state.world))
    return state


def _without_generated_events(state):
    """把生成事件清空，只留已登记的生成地点。"""
    content = replace(state.world.dynamic.generated_content, events=())
    dynamic = replace(state.world.dynamic, generated_content=content)
    return replace(state, world=replace(state.world, dynamic=dynamic))


def _state_at_generated_location(year: int = 9):
    """玩家站在已登记生成地点、年份可控、没有待选回合。"""
    state = prepare_turn(
        start_new_game(),
        Random(0),
        seeds=(BASE_SEEDS[0],),
        generator=MockTurnGenerator(),
    )
    locations = state.world.dynamic.locations
    assert any(location.id == GENERATED_LOCATION_ID for location in locations)
    pending = state.pending
    assert pending is not None
    state = submit_choice(
        state, pending.seed_id, pending.choices[0].choice_id, pending.prepared_version
    ).state
    assert state.pending is None
    state = move_player(
        state, GENERATED_LOCATION_ID, expected_version=state.world.core.state_version
    ).state
    state = _advance_years(state, year - state.world.core.year)
    assert state.world.core.year == year
    assert state.player.location_id == GENERATED_LOCATION_ID
    return state


def test_plugin_event_stays_inside_declared_location():
    """第 9 年站在生成地点时，声明 base.village 的 final_bond 不进入待选。"""
    registry = _registry()
    state = _state_at_generated_location(9)
    seeds = collect_plugin_seeds(registry, state)
    final_bond = next(seed for seed in seeds if seed.id == FINAL_BOND_ID)
    assert is_seed_eligible(state, final_bond) is False

    prepared = prepare_turn(state, make_turn_rng(state), seeds)
    pending = prepared.pending
    assert pending is not None
    assert not pending.seed_id.startswith(f"{PLUGIN_ID}.")
    assert pending.seed_id != TRAVEL_REST_ID


def test_plugin_seeds_can_settle_a_generated_location_turn():
    """插件种子进池后，生成地点的待选回合仍能正常结算，不报未知种子。"""
    registry = _registry()
    state = _state_at_generated_location(9)
    seeds = collect_plugin_seeds(registry, state)
    prepared = prepare_turn(state, make_turn_rng(state), seeds)
    pending = prepared.pending
    assert pending is not None

    cultivation = prepared.player.cultivation
    settled = submit_choice(
        prepared,
        pending.seed_id,
        pending.choices[0].choice_id,
        pending.prepared_version,
        seeds=seeds,
    ).state
    assert settled.pending is None
    assert settled.world.core.year == 10
    assert settled.player.location_id == GENERATED_LOCATION_ID
    assert settled.player.cultivation >= cultivation


def test_generated_location_without_seed_falls_back_to_rest_with_plugin_seeds():
    """生成地点没有任何合格候选时，核心退路不受插件种子影响。"""
    registry = _registry()
    state = _state_at_generated_location(9)
    seeds = collect_plugin_seeds(registry, state)
    orphan = _without_generated_events(state)

    prepared = prepare_turn(orphan, make_turn_rng(orphan), seeds)
    pending = prepared.pending
    assert pending is not None
    assert pending.seed_id == TRAVEL_REST_ID
    assert [choice.choice_id for choice in pending.choices] == ["wait", "return"]

    cultivation = prepared.player.cultivation
    waiting = submit_choice(
        prepared, pending.seed_id, "wait", pending.prepared_version, seeds=seeds
    ).state
    assert waiting.player.location_id == GENERATED_LOCATION_ID
    assert waiting.player.cultivation == cultivation

    returned = submit_choice(
        prepared, pending.seed_id, "return", pending.prepared_version, seeds=seeds
    ).state
    assert returned.player.location_id == "base.village"
    assert returned.player.cultivation == cultivation


def test_seed_without_locations_is_eligible_anywhere_and_hides_the_rest():
    """location_ids 留空等于不限地点：生成地点也会选中它，核心退路不再补位。"""
    free = SeedEvent(
        id="probe.anywhere",
        category="daily",
        fallback_scene_text="无论走到哪里，都有片刻平静。",
        ai_prompt="描写一段平静的旅途插曲，不新增人物或奖励。",
        narrative_brief=NarrativeBrief(
            premise="旅途中的平静片刻。",
            tone="平静",
            required_beats=(),
            allowed_improvisation=(),
            forbidden_content=("不得声称获得修为或物品",),
        ),
        choices=(
            SeedChoice(
                id="rest",
                fallback_label="歇一歇",
                result_hint="原地歇息，没有属性奖励。",
                fallback_result_text="你就地歇了一歇。",
            ),
            SeedChoice(
                id="go",
                fallback_label="继续赶路",
                result_hint="继续赶路，没有属性奖励。",
                fallback_result_text="你继续赶路。",
            ),
        ),
        weight=1,
    )
    state = _state_at_generated_location(9)
    orphan = _without_generated_events(state)
    assert is_seed_eligible(orphan, free) is True

    prepared = prepare_turn(orphan, make_turn_rng(orphan), (free,))
    pending = prepared.pending
    assert pending is not None
    assert pending.seed_id == "probe.anywhere"
