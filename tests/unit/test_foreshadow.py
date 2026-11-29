"""事件簿模板摘要与伏笔到期回收测试。"""

from dataclasses import replace
from random import Random

import pytest

from xianwen.ai.mock import MockForeshadowAssessor
from xianwen.core import (
    BASE_SEEDS,
    FORESHADOW_PAYOFF_ID,
    ForeshadowAssessment,
    ForeshadowProposal,
    ForeshadowRejectedError,
    ForeshadowValidationError,
    NarrativeBrief,
    SeedChoice,
    SeedEvent,
    build_prepare_candidates,
    certify_foreshadow,
    collect_seed_pool,
    prepare_turn,
    start_new_game,
    submit_choice,
)


def _morning():
    return next(seed for seed in BASE_SEEDS if seed.id == "base.morning_training")


def _lock_morning(state=None):
    return prepare_turn(
        state or start_new_game(),
        Random(0),
        seeds=(_morning(),),
    )


def _mist_proposal(*, due_turn: int = 2) -> ForeshadowProposal:
    return ForeshadowProposal(
        source_event_id="base.morning_training",
        source_choice_id="hold_stance",
        content="北涧雾里可能有人没回来。",
        payoff_tags=("mist",),
        proposed_due_turn=due_turn,
    )


def _rejecting_assessor() -> object:
    class _Reject:
        def assess(self, proposal: ForeshadowProposal) -> ForeshadowAssessment:
            del proposal
            return ForeshadowAssessment(
                world_consistency=80,
                causal_clarity=80,
                payoff_feasibility=80,
                narrative_value=10,
                spoiler_risk=90,
                total_score=10,
                recommendation="reject",
                reason="分数不够。",
            )

    return _Reject()


def _play_morning_with_proposal(due_turn: int = 2):
    prepared = _lock_morning()
    assert prepared.pending is not None
    return submit_choice(
        prepared,
        "base.morning_training",
        "hold_stance",
        prepared.pending.prepared_version,
        proposal=_mist_proposal(due_turn=due_turn),
        assessor=MockForeshadowAssessor(),
    ).state


def test_submit_writes_template_summary_not_result_text() -> None:
    prepared = _lock_morning()
    assert prepared.pending is not None
    result_text = prepared.pending.choices[0].result_text

    result = submit_choice(
        prepared,
        "base.morning_training",
        "hold_stance",
        prepared.pending.prepared_version,
    )

    entry = result.state.chronicle[0]
    assert entry.summary_source == "fallback"
    assert entry.summary == "第1年，在青石村口选择咬牙站完这一炷香，修为 +1。"
    assert entry.summary != result_text
    assert "香灰落尽" not in entry.summary
    assert result.result_text == result_text
    assert entry.applied_effects[0].amount == 1


def test_rest_choice_summary_records_no_cultivation_change() -> None:
    prepared = _lock_morning()
    assert prepared.pending is not None

    result = submit_choice(
        prepared,
        "base.morning_training",
        "rest_on_stone",
        prepared.pending.prepared_version,
    )

    assert result.state.chronicle[0].summary.endswith("未改修为。")


def test_certified_foreshadow_is_hidden_from_chronicle() -> None:
    state = _play_morning_with_proposal()
    record = state.foreshadows.records[0]

    assert record.status == "certified"
    assert record.content == "北涧雾里可能有人没回来。"
    assert record.due_turn == 2
    assert all(record.content not in entry.summary for entry in state.chronicle)
    assert state.world.core.year == 2
    assert state.foreshadows.max_active == 2


def test_due_foreshadow_enters_candidates_with_daily_events() -> None:
    after_first = _play_morning_with_proposal(due_turn=2)
    candidates = build_prepare_candidates(
        after_first,
        collect_seed_pool(after_first, (_morning(),)),
        Random(0),
    )
    ids = {seed.id for seed in candidates}

    assert FORESHADOW_PAYOFF_ID in ids
    assert "base.morning_training" in ids
    assert len(candidates) == 2

    prepared = prepare_turn(after_first, Random(0), seeds=(_morning(),))
    assert prepared.pending is not None
    assert prepared.pending.seed_id in ids
    assert prepared.foreshadows.records[0].status == "due"
    assert "北涧雾里可能有人没回来" not in prepared.pending.scene_text


