"""Configuration schemas: common run settings and component slots (ADR-0014).

A model describes its configuration with a subclass of :class:`RunSettings`. A field whose
value is a component (an implementation of an extension point) is declared with a
:class:`Slot`::

    class ToyConfig(RunSettings):
        n_agents: int = Field(default=5, ge=1)
        speaking_rule: Annotated[ComponentParameters, Slot(SPEAKING_RULE, default="feedback")]

In a configuration file, a component is written as its name under ``type``, with its
parameters at the same level::

    speaking_rule:
      type: feedback
      base_probability: 0.3

The components available depend on the registry, which plugins can extend. A schema is
therefore *bound* to a registry before validation (:func:`bind_schema`): each slot becomes
a choice between the components registered for its extension point, selected by ``type``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal, Self, Union, cast

from pydantic import Field, TypeAdapter, create_model, field_validator, model_validator
from pydantic.fields import FieldInfo

from gasp_sim.config.base import (
    ITEM,
    RESERVED_COMPONENT_KEY,
    ComponentParameters,
    ConfigSection,
    ExactHours,
    Hours,
    Slot,
    mapped_section,
    slot_of,
)
from gasp_sim.core.clock import TimeGrid
from gasp_sim.core.rng import StreamMode
from gasp_sim.registry import ExtensionPoint, Registry

__all__ = [
    "BoundSchema",
    "RecordingSettings",
    "RunSettings",
    "Slot",
    "SlotBinding",
    "TimeSettings",
    "bind_schema",
    "config_json_schema",
    "run_length_problem",
]


class TimeSettings(ConfigSection):
    """Length of a tick and of a working day (ADR-0003, ADR-0007)."""

    tick_minutes: int = Field(
        default=5, ge=1, description="Length of a tick (time step), in minutes."
    )
    day_hours: float = Field(default=8.0, gt=0, description="Length of a working day, in hours.")

    @field_validator("day_hours")
    @classmethod
    def _check_whole_minutes(cls, day_hours: float) -> float:
        minutes = day_hours * 60
        if not math.isclose(minutes, round(minutes), rel_tol=0, abs_tol=1e-9):
            raise ValueError(f"must be a whole number of minutes (got {day_hours:g})")
        return day_hours

    @model_validator(mode="after")
    def _check_grid(self) -> TimeSettings:
        self.grid()
        return self

    def grid(self) -> TimeGrid:
        """Return the time grid of the engine.

        Raises
        ------
        ValueError
            If the working day is not a whole number of ticks.
        """
        return TimeGrid(tick_minutes=self.tick_minutes, day_minutes=round(self.day_hours * 60))


class RecordingSettings(ConfigSection):
    """What is recorded during a run (ADR-0015)."""

    level: Literal["full", "summary"] = Field(
        default="full",
        description=(
            "'full' writes every observation table and the summaries; 'summary' writes the "
            "summaries only (per time window and per run). An indicator that was not "
            "planned cannot be computed afterwards from a 'summary' run."
        ),
    )
    window_hours: Annotated[Hours, Field(gt=0)] = Field(
        default=8.0,
        description="Length of the time windows of the summaries, in working hours.",
    )


class RunSettings(ConfigSection):
    """Settings common to every run, whatever the model.

    Subclass it to describe the configuration of a model.
    """

    preset: str | tuple[str, ...] | None = Field(
        default=None,
        description=(
            "Name of a preset whose values this file completes or overrides, or a list of "
            "presets applied in order (each one over the previous ones), the file last."
        ),
    )
    plugins: tuple[str, ...] = Field(
        default=(),
        description=(
            "Local plugins to load before validation: module names, or paths of Python "
            "files relative to this file."
        ),
    )
    seed: int = Field(ge=0, description="Seed of the run; every random draw derives from it.")
    days: int | None = Field(
        default=None,
        ge=1,
        description="Length of the run in working days; give either 'days' or 'hours'.",
    )
    hours: Annotated[ExactHours, Field(gt=0)] | None = Field(
        default=None,
        description=(
            "Length of the run in working hours, a whole number of ticks; give either "
            "'days' or 'hours'. The last working day may then be incomplete."
        ),
    )
    stream_mode: Literal["named", "single"] = Field(
        default="named",
        description=(
            "Advanced. 'named' gives each process its own random stream; 'single' is only "
            "for verifying that results do not depend on it (ADR-0002)."
        ),
    )
    time: TimeSettings = Field(
        default_factory=TimeSettings, description="Length of a tick and of a working day."
    )
    recording: RecordingSettings = Field(
        default_factory=RecordingSettings, description="What is recorded during the run."
    )

    @field_validator("preset", mode="before")
    @classmethod
    def _check_preset(cls, value: object) -> object:
        names = value if isinstance(value, tuple) else (value,)
        if value is not None and not all(isinstance(name, str) for name in names):
            shown = "a list" if isinstance(value, tuple) else repr(value)
            raise ValueError(
                f"must be the name of a preset or a list of preset names (got {shown})"
            )
        return value

    @model_validator(mode="after")
    def _check_length(self) -> Self:
        problem = run_length_problem(self.days, self.hours)
        if problem is not None:
            raise ValueError(problem)
        return self

    def random_stream_mode(self) -> StreamMode:
        """Return :attr:`stream_mode` as a :class:`~gasp_sim.core.rng.StreamMode`."""
        return StreamMode(self.stream_mode)

    def run_ticks(self) -> int:
        """Return the length of the run in ticks, from ``days`` or ``hours``.

        Examples
        --------
        >>> RunSettings(seed=1, hours=50).run_ticks()
        600
        >>> RunSettings(seed=1, days=2).run_ticks()
        192
        """
        grid = self.time.grid()
        if self.days is not None:
            return self.days * grid.ticks_per_day
        # Validation guarantees that hours is set when days is not.
        return grid.hours_to_ticks_exact(cast("float", self.hours), name="hours")


def run_length_problem(days: object, hours: object) -> str | None:
    """Return why ``days`` and ``hours`` do not give the length of a run, or ``None``.

    Exactly one of them must be set (not ``None``). The configuration loader also applies
    this rule to the raw values of an invalid file, so that the problem is reported with
    the other errors.
    """
    if days is None and hours is None:
        return "the length of the run is missing: give either 'days' or 'hours'"
    if days is not None and hours is not None:
        return "give the length of the run as either 'days' or 'hours', not both"
    return None


@dataclass(frozen=True, slots=True)
class SlotBinding:
    """A slot of a bound schema: its extension point and the models of its components.

    Attributes
    ----------
    point : ExtensionPoint
        Extension point of the slot.
    members : Mapping[str, type[ComponentParameters]]
        Model of each registered component, by name.
    nested : Mapping[str, Mapping[tuple[str, ...], SlotBinding]]
        Slots inside the parameters of each component that has some (components inside
        components, ADR-0018), by name of the component, then by path of field names
        relative to the component.
    """

    point: ExtensionPoint[Any]
    members: Mapping[str, type[ComponentParameters]]
    nested: Mapping[str, Mapping[tuple[str, ...], SlotBinding]] = field(default_factory=dict)

    def slots_of(self, member: str) -> Mapping[tuple[str, ...], SlotBinding]:
        """Return the slots inside the parameters of component ``member`` (often none)."""
        return self.nested.get(member, {})


@dataclass(frozen=True, slots=True)
class BoundSchema[S: ConfigSection]:
    """A configuration schema bound to the components of a registry.

    Attributes
    ----------
    model : type[S]
        Pydantic model that validates complete configurations. It is a subclass of the
        unbound schema, so a validated configuration is an instance of the schema.
    slots : Mapping[tuple[str, ...], SlotBinding]
        Component slots of the schema and of its nested sections, by path of field names.
        Slots inside components are found from these (:attr:`SlotBinding.nested`).
    """

    model: type[S]
    slots: Mapping[tuple[str, ...], SlotBinding]


def bind_schema[S: ConfigSection](schema: type[S], registry: Registry) -> BoundSchema[S]:
    """Bind ``schema`` to the components registered in ``registry``.

    Slots may be fields of the schema, of nested sections, of the parameters of
    components, or of the sections held by a mapping of named sections (``dict[str, S]``;
    their paths then hold :data:`~gasp_sim.config.base.ITEM` in place of the key), but not
    of items of lists. A component cannot contain, directly or not, a component of its own
    extension point.

    Raises
    ------
    UnknownNameError
        If a slot refers to an extension point or a default component that is not in the
        registry.
    TypeError
        If a default component cannot be built from default parameters alone.
    """
    key = (schema, _signature(registry))
    cached = _BOUND.get(key)
    if cached is None:
        slots: dict[tuple[str, ...], SlotBinding] = {}
        model = _bind_section(schema, registry, (), slots, ())
        cached = _BOUND[key] = BoundSchema(model=model, slots=slots)
    return cast("BoundSchema[S]", cached)


def config_json_schema(schema: type[ConfigSection], registry: Registry) -> dict[str, Any]:
    """Return the JSON Schema of ``schema`` bound to ``registry``.

    The JSON Schema describes every setting, with its type, bounds, default and
    description, including the parameters of every registered component (extensions
    included). It is meant to generate forms in the user interface.
    """
    return bind_schema(schema, registry).model.model_json_schema()


# --------------------------------------------------------------------------- binding

# Bound schemas are cached, so that loading two files with the same components gives
# configurations of the same classes (which compare equal when their values are equal).
type _Signature = tuple[tuple[ExtensionPoint[Any], tuple[tuple[str, type], ...]], ...]
_BOUND: dict[tuple[type[ConfigSection], _Signature], BoundSchema[Any]] = {}


def _signature(registry: Registry) -> _Signature:
    """Return the components of a registry, which determine a bound schema."""
    return tuple(
        (
            point,
            tuple(
                (name, registry.component(point, name).parameters)
                for name in registry.component_names(point)
            ),
        )
        for point in registry.extension_points
    )


def _bind_section[S: ConfigSection](
    section: type[S],
    registry: Registry,
    path: tuple[str, ...],
    slots: dict[tuple[str, ...], SlotBinding],
    within: tuple[ExtensionPoint[Any], ...],
) -> type[S]:
    """Bind the slots of ``section``; ``within`` lists the points of enclosing components."""
    overrides: dict[str, Any] = {}
    for name, info in section.model_fields.items():
        slot = slot_of(info)
        if slot is not None:
            overrides[name] = _bind_slot(slot, info, registry, (*path, name), slots, within)
            continue
        annotation = info.annotation
        if isinstance(annotation, type) and issubclass(annotation, ConfigSection):
            bound = _bind_section(annotation, registry, (*path, name), slots, within)
            if bound is not annotation:
                overrides[name] = (bound, _bound_default(bound, info))
            continue
        item = mapped_section(annotation)
        if item is not None:
            bound_item = _bind_section(item, registry, (*path, name, ITEM), slots, within)
            if bound_item is not item:
                overrides[name] = _bound_mapping(bound_item, info)
    if not overrides:
        return section
    return cast(
        "type[S]",
        create_model(
            section.__name__,
            __base__=section,
            __module__=section.__module__,
            __doc__=section.__doc__,
            **overrides,
        ),
    )


def _bind_slot(
    slot: Slot,
    info: FieldInfo,
    registry: Registry,
    path: tuple[str, ...],
    slots: dict[tuple[str, ...], SlotBinding],
    within: tuple[ExtensionPoint[Any], ...],
) -> tuple[Any, Any]:
    """Return the annotation and the field of a bound slot."""
    point = slot.point
    if point in within:
        raise TypeError(
            f"A component of extension point {point.name!r} cannot contain, directly or not, "
            "another component of the same extension point."
        )
    members: dict[str, type[ComponentParameters]] = {}
    nested: dict[str, dict[tuple[str, ...], SlotBinding]] = {}
    for component_name in registry.component_names(point):
        component = registry.component(point, component_name)
        # Components inside the parameters of this component (ADR-0018).
        inner: dict[tuple[str, ...], SlotBinding] = {}
        parameters = _bind_section(component.parameters, registry, (), inner, (*within, point))
        if inner:
            nested[component_name] = inner
        tag = cast("Any", Literal)[component_name]
        # The field name is RESERVED_COMPONENT_KEY ("type"), written out for the type checker.
        members[component_name] = create_model(
            f"{_camel(point.name)}{_camel(component_name)}",
            __base__=parameters,
            __module__=component.parameters.__module__,
            __doc__=component.parameters.__doc__ or component.summary or None,
            type=(tag, Field(description=f"{point.name}: {component_name}")),
        )
    if not members:
        raise TypeError(f"Extension point {point.name!r} has no registered component.")
    slots[path] = SlotBinding(point=point, members=members, nested=nested)
    # Built at run time from the registered components, hence the casts.
    union = cast("Any", Union)[tuple(members.values())]
    choice = cast("Any", Annotated)[union, Field(discriminator=RESERVED_COMPONENT_KEY)]
    description = info.description or point.summary or None
    if slot.default is None:
        return choice, Field(description=description)
    registry.component(point, slot.default)  # raises UnknownNameError with the alternatives
    try:
        default = members[slot.default].model_validate({RESERVED_COMPONENT_KEY: slot.default})
    except ValueError as error:
        raise TypeError(
            f"Default {point.name} {slot.default!r} needs parameters without defaults; give "
            f"them defaults or make the slot required."
        ) from error
    return choice, Field(default=default, description=description)


def _bound_default(bound: type[ConfigSection], info: FieldInfo) -> Any:
    """Default of a nested section that contains slots: its own defaults, when complete."""
    if info.is_required():
        return Field(description=info.description)
    try:
        default = bound.model_validate({})
    except ValueError:
        return Field(description=info.description)
    return Field(default=default, description=info.description)


def _bound_mapping(item: type[ConfigSection], info: FieldInfo) -> tuple[Any, Any]:
    """Annotation and field of a mapping of named sections whose sections hold slots.

    The marks of the field (such as ``ReplacedWhole``) are kept. Its default, written as
    plain data in the unbound schema, is validated with the bound sections; components are
    written there as blocks with ``type`` (short forms are expanded in files and presets
    only).

    Raises
    ------
    TypeError
        If the default is not a valid value of the bound mapping.
    """
    mapping = dict[str, item]  # type: ignore[valid-type]
    annotation: Any = (
        cast("Any", Annotated)[(mapping, *info.metadata)] if info.metadata else mapping
    )
    if info.is_required():
        return annotation, Field(description=info.description)
    try:
        default = TypeAdapter(mapping).validate_python(info.get_default(call_default_factory=True))
    except ValueError as error:
        raise TypeError(
            f"Invalid default of a mapping of {item.__name__} sections: write it as plain "
            f"data, with every component as a block with 'type' ({error})."
        ) from error
    return annotation, Field(default_factory=lambda: dict(default), description=info.description)


def _camel(name: str) -> str:
    return "".join(part.capitalize() for part in name.split("_"))
