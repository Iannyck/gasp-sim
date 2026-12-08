"""Tests of short forms and of components inside components (ADR-0018)."""

import textwrap
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated, Any, Protocol, runtime_checkable

import pytest
from pydantic import Field

from gasp_sim.api import (
    Component,
    ComponentParameters,
    ConfigError,
    ConfigSection,
    ExtensionPoint,
    Hours,
    Preset,
    Registry,
    RunSettings,
    Slot,
    bind_schema,
    config_json_schema,
    parse_config,
)

# --------------------------------------------------------------------------- test model


@runtime_checkable
class Trigger(Protocol):
    def fires(self, quiet_hours: float) -> bool: ...


@runtime_checkable
class Alarm(Protocol):
    def ring(self, quiet_hours: float) -> str: ...


TRIGGER: ExtensionPoint[Trigger] = ExtensionPoint("trigger", Trigger, summary="When to ring.")
ALARM: ExtensionPoint[Alarm] = ExtensionPoint("alarm", Alarm, summary="What rings.")


class QuietParameters(ComponentParameters):
    """Fire after some quiet time."""

    quiet_hours: Hours = Field(default=1.0, gt=0)
    threshold: float = Field(default=0.5, ge=0, le=1)


class StrictParameters(ComponentParameters):
    """Fire at a level that must be given."""

    level: int = Field(ge=1)


class DogParameters(ComponentParameters):
    """A dog that rings when its trigger fires."""

    trigger: Annotated[ComponentParameters, Slot(TRIGGER, default="quiet")] = Field(
        description="When the dog rings."
    )
    celebrate_hours: Hours = 0.5
    mood: str = "happy"


class NoneParameters(ComponentParameters):
    """No alarm."""


@dataclass(frozen=True)
class Quiet:
    quiet_hours: float

    def fires(self, quiet_hours: float) -> bool:
        return quiet_hours >= self.quiet_hours


@dataclass(frozen=True)
class Strict:
    level: int

    def fires(self, quiet_hours: float) -> bool:
        return quiet_hours >= self.level


@dataclass(frozen=True)
class Dog:
    trigger: Trigger
    mood: str

    def ring(self, quiet_hours: float) -> str:
        return f"woof ({self.mood})" if self.trigger.fires(quiet_hours) else ""


@dataclass(frozen=True)
class Silent:
    def ring(self, quiet_hours: float) -> str:
        return ""


def make_dog(parameters: DogParameters, components: Mapping[str, Any]) -> Dog:
    return Dog(components["trigger"], parameters.mood)


def make_registry() -> Registry:
    registry = Registry()
    registry.add_extension_point(TRIGGER)
    registry.add_extension_point(ALARM)
    registry.register(TRIGGER, Component("quiet", QuietParameters, lambda p: Quiet(p.quiet_hours)))
    registry.register(TRIGGER, Component("strict", StrictParameters, lambda p: Strict(p.level)))
    registry.register(ALARM, Component("dog", DogParameters, make_dog))
    registry.register(ALARM, Component("none", NoneParameters, lambda p: Silent()))
    registry.add_preset(
        Preset(
            "calm_dog",
            {"alarm": {"type": "dog", "trigger": {"type": "strict", "level": 3}, "mood": "calm"}},
        )
    )
    registry.add_preset(Preset("no_alarm", {"alarm": "none"}))
    return registry


class Settings(RunSettings):
    """Configuration of the test model."""

    alarm: Annotated[ComponentParameters, Slot(ALARM, default="dog")]


MINIMAL = "seed: 1\ndays: 1\n"


def parse(text: str) -> Any:
    return parse_config(textwrap.dedent(text), Settings, make_registry())


def errors_of(text: str) -> list[str]:
    with pytest.raises(ConfigError) as caught:
        parse(text)
    return [str(issue) for issue in caught.value.errors]


# --------------------------------------------------------------------------- components inside


def test_default_components_inside_components() -> None:
    loaded = parse(MINIMAL)
    assert loaded.resolved()["alarm"] == {
        "type": "dog",
        "trigger": {"type": "quiet", "quiet_hours": 1.0, "threshold": 0.5},
        "celebrate_hours": 0.5,
        "mood": "happy",
    }
    # The name of each component comes first, as people write it.
    assert list(loaded.resolved()["alarm"]) == ["type", "trigger", "celebrate_hours", "mood"]
    assert next(iter(loaded.resolved()["alarm"]["trigger"])) == "type"


def test_a_component_inside_a_component_is_chosen_by_type() -> None:
    loaded = parse(MINIMAL + "alarm: {type: dog, trigger: {type: strict, level: 2}}\n")
    assert loaded.config.alarm.trigger.level == 2
    dog = loaded.registry.create(ALARM, loaded.config.alarm)
    assert dog == Dog(Strict(2), "happy")
    assert dog.ring(2.0) == "woof (happy)"


