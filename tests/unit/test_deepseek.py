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
