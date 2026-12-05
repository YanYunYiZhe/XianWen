"""用模拟 HTTP 验证真实模型适配器和核心回退。"""

import json
from dataclasses import asdict
from random import Random

import httpx
import pytest

from xianwen.ai.deepseek import DeepSeekTurnGenerator
from xianwen.ai.mock import MockTurnGenerator
from xianwen.core import (
    BASE_SEEDS,
    MAX_TURNS,
    prepare_turn,
    start_new_game,
    submit_choice,
)
from xianwen.web.save import dump_save, load_save


@pytest.mark.parametrize("mode", ["success", "timeout", "invalid", "unauthorized"])
def test_deepseek_narrative_or_fallback(mode: str) -> None:
    seed = BASE_SEEDS[0]
    draft = MockTurnGenerator().generate_narrative((seed,))
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if mode == "timeout":
            raise httpx.ReadTimeout("simulated timeout")
        if mode == "unauthorized":
            return httpx.Response(401)
        content = json.dumps(asdict(draft)) if mode == "success" else "{}"
        return httpx.Response(
            200,
            json={
                "usage": {"total_tokens": 128},
                "choices": [{"finish_reason": "stop", "message": {"content": content}}],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        generator = DeepSeekTurnGenerator(client, "test-key")
        result = prepare_turn(start_new_game(), Random(0), (seed,), generator)

    (request,) = requests
    assert request.url == "https://api.deepseek.com/chat/completions"
    assert request.headers["Authorization"] == "Bearer test-key"
    assert json.loads(request.content)["model"] == "deepseek-flash"
    assert b"test-key" not in request.content
    assert result.pending is not None
    assert generator.used_model == (mode == "success")
    expected = draft.scene_text if mode == "success" else seed.fallback_scene_text
    assert result.pending.scene_text == expected


def test_token_budget_warns_and_falls_back_through_ending() -> None:
    seed = next(seed for seed in BASE_SEEDS if seed.id == "base.morning_training")
    draft = MockTurnGenerator().generate_narrative((seed,))
    seeds_by_id = {candidate.id: candidate for candidate in BASE_SEEDS}
    training_choices = {
        seed.id: "hold_stance",
        "base.tide.surge": "enter_the_tide",
        "base.tide.return": "step_into_the_return",
        "base.tide.ebb": "take_the_last_tide",
    }
    usage = iter((48_000, 12_000))

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "usage": {"total_tokens": next(usage)},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(asdict(draft))},
                    }
                ],
            },
        )

    state = start_new_game()
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        generator = DeepSeekTurnGenerator(client, "test-key")
        for turn in range(MAX_TURNS):
            prepared = prepare_turn(state, Random(0), (seed,), generator)
            pending = prepared.pending
            assert pending is not None
            assert generator.budget_warning
            assert generator.budget_exhausted == (turn >= 1)
            assert generator.used_model == (turn < 2)
            assert pending.scene_text == (
                draft.scene_text
                if turn < 2
                else seeds_by_id[pending.seed_id].fallback_scene_text
            )
            state = submit_choice(
                prepared,
                pending.seed_id,
                training_choices[pending.seed_id],
                pending.prepared_version,
                seeds=(seed,),
            ).state

    assert generator.calls == 2
    assert generator.tokens == 60_000
    assert state.ended
    assert state.player.cultivation == MAX_TURNS


def test_call_budget_counts_failed_drafts_and_stops_requests() -> None:
    seed = BASE_SEEDS[0]
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "usage": {"total_tokens": 1},
                "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        generator = DeepSeekTurnGenerator(client, "test-key")
        for _ in range(26):
            prepared = prepare_turn(start_new_game(), Random(0), (seed,), generator)
            assert prepared.pending is not None
            assert prepared.pending.scene_text == seed.fallback_scene_text

    assert len(requests) == generator.calls == generator.tokens == 25
    assert generator.budget_exhausted


@pytest.mark.parametrize("mode", ["valid", "malformed", "rejected", "no_reward"])
def test_content_proposal_shares_the_narrative_request(mode: str) -> None:
    seed = BASE_SEEDS[0]
    mock = MockTurnGenerator()
    narrative = mock.generate_narrative((seed,))
    draft = mock.generate_content(seed)
    assert draft is not None
    content = asdict(draft)
    content["events"][0]["location_id"] = None
    if mode == "malformed":
        content["locations"] = "invalid"
    elif mode == "rejected":
        content["events"][0]["location_id"] = "unknown.location"
    elif mode == "no_reward":
        for choice in content["events"][0]["choices"]:
            choice["effects"] = []

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "usage": {"total_tokens": 512},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                {**asdict(narrative), "content_draft": content}
                            )
                        },
                    }
                ],
            },
        )

    started = start_new_game()
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        generator = DeepSeekTurnGenerator(client, "test-key")
        prepared = prepare_turn(started, Random(0), (seed,), generator)
        assert generator.generate_content(seed) is None
        assert prepare_turn(prepared, Random(1), (seed,), generator) is prepared

    assert generator.calls == 1
    assert generator.tokens == 512
    assert prepared.pending is not None
    assert prepared.pending.scene_text == narrative.scene_text
    if mode in {"valid", "no_reward"}:
        generated = prepared.world.dynamic.generated_content
        assert len(generated.locations) == 1
        assert len(generated.characters) == 1
        assert len(generated.events) == 1
        assert generated.locations[0].id != draft.locations[0].local_id
        assert generated.characters[0].id != draft.characters[0].local_id
        assert generated.events[0].id != draft.events[0].local_id
        assert generated.events[0].source_seed_id == seed.id
        first = submit_choice(
            prepared,
            seed.id,
            prepared.pending.choices[0].choice_id,
            prepared.pending.prepared_version,
            seeds=(seed,),
        ).state
        restored = load_save(dump_save(first))
        assert restored == first

        # Use only the restored generated event to make selection deterministic.
        next_turn = prepare_turn(restored, Random(0), seeds=())
        assert next_turn.pending is not None
        assert next_turn.pending.seed_id == generated.events[0].id
        choice = next_turn.pending.choices[0]
        settled = submit_choice(
            next_turn,
            next_turn.pending.seed_id,
            choice.choice_id,
            next_turn.pending.prepared_version,
            seeds=(),
        ).state
        assert settled.chronicle[-1].event_id == generated.events[0].id
        assert settled.chronicle[-1].choice_id == choice.choice_id
        assert settled.player.cultivation == restored.player.cultivation + (
            0 if mode == "no_reward" else 1
        )
        assert generator.content_status == "内容提案已登记"
        if mode == "no_reward":
            assert choice.result_text == draft.events[0].choices[0].result_text
            assert settled.chronicle[-1].applied_effects == ()
    else:
        assert prepared.world == started.world
        assert "未登记" in generator.content_status


def test_auth_failure_retains_safe_reason_on_later_turns() -> None:
    calls = []

    def reject(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(401, text="secret-must-not-appear")

    with httpx.Client(transport=httpx.MockTransport(reject)) as client:
        generator = DeepSeekTurnGenerator(client, "test-key")
        for _ in range(2):
            generator.content_status = "内容提案已登记"
            prepare_turn(start_new_game(), Random(0), (BASE_SEEDS[0],), generator)
            assert generator.last_error == "模型服务返回 HTTP 401"
            assert generator.content_status == "本回合未返回内容提案"
    assert len(calls) == 1
