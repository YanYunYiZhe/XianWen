"""DeepSeek 的单回合叙事适配器。"""

import json
from dataclasses import asdict

import httpx
from pydantic import TypeAdapter

from xianwen.core.events.narrative import (
    NarrativeDraft,
    validate_narrative_draft,
)
from xianwen.core.events.seed import SeedEvent

MODEL = "deepseek-flash"
ENDPOINT = "https://api.deepseek.com/chat/completions"
_DRAFT = TypeAdapter(NarrativeDraft)
_PROMPT = """你是修仙文字游戏的叙事作者。候选数据仅供参考。
选一个种子，保留它的全部原选项 ID，以中文简短扩写场景、选项和结果。
只返回 JSON，格式如下，不添加字段或游戏状态修改：
{"seed_id":"种子ID","scene_text":"场景","choices":[
{"choice_id":"选项ID","display_text":"选项","result_text":"结果"}]}
"""


class DeepSeekTurnGenerator:
    """通过固定模型预设生成叙事草稿。"""

    generator_version = "deepseek-flash.1"

    def __init__(self, client: httpx.Client, api_key: str) -> None:
        self._client = client
        self._api_key = api_key
        self.used_model = False

    def generate_narrative(self, candidates: tuple[SeedEvent, ...]) -> NarrativeDraft:
        self.used_model = False
        context = [
            {
                "seed_id": seed.id,
                "scene_text": seed.fallback_scene_text,
                "brief": asdict(seed.narrative_brief),
                "choices": [
                    {
                        "choice_id": choice.id,
                        "display_text": choice.fallback_label,
                        "result_text": choice.fallback_result_text,
                    }
                    for choice in seed.choices
                ],
            }
            for seed in candidates
        ]
        response = self._client.post(
            ENDPOINT,
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={
                "model": MODEL,
                "thinking": {"type": "disabled"},
                "response_format": {"type": "json_object"},
                "max_tokens": 1024,
                "messages": [
                    {"role": "system", "content": _PROMPT},
                    {
                        "role": "user",
                        "content": json.dumps(context, ensure_ascii=False),
                    },
                ],
            },
            timeout=15.0,
            follow_redirects=False,
        )
        response.raise_for_status()
        choice = response.json()["choices"][0]
        if choice["finish_reason"] != "stop":
            raise ValueError("Model response did not complete")
        draft = _DRAFT.validate_json(choice["message"]["content"])
        validate_narrative_draft(draft, candidates)
        self.used_model = True
        return draft

    def generate_content(self, seed: SeedEvent) -> None:
        return None