def test_due_turn_can_lock_daily_or_payoff() -> None:
    after_first = _play_morning_with_proposal(due_turn=2)
    locked: set[str] = set()
    for index in range(30):
        prepared = prepare_turn(after_first, Random(index), seeds=(_morning(),))
        assert prepared.pending is not None
        locked.add(prepared.pending.seed_id)
    assert FORESHADOW_PAYOFF_ID in locked
    assert "base.morning_training" in locked


def _later_foreshadow() -> ForeshadowProposal:
    return ForeshadowProposal(
        source_event_id="base.morning_training",
        source_choice_id="hold_stance",
        content="井台下埋着半块旧碑。",
        payoff_tags=("stone",),
        proposed_due_turn=3,
    )


def _with_later_foreshadow():
    after_first = _play_morning_with_proposal(due_turn=2)
    later = _later_foreshadow()
    return certify_foreshadow(
        after_first,
        later,
        MockForeshadowAssessor().assess(later),
    )


def _lock_seed(state, seed_id: str):
    for index in range(40):
        prepared = prepare_turn(state, Random(index), seeds=(_morning(),))
        assert prepared.pending is not None
        if prepared.pending.seed_id == seed_id:
            return prepared
    raise AssertionError(f"did not lock {seed_id}")


def test_missing_payoff_expires_only_the_due_foreshadow() -> None:
    prepared = _lock_seed(_with_later_foreshadow(), "base.morning_training")
    assert prepared.pending is not None
    due_ids = tuple(
        record.id
        for record in prepared.foreshadows.records
        if record.status == "due"
    )

    assert due_ids == prepared.pending.due_foreshadow_ids
    assert prepared.pending.payoff_seed_id == FORESHADOW_PAYOFF_ID

    result = submit_choice(
        prepared,
        "base.morning_training",
        "hold_stance",
        prepared.pending.prepared_version,
        seeds=(_morning(),),
    )
    by_due = {record.due_turn: record for record in result.state.foreshadows.records}

    assert by_due[2].status == "expired"
    assert by_due[3].status == "certified"
    assert result.state.player.cultivation == 1
    assert result.state.world.core.year == 3
    lapse = result.state.chronicle[-1]
    assert lapse.applied_effects[0].amount == -1
    assert "应验之期已过" in lapse.summary
    assert "北涧雾里可能有人没回来" not in lapse.summary
    assert "井台下埋着半块旧碑" not in lapse.summary


def test_payoff_resolves_only_the_due_foreshadow() -> None:
    prepared = _lock_seed(_with_later_foreshadow(), FORESHADOW_PAYOFF_ID)
    assert prepared.pending is not None

    result = submit_choice(
        prepared,
        FORESHADOW_PAYOFF_ID,
        "note_the_mist",
        prepared.pending.prepared_version,
        seeds=(_morning(),),
    )
    by_due = {record.due_turn: record for record in result.state.foreshadows.records}

    assert by_due[2].status == "resolved"
    assert by_due[3].status == "certified"
    assert result.state.player.cultivation == 2
    assert result.state.chronicle[-1].event_id == FORESHADOW_PAYOFF_ID


def test_ending_expires_foreshadow_missed_by_pending() -> None:
    played = _play_morning_with_proposal(due_turn=10)
    played = replace(
        played,
        world=replace(
            played.world,
            core=replace(played.world.core, turn=10, year=10),
        ),
    )
    prepared = prepare_turn(played, Random(0), seeds=(_morning(),))
    assert prepared.pending is not None
    prepared = replace(
        prepared,
        pending=replace(
            prepared.pending,
            due_foreshadow_ids=(),
            payoff_seed_id=None,
        ),
    )

    result = submit_choice(
        prepared,
        prepared.pending.seed_id,
        prepared.pending.choices[0].choice_id,
        prepared.pending.prepared_version,
        seeds=(_morning(),),
    )

    assert result.state.ended is True
    assert all(
        record.status not in {"certified", "due"}
        for record in result.state.foreshadows.records
    )
    assert result.state.foreshadows.records[0].status == "expired"
    assert "北涧雾里可能有人没回来" not in result.state.chronicle[-1].summary


