"""准备回合接入 AI Mock 的测试。"""

from dataclasses import replace
from random import Random

import pytest

from xianwen.ai.mock import MockTurnGenerator
from xianwen.core import (
    BASE_SEEDS,
    NarrativeDraft,
    collect_seed_pool,
    prepare_turn,
    seed_event_from_generated_record,
    start_new_game,
    submit_choice,
)
from xianwen.core.events.seed import SeedEvent
from xianwen.core.events.turn_generator import TurnGenerator
from xianwen.core.generation.models import EffectDraft


def _morning_only(state):
    from xianwen.core import BASE_SEEDS

    morning = next(seed for seed in BASE_SEEDS if seed.id == "base.morning_training")
    return prepare_turn(
        state,
        Random(0),
        seeds=(morning,),
        generator=MockTurnGenerator(),
    )


class _BadNarrative:
    generator_version = "test.bad"

    def generate_narrative(self, candidates):
        return NarrativeDraft(seed_id="not.a.seed", scene_text="坏草稿", choices=())

    def generate_content(self, seed):
        return None


class _Boom:
    generator_version = "test.boom"

    def generate_narrative(self, candidates):
        raise RuntimeError("network down")

    def generate_content(self, seed):
        raise RuntimeError("network down")


class _Timeout(_Boom):
    def generate_narrative(self, candidates: tuple[SeedEvent, ...]) -> NarrativeDraft:
        raise TimeoutError("simulated model timeout")


class _InvalidChoice(_BadNarrative):
    def generate_narrative(self, candidates: tuple[SeedEvent, ...]) -> NarrativeDraft:
        draft = MockTurnGenerator().generate_narrative(candidates)
        first, *remaining = draft.choices
        return replace(
            draft,
            choices=(replace(first, choice_id="invented_choice"), *remaining),
        )


class _IllegalContent:
    generator_version = "test.illegal"

    def generate_narrative(self, candidates):
        return MockTurnGenerator().generate_narrative(candidates)

    def generate_content(self, seed):
        draft = MockTurnGenerator().generate_content(seed)
        assert draft is not None
        event = draft.events[0]
        bad_choice = replace(
            event.choices[0],
            effects=(EffectDraft(effect_type="cultivation_delta", amount=99),),
        )
        return replace(
            draft,
            events=(replace(event, choices=(bad_choice, event.choices[1])),),
        )


class _Counting:
    def __init__(self) -> None:
        self.calls = 0
        self._inner = MockTurnGenerator()
        self.generator_version = self._inner.generator_version

    def generate_narrative(self, candidates):
        self.calls += 1
        return self._inner.generate_narrative(candidates)

    def generate_content(self, seed):
        self.calls += 1
        return self._inner.generate_content(seed)


class _PickSecond:
    generator_version = "test.pick"

    def generate_narrative(self, candidates):
        seed = candidates[1] if len(candidates) > 1 else candidates[0]
        inner = MockTurnGenerator().generate_narrative((seed,))
        return inner

    def generate_content(self, seed):
        return None


def test_mock_narrative_is_shown_when_valid() -> None:
    state = _morning_only(start_new_game())
    assert state.pending is not None
    assert state.pending.scene_text.startswith("【模拟扩写】")
    assert all(
        choice.display_text.startswith("【模拟】") for choice in state.pending.choices
    )
    assert state.pending.seed_id == "base.morning_training"


def test_invalid_narrative_falls_back_to_seed_text() -> None:
    from xianwen.core import BASE_SEEDS

    morning = next(seed for seed in BASE_SEEDS if seed.id == "base.morning_training")
    state = prepare_turn(
        start_new_game(),
        Random(0),
        seeds=(morning,),
        generator=_BadNarrative(),
    )
    assert state.pending is not None
    assert state.pending.scene_text == morning.fallback_scene_text
    assert not state.pending.scene_text.startswith("【模拟扩写】")


def test_generator_exception_falls_back() -> None:
    from xianwen.core import BASE_SEEDS

    morning = next(seed for seed in BASE_SEEDS if seed.id == "base.morning_training")
    state = prepare_turn(
        start_new_game(),
        Random(0),
        seeds=(morning,),
        generator=_Boom(),
    )
    assert state.pending is not None
    assert state.pending.scene_text == morning.fallback_scene_text
    assert state.world.dynamic.generated_content.events == ()


