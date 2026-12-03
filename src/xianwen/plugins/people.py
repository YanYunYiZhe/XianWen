"""人物、行动和通用界面的声明校验。"""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from xianwen.plugins.errors import PluginLoadError

Key = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Positive = Annotated[int, Field(gt=0)]
NonNegative = Annotated[int, Field(ge=0)]

PUBLIC_TEXT_FIELDS = frozenset({"name", "subtitle", "location_name"})
PUBLIC_INT_FIELDS = frozenset({"affinity"})
_PANEL_KEYS = frozenset({"plugin_id", "panel_id", "state_version"})


class Declaration(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class Person(Declaration):
    id: Text
    name: Text
    subtitle: Text
    location_id: Text
    state_defaults: dict[Key, int] = Field(default_factory=dict)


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


Condition = Annotated[
    AtLocation | DifferentYear | BelowLimit, Field(discriminator="kind")
]


class Increment(Declaration):
    kind: Literal["increment_int"]
    key: Key
    amount: int


class SetYear(Declaration):
    kind: Literal["set_current_year"]
    key: Key


Update = Annotated[Increment | SetYear, Field(discriminator="kind")]


class PersonAction(Declaration):
    id: Key
    target_ids: tuple[Text, ...] = Field(min_length=1)
    conditions: tuple[Condition, ...]
    updates: tuple[Update, ...] = Field(min_length=1)
    result_text: Text


class People(Declaration):
    state_schema: Positive
    characters: tuple[Person, ...] = Field(min_length=1)
    state_defaults: dict[Key, int]
    actions: tuple[PersonAction, ...]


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
    items_key: Key
    primary_key: Key
    secondary_key: Key
    fields: tuple[PanelField, ...] = Field(max_length=8)
    actions: tuple[Button, ...] = Field(max_length=6)


class PluginUI(Declaration):
    plugin_id: Text
    plugin_version: Text
    api_version: Literal["2"]
    entry: Entry
    panel: Panel


class PersonPlugin(Declaration):
    people: People
    ui: PluginUI


def load_person_plugin(
    directory: Path,
    *,
    plugin_id: str,
    version: str,
    location_ids: frozenset[str],
) -> PersonPlugin | None:
    """人物扩展由一对可选文件组成，声明错误时整包加载失败。"""
    people_file = directory / "content" / "people.json"
    ui_file = directory / "ui.json"
    try:
        if not people_file.exists() and not ui_file.exists():
            return None
        people = People.model_validate_json(people_file.read_bytes())
        ui = PluginUI.model_validate_json(ui_file.read_bytes())
    except OSError as exc:
        raise PluginLoadError(plugin_id, "cannot read people.json or ui.json") from exc
    except ValidationError as exc:
        first = exc.errors(include_input=False)[0]
        field = ".".join(map(str, first["loc"]))
        raise PluginLoadError(
            plugin_id, f"invalid person declaration: {field}: {first['msg']}"
        ) from exc

    if ui.plugin_id != plugin_id or ui.plugin_version != version:
        raise PluginLoadError(plugin_id, "ui metadata does not match plugin.toml")
    _validate_people(people, plugin_id, location_ids)
    _validate_panel(ui, people, plugin_id)
    return PersonPlugin(people=people, ui=ui)


def _validate_people(
    people: People, plugin_id: str, location_ids: frozenset[str]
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

    for action in people.actions:
        targets = set(action.target_ids)
        if not targets <= character_ids or len(targets) != len(action.target_ids):
            raise PluginLoadError(plugin_id, f"invalid targets for action: {action.id}")
        required_keys = {update.key for update in action.updates}
        required_keys.update(
            condition.key
            for condition in action.conditions
            if not isinstance(condition, AtLocation)
        )
        if not required_keys <= state_keys:
            raise PluginLoadError(
                plugin_id, f"unknown state field in action: {action.id}"
            )

    year_fields = {
        condition.key
        for action in people.actions
        for condition in action.conditions
        if isinstance(condition, DifferentYear)
    }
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


def _validate_panel(ui: PluginUI, people: People, plugin_id: str) -> None:
    panel = ui.panel
    if panel.id != ui.entry.id or panel.items_key in _PANEL_KEYS:
        raise PluginLoadError(plugin_id, "invalid panel id or items_key")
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
                or field.key not in people.state_defaults
            ):
                raise PluginLoadError(plugin_id, f"invalid meter field: {field.key}")
            values = (
                person.state_defaults.get(field.key, people.state_defaults[field.key])
                for person in people.characters
            )
            if any(not 0 <= value <= field.max for value in values):
                raise PluginLoadError(
                    plugin_id, f"meter default out of range: {field.key}"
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
