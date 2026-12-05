"""人物、行动和通用界面的声明校验。"""

from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from xianwen.plugins.errors import PluginLoadError

Key = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Positive = Annotated[int, Field(gt=0)]
NonNegative = Annotated[int, Field(ge=0)]
StateValue = int | str | bool

PUBLIC_TEXT_FIELDS = frozenset({"name", "subtitle", "location_name"})
PUBLIC_STATE_TEXT_FIELDS = frozenset({"quest_status"})
PUBLIC_INT_FIELDS = frozenset({"affinity"})
_PANEL_KEYS = frozenset({"plugin_id", "panel_id", "state_version"})


class Declaration(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class Person(Declaration):
    id: Text
    name: Text
    subtitle: Text
    location_id: Text
    state_defaults: dict[Key, StateValue] = Field(default_factory=dict)


class AtLocation(Declaration):
    kind: Literal["at_target_location"]
    reason: Text


class DifferentYear(Declaration):
    kind: Literal["state_year_ne"]
    key: Key
    reason: Text


class BelowLimit(Declaration):
    kind: Literal["state_int_lt"]
    key: Key
    value: int
    reason: Text


class AtLeast(Declaration):
    kind: Literal["state_int_gte"]
    key: Key
    value: int
    reason: Text


class StringEquals(Declaration):
    kind: Literal["state_str_eq"]
    key: Key
    value: Text
    reason: Text


class BoolEquals(Declaration):
    kind: Literal["state_bool_eq"]
    key: Key
    value: bool
    reason: Text


class YearAtLeast(Declaration):
    kind: Literal["year_gte"]
    value: Positive
    reason: Text


Condition = Annotated[
    AtLocation
    | DifferentYear
    | BelowLimit
    | AtLeast
    | StringEquals
    | BoolEquals
    | YearAtLeast,
    Field(discriminator="kind"),
]


class Increment(Declaration):
    kind: Literal["increment_int"]
    key: Key
    amount: int


class SetYear(Declaration):
    kind: Literal["set_current_year"]
    key: Key


class SetString(Declaration):
    kind: Literal["set_str"]
    key: Key
    value: Text


class SetBool(Declaration):
    kind: Literal["set_bool"]
    key: Key
    value: bool


Update = Annotated[
    Increment | SetYear | SetString | SetBool, Field(discriminator="kind")
]


class CultivationReward(Declaration):
    effect_type: Literal["cultivation_delta"]
    amount: Annotated[int, Field(ge=1, le=2)]


class PersonAction(Declaration):
    id: Key
    target_ids: tuple[Text, ...] = Field(min_length=1)
    conditions: tuple[Condition, ...]
    updates: tuple[Update, ...] = Field(min_length=1)
    result_text: Text
    standard_effects: tuple[CultivationReward, ...] = Field(default=(), max_length=1)


class EventGate(Declaration):
    event_id: Text
    target_id: Text
    conditions: tuple[Condition, ...] = Field(min_length=1)


class People(Declaration):
    state_schema: Positive
    characters: tuple[Person, ...] = Field(min_length=1)
    state_defaults: dict[Key, StateValue]
    actions: tuple[PersonAction, ...]
    event_gates: tuple[EventGate, ...] = ()


class Entry(Declaration):
    id: Key
    label: Text
    slot: Literal["game.navigation"]
    order: NonNegative = 100


class TextField(Declaration):
    key: Key
    label: Text
    kind: Literal["text"]


class MeterField(Declaration):
    key: Key
    label: Text
    kind: Literal["meter"]
    max: Positive


PanelField = Annotated[TextField | MeterField, Field(discriminator="kind")]


class Button(Declaration):
    id: Key
    label: Text
    style: Literal["primary", "secondary"]


class Panel(Declaration):
    id: Key
    title: Text
    kind: Literal["list_detail"]
    provider: Literal["person", "core.map"] = "person"
    items_key: Key
    primary_key: Key
    secondary_key: Key | None = None
    fields: tuple[PanelField, ...] = Field(max_length=8)
    actions: tuple[Button, ...] = Field(max_length=6)


class PluginUI(Declaration):
    plugin_id: Text
    plugin_version: Text
    api_version: Literal["2"]
    entry: Entry
    panel: Panel


class PersonPlugin(Declaration):
    people: People | None
    ui: PluginUI


def load_person_plugin(
    directory: Path,
    *,
    plugin_id: str,
    version: str,
    location_ids: frozenset[str],
    event_ids: frozenset[str],
) -> PersonPlugin | None:
    """人物扩展由一对可选文件组成，声明错误时整包加载失败。"""
    people_file = directory / "content" / "people.json"
    ui_file = directory / "ui.json"
    if not people_file.exists() and not ui_file.exists():
        return None
    if not ui_file.exists():
        raise PluginLoadError(plugin_id, "missing ui.json")
    ui = _read_declaration(PluginUI, ui_file, plugin_id)
    people = (
        _read_declaration(People, people_file, plugin_id)
        if people_file.exists()
        else None
    )

    if ui.plugin_id != plugin_id or ui.plugin_version != version:
        raise PluginLoadError(plugin_id, "ui metadata does not match plugin.toml")
    if people is None:
        if ui.panel.provider != "core.map":
            raise PluginLoadError(plugin_id, "missing content/people.json")
    else:
        if ui.panel.provider != "person":
            raise PluginLoadError(plugin_id, "core.map panel cannot declare people")
        _validate_people(people, plugin_id, location_ids, event_ids)
    _validate_panel(ui, people, plugin_id)
    return PersonPlugin(people=people, ui=ui)


def _read_declaration(model: type[Any], path: Path, plugin_id: str) -> Any:
    """读取单个声明文件，把缺失和格式错误拆成可定位的消息。"""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise PluginLoadError(plugin_id, f"cannot read {path.name}") from exc
    try:
        return model.model_validate_json(raw)
    except ValidationError as exc:
        first = exc.errors(include_input=False)[0]
        field = ".".join(map(str, first["loc"]))
        raise PluginLoadError(
            plugin_id, f"invalid person declaration: {field}: {first['msg']}"
        ) from exc


def _validate_people(
    people: People,
    plugin_id: str,
    location_ids: frozenset[str],
    event_ids: frozenset[str],
) -> None:
    character_ids = {person.id for person in people.characters}
    _check_unique(len(character_ids), len(people.characters), "character", plugin_id)
    _check_unique(
        len({action.id for action in people.actions}),
        len(people.actions),
        "action",
        plugin_id,
    )
    state_keys = people.state_defaults.keys()
    for person in people.characters:
        prefix, dot, name = person.id.partition(".")
        if (
            prefix != plugin_id
            or not dot
            or not name.isidentifier()
            or not name.isascii()
        ):
            raise PluginLoadError(plugin_id, f"invalid character id: {person.id}")
        if person.location_id not in location_ids:
            raise PluginLoadError(plugin_id, f"unknown location: {person.location_id}")
        if not person.state_defaults.keys() <= state_keys:
            raise PluginLoadError(plugin_id, "unknown per-character state field")
        for key, value in person.state_defaults.items():
            if type(value) is not type(people.state_defaults[key]):
                raise PluginLoadError(
                    plugin_id, f"invalid per-character state type: {key}"
                )

    reward_flags: set[str] = set()
    for action in people.actions:
        targets = set(action.target_ids)
        if not targets <= character_ids or len(targets) != len(action.target_ids):
            raise PluginLoadError(plugin_id, f"invalid targets for action: {action.id}")
        _validate_state_operations(people, plugin_id, action.conditions, action.updates)
        if action.standard_effects:
            unclaimed = {
                condition.key
                for condition in action.conditions
                if isinstance(condition, BoolEquals) and not condition.value
            }
            claim_keys = {
                update.key
                for update in action.updates
                if isinstance(update, SetBool) and update.value
            }
            protected = unclaimed & claim_keys
            if not protected:
                raise PluginLoadError(
                    plugin_id, "reward requires a false-to-true claim flag"
                )
            reward_flags.update(protected)

    if any(
        isinstance(update, SetBool) and not update.value and update.key in reward_flags
        for action in people.actions
        for update in action.updates
    ):
        raise PluginLoadError(plugin_id, "reward claim flags cannot be reset")

    gated_ids = {gate.event_id for gate in people.event_gates}
    _check_unique(len(gated_ids), len(people.event_gates), "event gate", plugin_id)
    for gate in people.event_gates:
        if gate.event_id not in event_ids or gate.target_id not in character_ids:
            raise PluginLoadError(plugin_id, "invalid event gate reference")
        _validate_state_operations(people, plugin_id, gate.conditions, ())

    year_fields = {
        condition.key
        for action in people.actions
        for condition in action.conditions
        if isinstance(condition, DifferentYear)
    }
    year_fields.update(
        condition.key
        for gate in people.event_gates
        for condition in gate.conditions
        if isinstance(condition, DifferentYear)
    )
    year_fields.update(
        update.key
        for action in people.actions
        for update in action.updates
        if isinstance(update, SetYear)
    )
    counter_fields = PUBLIC_INT_FIELDS | {
        update.key
        for action in people.actions
        for update in action.updates
        if isinstance(update, Increment)
    }
    conflicts = sorted(year_fields & counter_fields)
    if conflicts:
        raise PluginLoadError(
            plugin_id, f"year fields cannot be counters: {', '.join(conflicts)}"
        )


def _validate_state_operations(
    people: People,
    plugin_id: str,
    conditions: tuple[Condition, ...],
    updates: tuple[Update, ...],
) -> None:
    for operation in (*conditions, *updates):
        if isinstance(operation, (AtLocation, YearAtLeast)):
            continue
        expected: type[int] | type[str] | type[bool] = int
        if isinstance(operation, (SetString, StringEquals)):
            expected = str
        elif isinstance(operation, (SetBool, BoolEquals)):
            expected = bool
        if operation.key not in people.state_defaults:
            raise PluginLoadError(plugin_id, f"unknown state field: {operation.key}")
        if type(people.state_defaults[operation.key]) is not expected:
            raise PluginLoadError(plugin_id, f"mistyped state field: {operation.key}")


def _validate_panel(ui: PluginUI, people: People | None, plugin_id: str) -> None:
    panel = ui.panel
    if panel.id != ui.entry.id or panel.items_key in _PANEL_KEYS:
        raise PluginLoadError(plugin_id, "invalid panel id or items_key")
    if people is None:
        if any(isinstance(field, MeterField) for field in panel.fields):
            raise PluginLoadError(plugin_id, "core.map panel fields must be text")
        _check_unique(
            len({field.key for field in panel.fields}),
            len(panel.fields),
            "field",
            plugin_id,
        )
        return
    if panel.secondary_key is None:
        raise PluginLoadError(plugin_id, "person panel requires secondary_key")
    if {panel.primary_key, panel.secondary_key} - PUBLIC_TEXT_FIELDS:
        raise PluginLoadError(plugin_id, "invalid public title or subtitle field")
    _check_unique(
        len({field.key for field in panel.fields}),
        len(panel.fields),
        "field",
        plugin_id,
    )
    for field in panel.fields:
        if isinstance(field, MeterField):
            if (
                field.key not in PUBLIC_INT_FIELDS
                or type(people.state_defaults.get(field.key)) is not int
            ):
                raise PluginLoadError(plugin_id, f"invalid meter field: {field.key}")
            values = (
                person.state_defaults.get(field.key, people.state_defaults[field.key])
                for person in people.characters
            )
            if any(
                type(value) is not int or not 0 <= value <= field.max
                for value in values
            ):
                raise PluginLoadError(
                    plugin_id, f"meter default out of range: {field.key}"
                )
        elif field.key in PUBLIC_STATE_TEXT_FIELDS:
            if not isinstance(people.state_defaults.get(field.key), str):
                raise PluginLoadError(
                    plugin_id, f"invalid state text field: {field.key}"
                )
        elif field.key not in PUBLIC_TEXT_FIELDS:
            raise PluginLoadError(plugin_id, f"invalid text field: {field.key}")

    button_ids = {button.id for button in panel.actions}
    _check_unique(len(button_ids), len(panel.actions), "button", plugin_id)
    if button_ids - {action.id for action in people.actions}:
        raise PluginLoadError(plugin_id, "panel has an unknown action")


def _check_unique(distinct: int, count: int, field: str, plugin_id: str) -> None:
    if distinct != count:
        raise PluginLoadError(plugin_id, f"duplicate {field} id")