@pytest.mark.parametrize(
    "generator",
    [None, _InvalidChoice(), _Timeout()],
    ids=["no-generator", "invalid-choice", "timeout"],
)
def test_fallback_turn_can_be_submitted(generator: TurnGenerator | None) -> None:
    morning = next(seed for seed in BASE_SEEDS if seed.id == "base.morning_training")
    started = start_new_game()
    prepared = prepare_turn(started, Random(0), seeds=(morning,), generator=generator)

    pending = prepared.pending
    assert pending is not None
    assert pending.seed_id == morning.id
    assert pending.scene_text == morning.fallback_scene_text
    assert [
        (choice.choice_id, choice.display_text, choice.result_text)
        for choice in pending.choices
    ] == [
        (choice.id, choice.fallback_label, choice.fallback_result_text)
        for choice in morning.choices
    ]
    assert prepared.world == started.world

    choice = pending.choices[0]
    result = submit_choice(
        prepared, pending.seed_id, choice.choice_id, pending.prepared_version
    )
    assert result.result_text == choice.result_text
    assert result.state.player.cultivation == started.player.cultivation + 1
    assert result.state.world.core.year == started.world.core.year + 1
    assert result.state.pending is None


def test_mock_commits_content_without_advancing_year() -> None:
    started = start_new_game()
    prepared = _morning_only(started)

    assert prepared.player.cultivation == 0
    assert prepared.world.core.year == started.world.core.year
    assert prepared.world.core.turn == started.world.core.turn
    assert prepared.world.core.state_version == started.world.core.state_version + 1
    assert prepared.pending is not None
    assert prepared.pending.prepared_version == prepared.world.core.state_version

    store = prepared.world.dynamic.generated_content
    assert len(store.locations) == 1
    assert len(store.characters) == 1
    assert len(store.events) == 1
    assert store.locations[0].id == "gen.location.1.1"
    assert store.characters[0].id == "gen.character.1.1"
    assert store.events[0].id == "gen.event.1.1"
    location_ids = {item.id for item in prepared.world.dynamic.locations}
    character_ids = {item.id for item in prepared.world.dynamic.characters}
    assert "gen.location.1.1" in location_ids
    assert "gen.character.1.1" in character_ids
    assert prepared.pending.seed_id != "gen.event.1.1"


def test_illegal_content_does_not_abort_turn() -> None:
    from xianwen.core import BASE_SEEDS

    morning = next(seed for seed in BASE_SEEDS if seed.id == "base.morning_training")
    started = start_new_game()
    prepared = prepare_turn(
        started,
        Random(0),
        seeds=(morning,),
        generator=_IllegalContent(),
    )
    assert prepared.pending is not None
    assert prepared.pending.scene_text.startswith("【模拟扩写】")
    assert prepared.world.core.state_version == started.world.core.state_version
    assert prepared.world.dynamic.generated_content.events == ()


def test_pending_skips_generator() -> None:
    generator = _Counting()
    from xianwen.core import BASE_SEEDS

    morning = next(seed for seed in BASE_SEEDS if seed.id == "base.morning_training")
    first = prepare_turn(
        start_new_game(),
        Random(0),
        seeds=(morning,),
        generator=generator,
    )
    second = prepare_turn(first, Random(99), generator=generator)
    assert second is first
    assert generator.calls == 2


def test_generator_may_lock_another_candidate() -> None:
    prepared = prepare_turn(
        start_new_game(),
        Random(0),
        generator=_PickSecond(),
    )
    fallback = prepare_turn(start_new_game(), Random(0))
    assert prepared.pending is not None
    assert fallback.pending is not None
    assert prepared.pending.seed_id != fallback.pending.seed_id


def test_generated_event_enters_next_turn_pool_and_can_be_submitted() -> None:
    prepared = _morning_only(start_new_game())
    assert prepared.pending is not None
    after_submit = submit_choice(
        prepared,
        prepared.pending.seed_id,
        "hold_stance",
        prepared.pending.prepared_version,
    ).state

    pool = collect_seed_pool(after_submit)
    generated_ids = {seed.id for seed in pool}
    assert "gen.event.1.1" in generated_ids
    record = after_submit.world.dynamic.generated_content.events[0]
    restored = seed_event_from_generated_record(record)
    assert restored.id == "gen.event.1.1"
    assert restored.location_ids == ("gen.location.1.1",)

    from xianwen.core import move_player

    after_submit = move_player(
        after_submit,
        "gen.location.1.1",
        expected_version=after_submit.world.core.state_version,
    ).state

    next_turn = prepare_turn(
        after_submit,
        Random(0),
        seeds=(),
    )
    assert next_turn.pending is not None
    assert next_turn.pending.seed_id == "gen.event.1.1"

    ask_id = next(
        choice.choice_id
        for choice in next_turn.pending.choices
        if choice.choice_id.endswith(".ask")
    )
    result = submit_choice(
        next_turn,
        "gen.event.1.1",
        ask_id,
        next_turn.pending.prepared_version,
    )
    assert result.state.player.cultivation == 2
    assert result.state.world.core.year == 3
    assert result.state.pending is None
