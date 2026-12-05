"""DeepSeek 的单回合叙事适配器。"""

import json
from dataclasses import asdict

import httpx
from pydantic import TypeAdapter, ValidationError

from xianwen.core.events.narrative import (
    NarrativeDraft,
    validate_narrative_draft,
)
from xianwen.core.events.seed import SeedEvent
from xianwen.core.generation.models import ContentGenerationDraft

MODEL = "deepseek-flash"
ENDPOINT = "https://api.deepseek.com/chat/completions"
TOKEN_LIMIT = 60_000
CALL_LIMIT = 25
TOKEN_WARNING = 48_000
_DRAFT = TypeAdapter(NarrativeDraft)
_CONTENT_DRAFT = TypeAdapter(ContentGenerationDraft)
_PROMPT = """你是修仙文字游戏的叙事作者。候选数据仅供参考。
选一个种子，保留它的全部原选项 ID，以中文简短扩写场景、选项和结果。
只返回 JSON，格式如下：
{"seed_id":"种子ID","scene_text":"场景","choices":[
{"choice_id":"选项ID","display_text":"选项","result_text":"结果"}],
"content_draft":null}
若当前故事适合延伸，可把 content_draft 替换成一个符合用户消息中
content_draft_schema 的对象。最多提出一个地点、一个人物和一个事件。
提案及事件的 derived_from_seed_id 必须等于选中的 seed_id。
新实体使用互不重复的临时 ID。事件可引用新人物，location_id 可为空以继承
来源地点限制。新事件写两个简短选项，省略效果与触发条件。
游戏状态修改和正式 ID 由核心负责。无合适提案时保持 null。
"""


class DeepSeekTurnGenerator:
    """通过固定模型预设生成叙事草稿。"""

    generator_version = "deepseek-flash.2"

    def __init__(self, client: httpx.Client, api_key: str) -> None:
        self._client = client
        self._api_key = api_key
        self.calls = 0
        self.tokens = 0
        self._usage_unknown = False
        self.used_model = False
        self._content_draft: ContentGenerationDraft | None = None

    @property
    def budget_exhausted(self) -> bool:
        return (
            self.calls >= CALL_LIMIT
            or self.tokens >= TOKEN_LIMIT
            or self._usage_unknown
        )

    @property
    def budget_warning(self) -> bool:
        return self.tokens >= TOKEN_WARNING

    def generate_narrative(self, candidates: tuple[SeedEvent, ...]) -> NarrativeDraft:
        self.used_model = False
        self._content_draft = None
        if self.budget_exhausted:
            raise ValueError("Model session budget unavailable")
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
        self.calls += 1
        # A request may incur usage even if its response never arrives.
        self._usage_unknown = True
        response = self._client.post(
            ENDPOINT,
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={
                "model": MODEL,
                "thinking": {"type": "disabled"},
                "response_format": {"type": "json_object"},
                "max_tokens": 2048,
                "messages": [
                    {"role": "system", "content": _PROMPT},
                    {
                        "role": "user",
                        "content": json.dumps(
                            {
                                "candidates": context,
                                "content_draft_schema": _CONTENT_DRAFT.json_schema(),
                            },
                            ensure_ascii=False,
                        ),
                    },
                ],
            },
            timeout=15.0,
            follow_redirects=False,
        )
        response.raise_for_status()
        body = response.json()
        tokens = body["usage"]["total_tokens"]
        if type(tokens) is not int or tokens <= 0:
            raise ValueError("Model response has invalid token usage")
        self.tokens += tokens
        self._usage_unknown = False
        choice = body["choices"][0]
        if choice["finish_reason"] != "stop":
            raise ValueError("Model response did not complete")
        payload = json.loads(choice["message"]["content"])
        if not isinstance(payload, dict):
            raise ValueError("Model response must be a JSON object")
        content = payload.pop("content_draft", None)
        draft = _DRAFT.validate_python(payload)
        validate_narrative_draft(draft, candidates)
        if content is not None:
            try:
                self._content_draft = _CONTENT_DRAFT.validate_json(
                    json.dumps(content), strict=True
                )
            except ValidationError:
                # A malformed optional proposal does not invalidate the narrative.
                pass
        self.used_model = True
        return draft

    def generate_content(self, seed: SeedEvent) -> ContentGenerationDraft | None:
        """取出同一次模型响应的提案，由核心验证和登记。"""
        draft = self._content_draft
        self._content_draft = None
        if draft is not None and draft.derived_from_seed_id == seed.id:
            return draft
        return None
