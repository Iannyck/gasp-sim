"""Tests of mappings of named sections, fields replaced whole and lists of presets (ADR-0021)."""

import textwrap
from collections.abc import Mapping
from typing import Annotated, Any

import pytest
import yaml
from pydantic import Field
from tests.config.test_nested_components import TRIGGER, Quiet, QuietParameters, Strict
from tests.config.test_nested_components import StrictParameters as StrictTrigger

from gasp_sim.api import (
    Component,
    ComponentParameters,
    ConfigError,
    ConfigSection,
    Hours,
    Preset,
    Registry,
    RunSettings,
    Slot,
    merge,
    parse_config,
)
from gasp_sim.config.base import ReplacedWhole, mapped_section, replaced_whole


class Room(ConfigSection):
    """A room with a trigger of its own."""

    size: int = Field(default=1, ge=1)
    trigger: Annotated[ComponentParameters, Slot(TRIGGER, default="quiet")] = Field(
        description="When the room rings."
    )
    wait_hours: Hours = 0.5


def _rooms() -> Any:
    return {"hall": {"trigger": {"type": "quiet"}}}


def _short_rooms() -> Any:
    return {"hall": {"trigger": "quiet"}}


class Plain(ConfigSection):
    """A section without component."""

    size: int = 1


class House(RunSettings):
    rooms: dict[str, Room] = Field(default_factory=_rooms, description="Rooms, merged by name.")
    kinds: Annotated[dict[str, Room], ReplacedWhole()] = Field(
        default_factory=_rooms, description="Rooms, replaced whole."
    )
    counts: dict[str, int] = Field(default_factory=dict)
    plain: dict[str, Plain] = Field(default_factory=dict)


class Required(RunSettings):
    rooms: dict[str, Room]


class ShortDefault(RunSettings):
    rooms: dict[str, Room] = Field(default_factory=_short_rooms)


def make_registry() -> Registry:
    registry = Registry()
    registry.add_extension_point(TRIGGER)
    registry.register(TRIGGER, Component("quiet", QuietParameters, lambda p: Quiet(p.quiet_hours)))
    registry.register(TRIGGER, Component("strict", StrictTrigger, lambda p: Strict(p.level)))
    registry.add_preset(
        Preset(
            "strict_rooms",
            {
                "rooms": {"a": {"trigger": {"type": "strict", "level": 3}}},
                "kinds": {"a": {"trigger": "quiet", "size": 2}},
            },
        )
    )
    registry.add_preset(Preset("two_days", {"days": 2, "counts": {"x": 1}}))
    registry.add_preset(Preset("five_hours", {"hours": 5}))
    return registry


def load(text: str, schema: type[RunSettings] = House) -> Any:
    return parse_config(textwrap.dedent(text), schema, make_registry()).config


def errors_of(text: str, schema: type[RunSettings] = House) -> list[str]:
    with pytest.raises(ConfigError) as caught:
        parse_config(textwrap.dedent(text), schema, make_registry())
    return [str(issue) for issue in caught.value.errors]


# --------------------------------------------------------------------------- helpers


def test_mapped_section_recognises_mappings_of_named_sections() -> None:
    assert mapped_section(dict[str, Room]) is Room
    assert mapped_section(Mapping[str, Room]) is Room
    assert mapped_section(dict[int, Room]) is None
    assert mapped_section(list[Room]) is None
    assert mapped_section(dict[str, int]) is None
    assert mapped_section(Room) is None


def test_replaced_whole_reads_the_mark_of_a_field() -> None:
    assert replaced_whole(House.model_fields["kinds"])
    assert not replaced_whole(House.model_fields["rooms"])


def test_merge_replaces_whole_only_the_listed_paths() -> None:
    base = {"a": {"x": {"n": 1}}, "b": {"x": {"n": 1}}}
    override = {"a": {"y": {"n": 2}}, "b": {"y": {"n": 2}}}
    assert merge(base, override, whole=[("b",)]) == {
        "a": {"x": {"n": 1}, "y": {"n": 2}},
        "b": {"y": {"n": 2}},
    }


# --------------------------------------------------------------------------- slots in mappings


def test_defaults_of_a_mapping_are_validated_with_its_components() -> None:
    config = load("seed: 1\ndays: 1\n")
    assert config.rooms["hall"].trigger.type == "quiet"
    assert config.rooms["hall"].trigger.quiet_hours == 1.0
    assert config.counts == {}
    assert load("seed: 1\ndays: 1\nplain: {a: {size: 2}}\n").plain["a"].size == 2


def test_the_default_of_a_mapping_writes_components_as_blocks() -> None:
    with pytest.raises(TypeError, match="every component as a block with 'type'"):
        parse_config("seed: 1\ndays: 1\n", ShortDefault, make_registry())


def test_components_inside_items_can_be_written_in_short_form() -> None:
    config = load("seed: 1\ndays: 1\nrooms: {a: {trigger: quiet}, b: {}}\n")
    assert config.rooms["a"].trigger.type == "quiet"
    assert config.rooms["b"].trigger.type == "quiet"
    errors = errors_of("seed: 1\ndays: 1\nrooms: {a: {trigger: strict}}\n")
    assert errors == [
        "rooms → a → trigger → level: required setting is missing; 'trigger: strict' is "
        "written in short form, which needs a default for every setting: write it as a block "
        "with 'type: strict' and this setting"
    ]