def test_components_without_components_inside_get_their_parameters_only() -> None:
    loaded = parse(MINIMAL + "alarm: none\n")
    assert loaded.registry.create(ALARM, loaded.config.alarm) == Silent()


def test_resolved_configuration_loads_back_identically() -> None:
    loaded = parse(MINIMAL + "alarm: {type: dog, trigger: {type: strict, level: 2}}\n")
    assert parse(loaded.to_yaml()).config == loaded.config


def test_errors_inside_components_are_located() -> None:
    assert errors_of(MINIMAL + "alarm: {type: dog, trigger: {type: quiet, threshold: 2}}\n") == [
        "alarm → trigger → threshold: must be at most 1 (got 2)"
    ]
    assert errors_of(MINIMAL + "alarm: {type: dog, trigger: {type: loud}}\n") == [
        "alarm → trigger: unknown trigger 'loud'; available: quiet, strict"
    ]
    assert errors_of(MINIMAL + "alarm: {type: dog, trigger: {type: quiet, treshold: 1}}\n") == [
        "alarm → trigger → treshold: unknown setting; did you mean 'threshold'?"
    ]
    assert errors_of(MINIMAL + "alarm: {type: dog, trigger: 3}\n") == [
        "alarm → trigger: must be the name of a trigger or a group of settings with 'type' "
        "(got 3); available: quiet, strict"
    ]


def test_durations_inside_components_are_checked() -> None:
    loaded = parse(MINIMAL + "alarm: {type: dog, trigger: {type: quiet, quiet_hours: 1.03}}\n")
    assert [str(issue) for issue in loaded.warnings] == [
        "alarm → trigger → quiet_hours: 1.03 h is not a whole number of 5-minute ticks; "
        "rounded to 12 ticks (1 h)"
    ]
    with pytest.raises(ConfigError) as caught:
        parse("seed: x\ndays: 1\nalarm: {type: dog, trigger: {type: quiet, quiet_hours: 0.01}}\n")
    assert [str(issue) for issue in caught.value.errors] == [
        "seed: must be a whole number (got 'x')",
        "alarm → trigger → quiet_hours: is shorter than half a 5-minute tick and would be "
        "rounded to 0 (got 0.01)",
    ]


def test_json_schema_describes_components_inside_components() -> None:
    schema = config_json_schema(Settings, make_registry())
    dog = schema["$defs"]["AlarmDog"]
    assert set(dog["properties"]["trigger"]["discriminator"]["mapping"]) == {"quiet", "strict"}
    assert dog["properties"]["trigger"]["description"] == "When the dog rings."


def test_a_component_cannot_contain_one_of_its_own_extension_point() -> None:
    class LoopParameters(ComponentParameters):
        """Contains another alarm."""

        inner: Annotated[ComponentParameters, Slot(ALARM, default="none")]

    registry = make_registry()
    registry.register(ALARM, Component("loop", LoopParameters, lambda p, c: Silent()))
    with pytest.raises(TypeError, match="cannot contain, directly or not"):
        bind_schema(Settings, registry)


# --------------------------------------------------------------------------- short forms


def test_short_forms_choose_a_component_by_its_name() -> None:
    assert parse(MINIMAL + "alarm: none\n").resolved()["alarm"] == {"type": "none"}
    assert parse(MINIMAL + "alarm: dog\n").config == parse(MINIMAL).config


def test_short_forms_inside_components() -> None:
    loaded = parse(MINIMAL + "alarm: {type: dog, trigger: quiet, mood: calm}\n")
    assert loaded.resolved()["alarm"]["trigger"] == {
        "type": "quiet",
        "quiet_hours": 1.0,
        "threshold": 0.5,
    }


def test_short_forms_need_a_default_for_every_setting() -> None:
    assert errors_of(MINIMAL + "alarm: {type: dog, trigger: strict}\n") == [
        "alarm → trigger → level: required setting is missing; 'trigger: strict' is written "
        "in short form, which needs a default for every setting: write it as a block with "
        "'type: strict' and this setting"
    ]


def test_short_forms_keep_the_parameters_of_the_preset() -> None:
    loaded = parse("preset: calm_dog\n" + MINIMAL + "alarm: dog\n")
    assert loaded.resolved()["alarm"] == {
        "type": "dog",
        "trigger": {"type": "strict", "level": 3},
        "celebrate_hours": 0.5,
        "mood": "calm",
    }


