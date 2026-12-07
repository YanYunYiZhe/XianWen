"""把 api_version = "2" 的纯数据插件编译成新种子回合的 SeedEvent。

v1 加载器把同一套目录编译成 legacy Event，服务旧网页回合；v2 只产出
SeedEvent，由宿主传进 `prepare_turn(state, rng, seeds)` 的 `seeds`。
文件格式在 v1 基础上增加可选的触发门槛、权重和标签，效果暂时仍只有
`cultivation_delta`，其余效果留给核心扩展后再加。

插件至少要贡献一种内容：事件、人物，或声明了地图面板的界面。地图插件
（ui.json 里 `kind = "map_view"`）因此可以没有 events.toml 和 people.json。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from xianwen.core.events.base_content import BASE_LOCATIONS
from xianwen.core.events.seed import (
    NarrativeBrief,
    SeedChoice,
    SeedEvent,
    StateRequirement,
)
from xianwen.core.state.world_state import StandardEffect
from xianwen.plugins._toml import (
    exact_identifier,
    is_plugin_id,
    read_toml,
    reject_unknown,
    required_text,
)
from xianwen.plugins.errors import PluginLoadError
from xianwen.plugins.models import LoadedSeedPlugin
from xianwen.plugins.people import build_person_plugin, load_people
from xianwen.plugins.ui import MapPlugin, is_map_ui, load_plugin_ui

_EVENT_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_CHOICE_ID = re.compile(r"^[a-z][a-z0-9_]*$")
_PLUGIN_FIELDS = frozenset({"id", "name", "version", "api_version"})
_EVENT_FIELDS = frozenset(
    {
        "id",
        "fallback_scene_text",
        "choices",
        "category",
        "weight",
        "tags",
        "location_ids",
        "time_slots",
        "character_ids",
        "required_state",
    }
)
_CHOICE_FIELDS = frozenset(
    {"id", "fallback_label", "fallback_result_text", "effect", "result_hint"}
)
_EFFECT_FIELDS = frozenset({"cultivation_delta"})
_STATE_FIELDS = frozenset(
    {
        "min_year",
        "max_year",
        "min_cultivation",
        "max_cultivation",
        "required_flags",
        "forbidden_flags",
    }
)
_API_VERSION = "2"
_BASE_LOCATION_IDS = frozenset(location.id for location in BASE_LOCATIONS)
_DEFAULT_CATEGORY = "plugin"
_DEFAULT_TONE = "平实克制"


def load_seed_plugin(
    directory: Path,
    *,
    reserved_event_ids: frozenset[str] = frozenset(),
    location_ids: frozenset[str] | None = None,
) -> LoadedSeedPlugin:
    """校验一个 api_version = "2" 的插件目录并返回种子事件。"""
    folder_name = directory.name
    if not directory.is_dir():
        raise PluginLoadError(folder_name, "plugin path is not a directory")

    manifest = read_toml(directory / "plugin.toml", folder_name)
    plugin_id = _manifest_id(manifest, folder_name)
    plugin = _validate_manifest(manifest, directory, plugin_id)
    version = required_text(plugin["version"], "plugin.version", plugin_id)

    ui = load_plugin_ui(directory, plugin_id=plugin_id, version=version)
    map_declared = is_map_ui(ui)
    events = _load_events(
        directory,
        plugin_id,
        reserved_event_ids,
        required=not map_declared,
    )
    people = load_people(directory, plugin_id=plugin_id)
    person = build_person_plugin(
        ui,
        people,
        plugin_id=plugin_id,
        location_ids=_BASE_LOCATION_IDS if location_ids is None else location_ids,
        event_ids=frozenset(event.id for event in events),
    )
    map_plugin = MapPlugin(ui=ui) if map_declared and ui is not None else None
    if not events and person is None and map_plugin is None:
        raise PluginLoadError(
            plugin_id, "plugin must declare events, people or a map panel"
        )
    return LoadedSeedPlugin(
        id=plugin_id,
        name=required_text(plugin["name"], "plugin.name", plugin_id),
        version=version,
        api_version=_API_VERSION,
        events=events,
        person=person,
        map_plugin=map_plugin,
    )


def _manifest_id(manifest: dict[str, Any], folder_name: str) -> str:
    plugin = manifest.get("plugin")
    if not isinstance(plugin, dict):
        return folder_name
    plugin_id = plugin.get("id")
    if isinstance(plugin_id, str) and plugin_id.strip():
        return plugin_id
    return folder_name


def _validate_manifest(
    manifest: dict[str, Any],
    directory: Path,
    plugin_id: str,
) -> dict[str, Any]:
    reject_unknown(set(manifest), {"plugin"}, "plugin.toml", plugin_id)
    plugin = manifest.get("plugin")
    if not isinstance(plugin, dict):
        raise PluginLoadError(plugin_id, "plugin.toml must contain [plugin]")
    reject_unknown(set(plugin), _PLUGIN_FIELDS, "[plugin]", plugin_id)
    for field_name in ("id", "name", "version", "api_version"):
        if field_name not in plugin:
            raise PluginLoadError(plugin_id, f"missing plugin.{field_name}")

    declared_id = plugin["id"]
    if not is_plugin_id(declared_id):
        raise PluginLoadError(plugin_id, "plugin.id is not a valid namespace")
    if directory.name != declared_id:
        raise PluginLoadError(plugin_id, "directory name must equal plugin.id")

    required_text(plugin["name"], "plugin.name", plugin_id)
    required_text(plugin["version"], "plugin.version", plugin_id)
    api_version = plugin["api_version"]
    if api_version != _API_VERSION or not isinstance(api_version, str):
        raise PluginLoadError(plugin_id, 'plugin.api_version must be "2"')
    return plugin


def _load_events(
    directory: Path,
    plugin_id: str,
    reserved_event_ids: frozenset[str],
    *,
    required: bool,
) -> tuple[SeedEvent, ...]:
    """读取 content/events.toml；地图插件可以整份文件都不存在。"""
    events_path = directory / "content" / "events.toml"
    if not events_path.is_file():
        if not required:
            return ()
        raise PluginLoadError(plugin_id, "missing events.toml")
    document = read_toml(events_path, plugin_id)
    reject_unknown(set(document), {"events"}, "events.toml", plugin_id)
    raw_events = document.get("events")
    if not isinstance(raw_events, list):
        if not required:
            return ()
        raise PluginLoadError(plugin_id, "events.toml must contain at least one event")
    if not raw_events:
        if not required:
            return ()
        raise PluginLoadError(plugin_id, "events.toml must contain at least one event")

    events: list[SeedEvent] = []
    seen_event_ids = set(reserved_event_ids)
    for raw_event in raw_events:
        if not isinstance(raw_event, dict):
            raise PluginLoadError(plugin_id, "event must be a table")
        event = _validate_event(raw_event, plugin_id)
        if event.id in seen_event_ids:
            raise PluginLoadError(plugin_id, f"duplicate event id {event.id}")
        seen_event_ids.add(event.id)
        events.append(event)
    return tuple(events)


def _validate_event(raw_event: dict[str, Any], plugin_id: str) -> SeedEvent:
    reject_unknown(set(raw_event), _EVENT_FIELDS, "event", plugin_id)
    for field_name in ("id", "fallback_scene_text", "choices"):
        if field_name not in raw_event:
            raise PluginLoadError(plugin_id, f"missing event.{field_name}")

    event_id = exact_identifier(raw_event["id"], "event.id", plugin_id)
    prefix, separator, event_name = event_id.partition(".")
    if (
        separator != "."
        or "." in event_name
        or prefix != plugin_id
        or not _EVENT_NAME.fullmatch(event_name)
    ):
        raise PluginLoadError(
            plugin_id,
            f"event id {event_id} is outside namespace {plugin_id}",
        )

    scene_text = required_text(
        raw_event["fallback_scene_text"],
        "event.fallback_scene_text",
        plugin_id,
    )
    category = _optional_text(
        raw_event, "category", _DEFAULT_CATEGORY, "event.category", plugin_id
    )
    weight = _weight(raw_event.get("weight", 1), plugin_id)
    tags = _text_tuple(raw_event.get("tags", ()), "event.tags", plugin_id)
    location_ids = _text_tuple(
        raw_event.get("location_ids", ()), "event.location_ids", plugin_id
    )
    time_slots = _text_tuple(
        raw_event.get("time_slots", ()), "event.time_slots", plugin_id
    )
    character_ids = _text_tuple(
        raw_event.get("character_ids", ()), "event.character_ids", plugin_id
    )
    required_state = _required_state(raw_event.get("required_state"), plugin_id)
    choices = _validate_choices(raw_event["choices"], plugin_id)

    try:
        return SeedEvent(
            id=event_id,
            category=category,
            fallback_scene_text=scene_text,
            ai_prompt=scene_text,
            narrative_brief=NarrativeBrief(
                premise=scene_text,
                tone=_DEFAULT_TONE,
                required_beats=(),
                allowed_improvisation=(),
                forbidden_content=(),
            ),
            choices=choices,
            weight=weight,
            location_ids=location_ids,
            time_slots=time_slots,
            required_state=required_state,
            source_plugin_id=plugin_id,
            character_ids=character_ids,
            tags=tags,
        )
    except ValueError as exc:
        raise PluginLoadError(plugin_id, str(exc)) from exc


def _validate_choices(raw_choices: object, plugin_id: str) -> tuple[SeedChoice, ...]:
    if not isinstance(raw_choices, list) or not 2 <= len(raw_choices) <= 4:
        raise PluginLoadError(plugin_id, "event must contain 2 to 4 choices")

    choices: list[SeedChoice] = []
    seen_choice_ids: set[str] = set()
    for raw_choice in raw_choices:
        if not isinstance(raw_choice, dict):
            raise PluginLoadError(plugin_id, "choice must be a table")
        reject_unknown(set(raw_choice), _CHOICE_FIELDS, "choice", plugin_id)
        for field_name in (
            "id",
            "fallback_label",
            "fallback_result_text",
            "effect",
        ):
            if field_name not in raw_choice:
                raise PluginLoadError(plugin_id, f"missing choice.{field_name}")

        choice_id = exact_identifier(raw_choice["id"], "choice.id", plugin_id)
        if not _CHOICE_ID.fullmatch(choice_id):
            raise PluginLoadError(plugin_id, f"choice id {choice_id} is invalid")
        if choice_id in seen_choice_ids:
            raise PluginLoadError(plugin_id, f"duplicate choice id {choice_id}")
        seen_choice_ids.add(choice_id)

        fallback_result_text = required_text(
            raw_choice["fallback_result_text"],
            "choice.fallback_result_text",
            plugin_id,
        )
        result_hint = _optional_text(
            raw_choice,
            "result_hint",
            fallback_result_text,
            "choice.result_hint",
            plugin_id,
        )
        choices.append(
            SeedChoice(
                id=choice_id,
                fallback_label=required_text(
                    raw_choice["fallback_label"],
                    "choice.fallback_label",
                    plugin_id,
                ),
                result_hint=result_hint,
                fallback_result_text=fallback_result_text,
                effects=_effects(raw_choice["effect"], plugin_id),
            )
        )
    return tuple(choices)


def _effects(raw_effect: object, plugin_id: str) -> tuple[StandardEffect, ...]:
    if not isinstance(raw_effect, dict):
        raise PluginLoadError(plugin_id, "choice.effect must be a table")
    reject_unknown(set(raw_effect), _EFFECT_FIELDS, "effect", plugin_id)
    if "cultivation_delta" not in raw_effect:
        raise PluginLoadError(plugin_id, "missing effect.cultivation_delta")
    delta = raw_effect["cultivation_delta"]
    if isinstance(delta, bool) or not isinstance(delta, int):
        raise PluginLoadError(plugin_id, "effect.cultivation_delta must be an integer")
    return (StandardEffect(effect_type="cultivation_delta", amount=delta),)


def _required_state(raw_state: object, plugin_id: str) -> StateRequirement | None:
    if raw_state is None:
        return None
    if not isinstance(raw_state, dict):
        raise PluginLoadError(plugin_id, "event.required_state must be a table")
    reject_unknown(
        set(raw_state),
        _STATE_FIELDS,
        "event.required_state",
        plugin_id,
    )

    kwargs: dict[str, Any] = {}
    for field_name in (
        "min_year",
        "max_year",
        "min_cultivation",
        "max_cultivation",
    ):
        if field_name not in raw_state:
            continue
        value = raw_state[field_name]
        if isinstance(value, bool) or not isinstance(value, int):
            raise PluginLoadError(
                plugin_id,
                f"event.required_state.{field_name} must be an integer",
            )
        kwargs[field_name] = value
    for field_name in ("required_flags", "forbidden_flags"):
        if field_name not in raw_state:
            continue
        kwargs[field_name] = _text_tuple(
            raw_state[field_name],
            f"event.required_state.{field_name}",
            plugin_id,
        )
    try:
        return StateRequirement(**kwargs)
    except ValueError as exc:
        raise PluginLoadError(plugin_id, str(exc)) from exc


def _optional_text(
    raw: dict[str, Any],
    key: str,
    default: str,
    path: str,
    plugin_id: str,
) -> str:
    if key not in raw:
        return default
    return required_text(raw[key], path, plugin_id)


def _text_tuple(
    value: object,
    field_name: str,
    plugin_id: str,
) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        raise PluginLoadError(plugin_id, f"{field_name} must be a list")
    items = tuple(required_text(item, field_name, plugin_id) for item in value)
    if len(set(items)) != len(items):
        raise PluginLoadError(plugin_id, f"{field_name} must not contain duplicates")
    return items


def _weight(value: object, plugin_id: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise PluginLoadError(plugin_id, "event.weight must be a non-negative integer")
    return value