def test_errors_inside_items_are_located_and_explained() -> None:
    assert errors_of("seed: 1\ndays: 1\nrooms: {a: {trigger: {type: strict, level: 0}}}\n") == [
        "rooms → a → trigger → level: must be at least 1 (got 0)"
    ]
    assert errors_of("seed: 1\ndays: 1\nrooms: {a: {sise: 2}}\n") == [
        "rooms → a → sise: unknown setting; did you mean 'size'?"
    ]
    assert errors_of("seed: 1\ndays: 1\nrooms: {a: 3}\n") == [
        "rooms → a: must be a group of settings (name: value) (got 3)"
    ]
    assert errors_of("seed: 1\ndays: 1\nrooms: {a: {trigger: loud}}\n") == [
        "rooms → a → trigger: unknown trigger 'loud'; available: quiet, strict"
    ]


def test_durations_inside_items_are_checked_even_when_other_settings_are_invalid() -> None:
    assert errors_of("seed: 1\ndays: 1\nrooms: {a: {wait_hours: 0.01}}\n") == [
        "rooms → a → wait_hours: is shorter than half a 5-minute tick and would be rounded "
        "to 0 (got 0.01)"
    ]
    errors = errors_of("seed: 1\ndays: 1\nrooms: {a: {wait_hours: 0.01, size: 0}, b: 3}\n")
    assert errors == [
        "rooms → a → size: must be at least 1 (got 0)",
        "rooms → b: must be a group of settings (name: value) (got 3)",
        "rooms → a → wait_hours: is shorter than half a 5-minute tick and would be rounded "
        "to 0 (got 0.01)",
    ]


def test_a_required_mapping_must_be_given() -> None:
    assert errors_of("seed: 1\ndays: 1\n", Required) == ["rooms: required setting is missing"]
    config = load("seed: 1\ndays: 1\nrooms: {a: {}}\n", Required)
    assert config.rooms["a"].trigger.type == "quiet"


def test_the_resolved_configuration_writes_components_first_and_loads_again() -> None:
    text = "seed: 1\ndays: 1\nrooms: {a: {size: 2, trigger: {level: 2, type: strict}}}\n"
    loaded = parse_config(text, House, make_registry())
    resolved = loaded.resolved()
    assert list(resolved["rooms"]["a"]["trigger"]) == ["type", "level"]
    again = parse_config(yaml.safe_dump(resolved), House, make_registry())
    assert again.config == loaded.config


# --------------------------------------------------------------------------- presets


def test_a_mapping_is_merged_by_name_over_a_preset() -> None:
    config = load("preset: strict_rooms\nseed: 1\ndays: 1\nrooms: {a: {trigger: {level: 4}}}\n")
    assert config.rooms["a"].trigger.type == "strict"
    assert config.rooms["a"].trigger.level == 4
    config = load("preset: strict_rooms\nseed: 1\ndays: 1\nrooms: {b: {}}\n")
    assert sorted(config.rooms) == ["a", "b"]


def test_a_field_replaced_whole_keeps_only_what_the_file_gives() -> None:
    config = load("preset: strict_rooms\nseed: 1\ndays: 1\nkinds: {b: {trigger: quiet}}\n")
    assert list(config.kinds) == ["b"]
    assert config.kinds["b"].size == 1
    # A block that does not repeat its component does not take it from a replaced field.
    errors = errors_of(
        "preset: strict_rooms\nseed: 1\ndays: 1\nkinds: {a: {trigger: {level: 2}}}\n"
    )
    assert errors == ["kinds → a → trigger: missing 'type': choose a trigger among: quiet, strict"]


def test_presets_of_a_list_apply_in_order() -> None:
    config = load("preset: [two_days, five_hours]\nseed: 1\n")
    # The length of the later preset replaces that of the earlier one, in either unit.
    assert (config.days, config.hours, config.counts) == (None, 5, {"x": 1})
    config = load("preset: [five_hours, two_days]\nseed: 1\n")
    assert (config.days, config.hours) == (2, None)
    config = load("preset: [two_days, strict_rooms]\nseed: 1\nhours: 3\n")
    assert (config.days, config.hours, sorted(config.rooms)) == (None, 3, ["a"])


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("preset: []", ["preset: the list of presets is empty"]),
        (
            "preset: [two_days, two_days]",
            ["preset → 1: preset 'two_days' is already in the list"],
        ),
        (
            "preset: [two_days, other]",
            ["preset → 1: unknown preset 'other'; available: five_hours, strict_rooms, two_days"],
        ),
    ],
)
def test_invalid_lists_of_presets(line: str, expected: list[str]) -> None:
    assert errors_of(f"{line}\nseed: 1\ndays: 1\n") == expected


def test_a_list_of_presets_must_hold_names() -> None:
    errors = errors_of("preset: [two_days, 3]\nseed: 1\ndays: 1\n")
    assert errors == ["preset: must be the name of a preset or a list of preset names (got a list)"]