def test_choosing_another_component_inside_replaces_the_preset_block() -> None:
    loaded = parse("preset: calm_dog\n" + MINIMAL + "alarm: {trigger: quiet}\n")
    alarm = loaded.resolved()["alarm"]
    assert alarm["trigger"] == {"type": "quiet", "quiet_hours": 1.0, "threshold": 0.5}
    assert alarm["mood"] == "calm"
    assert parse("preset: calm_dog\n" + MINIMAL + "alarm: none\n").resolved()["alarm"] == {
        "type": "none"
    }


def test_presets_can_use_short_forms() -> None:
    assert parse("preset: no_alarm\n" + MINIMAL).resolved()["alarm"] == {"type": "none"}


# --------------------------------------------------------------------------- names


@pytest.mark.parametrize("name", ["yes", "no", "on", "off", "true", "false", "null"])
def test_components_and_presets_cannot_be_named_like_yaml_booleans(name: str) -> None:
    with pytest.raises(ValueError, match=f"name '{name}' cannot be used: YAML reads it as"):
        Component(name, NoneParameters, lambda p: Silent())
    with pytest.raises(ValueError, match="cannot be used: YAML reads it as"):
        Preset(name, {})
    ExtensionPoint(name, Alarm)  # never chosen by name in a file


def test_null_is_read_as_null() -> None:
    with pytest.raises(ValueError, match="YAML reads it as null"):
        Component("null", NoneParameters, lambda p: Silent())


def test_short_forms_inside_a_preset_component_keep_its_parameters() -> None:
    for text in ("alarm: {trigger: strict}\n", "alarm: {type: dog, trigger: strict}\n"):
        loaded = parse("preset: calm_dog\n" + MINIMAL + text)
        assert loaded.resolved()["alarm"]["trigger"] == {"type": "strict", "level": 3}
        assert loaded.resolved()["alarm"]["mood"] == "calm"


def test_a_block_without_type_takes_the_component_of_the_preset() -> None:
    loaded = parse("preset: calm_dog\n" + MINIMAL + "alarm: {mood: grumpy}\n")
    assert loaded.resolved()["alarm"]["type"] == "dog"
    assert loaded.resolved()["alarm"]["mood"] == "grumpy"
    assert errors_of("preset: no_alarm\n" + MINIMAL + "alarm: {trigger: strict}\n") == [
        "alarm → trigger: unknown setting"
    ]


class House(ConfigSection):
    """A section holding an alarm."""

    alarm: Annotated[ComponentParameters, Slot(ALARM, default="none")]


class WithHouse(RunSettings):
    """Configuration with a section that contains a component."""

    house: House = Field(default_factory=lambda: None)  # replaced when the schema is bound


def test_short_forms_inside_a_section_keep_the_parameters_of_the_preset() -> None:
    registry = make_registry()
    registry.add_preset(
        Preset(
            "guarded",
            {"house": {"alarm": {"type": "dog", "trigger": {"type": "strict", "level": 4}}}},
        )
    )
    text = "preset: guarded\n" + MINIMAL + "house: {alarm: {trigger: strict}}\n"
    loaded = parse_config(text, WithHouse, registry)
    assert loaded.resolved()["house"]["alarm"]["trigger"] == {"type": "strict", "level": 4}


# --------------------------------------------------------------------------- sections


class Triggers(ConfigSection):
    """Two triggers, in a section of the parameters of a component."""

    day: Annotated[ComponentParameters, Slot(TRIGGER, default="quiet")]
    night: Annotated[ComponentParameters, Slot(TRIGGER, default="quiet")]


class PairParameters(ComponentParameters):
    """A dog with a trigger for the day and one for the night."""

    triggers: Triggers = Field(default_factory=lambda: None)  # replaced when bound


@dataclass(frozen=True)
class PairDog:
    day: Trigger
    night: Trigger

    def ring(self, quiet_hours: float) -> str:
        return "woof" if self.day.fires(quiet_hours) or self.night.fires(quiet_hours) else ""


def test_components_inside_a_section_of_a_component_are_built_by_their_path() -> None:
    registry = make_registry()
    received: dict[str, Any] = {}

    def make_pair(parameters: PairParameters, components: Mapping[str, Any]) -> PairDog:
        received.update(components)
        return PairDog(components["triggers.day"], components["triggers.night"])

    registry.register(ALARM, Component("pair", PairParameters, make_pair))
    text = "seed: 1\ndays: 1\nalarm:\n  type: pair\n  triggers: {night: {type: strict, level: 2}}\n"
    loaded = parse_config(text, Settings, registry)
    dog = registry.create(ALARM, loaded.config.alarm)
    assert set(received) == {"triggers.day", "triggers.night"}
    assert dog == PairDog(Quiet(1.0), Strict(2))
