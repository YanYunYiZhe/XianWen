"""用模拟 HTTP 验证真实模型适配器和核心回退。"""

import json
from dataclasses import asdict
from random import Random

import httpx
import pytest

from xianwen.ai.deepseek import DeepSeekTurnGenerator
from xianwen.ai.mock import MockTurnGenerator
from xianwen.core import BASE_SEEDS, prepare_turn, start_new_game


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
                "choices": [{"finish_reason": "stop", "message": {"content": content}}]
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
