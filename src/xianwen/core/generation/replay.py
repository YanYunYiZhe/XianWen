"""从已登记生成内容还原 SeedEvent，供后续回合进入候选池。"""

import json

from xianwen.core.events.seed import (
    Condition,
    NarrativeBrief,
    SeedEvent,
    StateRequirement,
)
from xianwen.core.generation.validation import (
    ValidatedChoice,
    ValidatedEvent,
    validated_event_to_seed_event,
)
from xianwen.core.state.world_state import GeneratedContentRecord, StandardEffect


def seed_event_from_generated_record(record: GeneratedContentRecord) -> SeedEvent:
    """把 GeneratedContentStore 中的事件记录还原为统一 SeedEvent。"""
    if record.kind != "event":
        raise ValueError(f"generated content kind must be event, got {record.kind!r}")
    data = _require_dict(json.loads(record.definition))
    return validated_event_to_seed_event(_validated_event_from_dict(data))


def _validated_event_from_dict(data: dict[str, object]) -> ValidatedEvent:
    """还原 commit 时 json.dumps(asdict(ValidatedEvent)) 的结构。"""
    brief_data = _require_dict(data["narrative_brief"])
    required_state_raw = data["required_state"]
    choices_raw = data["choices"]
    if not isinstance(choices_raw, list):
        raise ValueError("validated event choices must be a list")
    conditions_raw = data["conditions"]
    if not isinstance(conditions_raw, list):
        raise ValueError("validated event conditions must be a list")

    return ValidatedEvent(
        event_id=_require_str(data["event_id"]),
        derived_from_seed_id=_require_str(data["derived_from_seed_id"]),
        title=_require_str(data["title"]),
        scene_text=_require_str(data["scene_text"]),
        location_id=_optional_str(data["location_id"]),
        character_ids=_str_tuple(data["character_ids"]),
        choices=tuple(
            _validated_choice_from_dict(_require_dict(item)) for item in choices_raw
        ),
        category=_require_str(data["category"]),
        worldline_id=_optional_str(data["worldline_id"]),
        stage=_optional_str(data["stage"]),
        conditions=tuple(
            Condition(
                kind=_require_str(item["kind"]),
                target=_require_str(item["target"]),
                operator=_require_str(item["operator"]),
                value=_condition_value(item["value"]),
            )
            for item in (_require_dict(raw) for raw in conditions_raw)
        ),
        weight=_require_int(data["weight"]),
        location_ids=_str_tuple(data["location_ids"]),
        time_slots=_str_tuple(data["time_slots"]),
        required_state=(
            None
            if required_state_raw is None
            else _state_requirement_from_dict(_require_dict(required_state_raw))
        ),
        fallback_scene_text=_require_str(data["fallback_scene_text"]),
        ai_prompt=_require_str(data["ai_prompt"]),
        narrative_brief=NarrativeBrief(
            premise=_require_str(brief_data["premise"]),
            tone=_require_str(brief_data["tone"]),
            required_beats=_str_tuple(brief_data["required_beats"]),
            allowed_improvisation=_str_tuple(brief_data["allowed_improvisation"]),
            forbidden_content=_str_tuple(brief_data["forbidden_content"]),
        ),
    )


def _validated_choice_from_dict(data: dict[str, object]) -> ValidatedChoice:
    effects_raw = data["effects"]
    if not isinstance(effects_raw, list):
        raise ValueError("validated choice effects must be a list")
    return ValidatedChoice(
        choice_id=_require_str(data["choice_id"]),
        label=_require_str(data["label"]),
        result_text=_require_str(data["result_text"]),
        result_hint=_require_str(data["result_hint"]),
        effects=tuple(
            StandardEffect(
                effect_type=_require_str(item["effect_type"]),
                target_id=_optional_str(item["target_id"]),
                amount=_optional_int(item["amount"]),
                value=_json_scalar(item["value"]),
            )
            for item in (_require_dict(raw) for raw in effects_raw)
        ),
    )


def _state_requirement_from_dict(data: dict[str, object]) -> StateRequirement:
    return StateRequirement(
        min_year=_optional_int(data["min_year"]),
        max_year=_optional_int(data["max_year"]),
        min_cultivation=_optional_int(data["min_cultivation"]),
        max_cultivation=_optional_int(data["max_cultivation"]),
        required_flags=_str_tuple(data["required_flags"]),
        forbidden_flags=_str_tuple(data["forbidden_flags"]),
    )


def _require_dict(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError("expected object mapping")
    return value


def _str_tuple(value: object) -> tuple[str, ...]:
    return tuple(_require_str(item) for item in _require_list(value))


def _require_list(value: object) -> list[object]:
    if not isinstance(value, list):
        raise ValueError("expected list")
    return value


def _require_str(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("expected string")
    return value


def _require_int(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError("expected int")
    return value


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    return _require_str(value)


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    return _require_int(value)


def _condition_value(value: object) -> str | int | bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return value
    raise ValueError("condition value must be str, int or bool")


def _json_scalar(value: object) -> str | int | bool | None:
    if value is None:
        return None
    return _condition_value(value)
