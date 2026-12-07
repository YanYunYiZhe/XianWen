"""地点移动与秘境往返测试。"""

from random import Random

import pytest

from xianwen.core import (
    BASE_SEEDS,
    InvalidSeedTurnError,
    NarrativeBrief,
    SeedChoice,
    SeedEvent,
    StandardEffect,
    apply_seed_choice,
    prepare_turn,
    render_fallback_event,
    start_new_game,
    submit_choice,
)


def _path_seed() -> SeedEvent:
    return next(seed for seed in BASE_SEEDS if seed.id == "base.north_mountain_path")


def test_north_path_reaches_mist_and_return_goes_home() -> None:
    state = start_new_game()
    path = _path_seed()
    entered = apply_seed_choice(
        state,
        path,
        render_fallback_event(path),
        "go_north",
        expected_version=state.world.core.state_version,
    )

    assert entered.state.player.location_id == "base.secret_realm"
    assert entered.state.player.cultivation == 0
    move = entered.state.chronicle[-1].applied_effects[0]
    assert move.effect_type == "move"
    assert move.target_id == "base.secret_realm"
    assert "前往落霞古涧" in entered.state.chronicle[-1].summary
    assert "未改修为" not in entered.state.chronicle[-1].summary

    prepared = prepare_turn(entered.state, Random(0))
    assert prepared.pending is not None
    assert prepared.pending.seed_id == "base.secret_realm_mist"

    returned = submit_choice(
        prepared,
        "base.secret_realm_mist",
        "retreat_before_dark",
        prepared.pending.prepared_version,
    )

    assert returned.state.player.location_id == "base.village"
    assert "前往青石村口" in returned.state.chronicle[-1].summary


def test_unknown_move_rejects_the_whole_turn() -> None:
    state = start_new_game()
    seed = _seed_with_effects(
        (
            StandardEffect(effect_type="cultivation_delta", amount=1),
            StandardEffect(effect_type="move", target_id="base.nowhere"),
        )
    )

    with pytest.raises(InvalidSeedTurnError, match="registered location"):
        apply_seed_choice(
            state,
            seed,
            render_fallback_event(seed),
            "go",
            expected_version=state.world.core.state_version,
        )

    assert state.player.location_id == "base.village"
    assert state.player.cultivation == 0
    assert state.chronicle == ()


def _seed_with_effects(effects: tuple[StandardEffect, ...]) -> SeedEvent:
    return SeedEvent(
        id="base.test_move",
        category="exploration",
        fallback_scene_text="测试小径。",
        ai_prompt="测试。",
        narrative_brief=NarrativeBrief(
            premise="测试移动。",
            tone="平静",
            required_beats=("出发",),
            allowed_improvisation=(),
            forbidden_content=("不能改效果",),
        ),
        choices=(
            SeedChoice(
                id="go",
                fallback_label="走",
                result_hint="走了",
                fallback_result_text="你走了。",
                effects=effects,
            ),
            SeedChoice(
                id="stay",
                fallback_label="留",
                result_hint="留了",
                fallback_result_text="你留了。",
            ),
        ),
    )