def test_submitting_payoff_resolves_foreshadow() -> None:
    after_first = _play_morning_with_proposal(due_turn=2)
    prepared = None
    for index in range(40):
        candidate = prepare_turn(after_first, Random(index), seeds=(_morning(),))
        assert candidate.pending is not None
        if candidate.pending.seed_id == FORESHADOW_PAYOFF_ID:
            prepared = candidate
            break
    assert prepared is not None
    assert prepared.pending is not None

    result = submit_choice(
        prepared,
        FORESHADOW_PAYOFF_ID,
        "note_the_mist",
        prepared.pending.prepared_version,
        seeds=(_morning(),),
    )

    assert result.state.foreshadows.records[0].status == "resolved"
    assert result.state.player.cultivation == 2
    assert result.state.pending is None
    assert result.state.chronicle[-1].event_id == FORESHADOW_PAYOFF_ID


def test_matching_eligible_seed_is_preferred_over_fallback() -> None:
    matching = SeedEvent(
        id="base.test.mist_payoff",
        category="mystery",
        fallback_scene_text="井台边又起了一层薄雾。",
        ai_prompt="扩写。",
        narrative_brief=NarrativeBrief(
            premise="雾气回收",
            tone="克制",
            required_beats=("雾", "选择"),
            allowed_improvisation=(),
            forbidden_content=("不能改效果",),
        ),
        choices=(
            SeedChoice(
                id="watch",
                fallback_label="停步看雾",
                result_hint="看清楚了",
                fallback_result_text="雾散了。",
            ),
            SeedChoice(
                id="leave",
                fallback_label="走开",
                result_hint="躲开",
                fallback_result_text="你走开了。",
            ),
        ),
        worldline_id="base.main",
        stage="opening",
        location_ids=("base.village",),
        tags=("mist",),
    )
    after_first = _play_morning_with_proposal(due_turn=2)
    candidates = build_prepare_candidates(
        after_first,
        collect_seed_pool(after_first, (_morning(), matching)),
        Random(0),
    )
    ids = {seed.id for seed in candidates}

    assert "base.test.mist_payoff" in ids
    assert "base.morning_training" in ids
    assert FORESHADOW_PAYOFF_ID not in ids


def test_rejected_assessment_does_not_abort_turn() -> None:
    prepared = _lock_morning()
    assert prepared.pending is not None

    result = submit_choice(
        prepared,
        "base.morning_training",
        "hold_stance",
        prepared.pending.prepared_version,
        proposal=_mist_proposal(),
        assessor=_rejecting_assessor(),
    )

    assert result.state.player.cultivation == 1
    assert result.state.foreshadows.records == ()
    assert result.state.pending is None


def test_illegal_due_turn_does_not_abort_turn() -> None:
    prepared = _lock_morning()
    assert prepared.pending is not None

    result = submit_choice(
        prepared,
        "base.morning_training",
        "hold_stance",
        prepared.pending.prepared_version,
        proposal=_mist_proposal(due_turn=99),
        assessor=MockForeshadowAssessor(),
    )

    assert result.state.player.cultivation == 1
    assert result.state.foreshadows.records == ()


def test_direct_certify_rejects_unknown_source_event() -> None:
    with pytest.raises(ForeshadowValidationError, match="chronicle"):
        certify_foreshadow(
            start_new_game(),
            _mist_proposal(),
            MockForeshadowAssessor().assess(_mist_proposal()),
        )


def test_direct_certify_rejects_low_score() -> None:
    prepared = _lock_morning()
    assert prepared.pending is not None
    played = submit_choice(
        prepared,
        "base.morning_training",
        "hold_stance",
        prepared.pending.prepared_version,
    ).state

    with pytest.raises(ForeshadowRejectedError):
        certify_foreshadow(
            played,
            _mist_proposal(),
            _rejecting_assessor().assess(_mist_proposal()),
        )
