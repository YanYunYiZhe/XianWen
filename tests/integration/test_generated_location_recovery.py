"""生成地点引用、年度退路与 Web 恢复回归。"""

import runpy
from dataclasses import replace
from pathlib import Path
from random import Random

import pytest

from xianwen.ai.mock import MockTurnGenerator
from xianwen.core import (
    BASE_SEEDS,
    ContentValidationError,
    default_content_generation_policy,
    move_player,
    prepare_turn,
    start_new_game,
    submit_choice,
    validate_content_generation,
)
from xianwen.web.save import dump_save, load_save


def test_location_reference_priority_and_validation():
    seed = BASE_SEEDS[0]
    draft = MockTurnGenerator().generate_content(seed)

    def validate(event):
        return validate_content_generation(
            replace(draft, events=(event,)),
            start_new_game().world,
            default_content_generation_policy(),
            trusted_seed=seed,
            generator_version="test",
        ).events[0]

    event = draft.events[0]
    assert validate(event).location_ids == ("gen.location.1.1",)
    assert validate(replace(event, location_id=None)).location_ids == seed.location_ids
    assert validate(replace(event, location_ids=("loc.shed",))).location_ids == (
        "gen.location.1.1",
    )
    assert validate(replace(event, location_id="base.village")).location_ids == (
        "base.village",
    )
    for refs in (("missing",), ("base.village",)):
        with pytest.raises(ContentValidationError):
            validate(replace(event, location_ids=refs))


@pytest.mark.parametrize("orphan", [False, True])
def test_generated_location_web_resume(monkeypatch, orphan):
    class Generator(MockTurnGenerator):
        def generate_content(self, seed):
            draft = super().generate_content(seed)
            return replace(draft, events=(), characters=()) if orphan else draft

    monkeypatch.delenv("XIANWEN_MODEL_API_KEY", raising=False)
    monkeypatch.setenv(
        "XIANWEN_PLUGIN_ROOT", str(Path(__file__).resolve().parents[2] / "plugins")
    )
    probe = runpy.run_path(
        str(
            Path(__file__).resolve().parents[2]
            / "scripts/check_generated_location_acceptance.py"
        )
    )
    state = prepare_turn(
        start_new_game(), Random(0), seeds=(BASE_SEEDS[0],), generator=Generator()
    )
    result = probe["check_chain"](state, state.world.dynamic.locations[-1])
    assert result["move_and_resume"] is True


def test_orphan_location_rest_and_return():
    class Generator(MockTurnGenerator):
        def generate_content(self, seed):
            return replace(super().generate_content(seed), events=(), characters=())

    state = prepare_turn(
        start_new_game(), Random(0), seeds=(BASE_SEEDS[0],), generator=Generator()
    )
    pending = state.pending
    state = submit_choice(
        state, pending.seed_id, pending.choices[0].choice_id, pending.prepared_version
    ).state
    state = move_player(
        state, "gen.location.1.1", expected_version=state.world.core.state_version
    ).state
    cultivation = state.player.cultivation
    state = prepare_turn(load_save(dump_save(state)), Random(0))
    assert state.pending.seed_id == "base.travel_rest"
    restored = load_save(dump_save(state))
    waiting = submit_choice(
        restored, restored.pending.seed_id, "wait", restored.pending.prepared_version
    ).state
    assert waiting.player.location_id == "gen.location.1.1"
    assert waiting.player.cultivation == cultivation
    returned = submit_choice(
        restored, restored.pending.seed_id, "return", restored.pending.prepared_version
    ).state
    assert returned.player.location_id == "base.village"
    assert returned.player.cultivation == cultivation
    for _ in range(8):
        if waiting.ended:
            break
        waiting = prepare_turn(waiting, Random(0))
        pending = waiting.pending
        waiting = submit_choice(
            waiting,
            pending.seed_id,
            pending.choices[0].choice_id,
            pending.prepared_version,
        ).state
    assert waiting.ended
