"""Base classes and field types for configuration schemas (ADR-0014).

Every part of a configuration is a *section*: a pydantic model that is

- **strict**: no silent conversion (the text ``"0.5"`` is not a number, ``yes`` is not a
  number of agents); a whole number is accepted where a decimal number is expected;
- **closed**: an unknown setting is an error, so that a typo cannot leave a parameter at
  its default value without anyone noticing;
- **frozen**: a validated configuration cannot be modified;
- **finite**: infinite and not-a-number values are refused.

Durations are written in hours (dev-conventions §9.6). They are marked with
:data:`Hours` (rounded to the nearest tick, with a warning) or :data:`ExactHours` (must be
a whole number of ticks, as rhythm periods must, ADR-0007); the configuration loader checks
them against the time grid of the run.

A field whose value is a component (an implementation of an extension point) is marked
with :class:`Slot`. Slots may also be parameters of a component: a component then contains
other components (ADR-0018), or fields of the sections held by a mapping of named sections
(``dict[str, Section]``, ADR-0021), such as the message types of the GASP model.

A field marked with :class:`ReplacedWhole` is replaced as a whole when a file (or a later
preset) gives it over a preset, instead of being merged setting by setting (ADR-0021).

This module does not import any other part of gasp-sim at run time, so that the registry
(:mod:`gasp_sim.registry`) can depend on it without an import cycle.
"""

from __future__ import annotations

import typing
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Any

from pydantic import BaseModel, ConfigDict, Field
from pydantic.fields import FieldInfo

if TYPE_CHECKING:
    from gasp_sim.registry import ExtensionPoint

__all__ = [
    "ITEM",
    "RESERVED_COMPONENT_KEY",
    "ComponentParameters",
    "ConfigSection",
    "DurationCheck",
    "ExactHours",
    "Hours",
    "ReplacedWhole",
    "Slot",
    "mapped_section",
    "replaced_whole",
    "slot_of",
]

#: Key that selects a component in a configuration file (``type: feedback``). Component
#: parameters cannot use this name.
RESERVED_COMPONENT_KEY = "type"

#: Stands for any key of a mapping of named sections in the path of a slot
#: (``("message_types", "*", "source")``).
ITEM = "*"


class ConfigSection(BaseModel):
    """Base class of every configuration section: strict, closed, frozen and finite.

    Sequences must be declared as tuples (``tuple[str, ...]``): the configuration loader
    reads YAML lists as tuples, and a frozen configuration has no mutable lists.

    Examples
    --------
    >>> class Team(ConfigSection):
    ...     n_agents: int = 5
    >>> Team.model_validate({"n_agents": 4}).n_agents
    4
    """

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        frozen=True,
        allow_inf_nan=False,
        validate_default=False,
    )


class ComponentParameters(ConfigSection):
    """Base class of the parameters of a component (an implementation of an extension point).

    Subclass it to declare the parameters of a component, with their defaults, bounds and
    descriptions; the docstring of the subclass describes the component to users. The key
    ``type`` is reserved: in a configuration file it selects the component.

    Examples
    --------
    >>> from pydantic import Field
    >>> class ConstantRuleParameters(ComponentParameters):
    ...     '''Speak with the same probability at every consultation.'''
    ...
    ...     probability: float = Field(default=0.3, ge=0, le=1)
    >>> ConstantRuleParameters().probability
    0.3
    """


@dataclass(frozen=True, slots=True)
class DurationCheck:
    """Marks a field as a duration in hours, to be checked against the time grid.

    Parameters
    ----------
    exact : bool
        If true, the duration must be a whole number of ticks (an error otherwise). If false,
        it is rounded to the nearest tick and the loader reports a warning.
    """

    exact: bool


#: Duration in hours, non-negative and finite. When it is not a whole number of ticks, it
#: is rounded to the nearest tick (halves up) and the loader reports a warning (ADR-0010).
Hours = Annotated[float, Field(ge=0), DurationCheck(exact=False)]

#: Duration in hours that must be a whole number of ticks (for example a rhythm period,
#: ADR-0007); any other value is an error.
ExactHours = Annotated[float, Field(ge=0), DurationCheck(exact=True)]


@dataclass(frozen=True, slots=True)
class Slot:
    """Marks a configuration field whose value is a component of an extension point.

    Use it in the metadata of a field typed :class:`ComponentParameters`, in a configuration
    schema or in the parameters of another component::

        speaking_rule: Annotated[ComponentParameters, Slot(SPEAKING_RULE, default="feedback")]

    Parameters
    ----------
    point : ExtensionPoint
        Extension point whose components can fill the slot.
    default : str, optional
        Name of the component used, with its default parameters, when the configuration
        does not set the field. Without a default, the field is required.
    """

    point: ExtensionPoint[Any]
    default: str | None = None


def slot_of(field: FieldInfo) -> Slot | None:
    """Return the slot marking a field, if any."""
    return next((item for item in field.metadata if isinstance(item, Slot)), None)


@dataclass(frozen=True, slots=True)
class ReplacedWhole:
    """Marks a field replaced as a whole, not setting by setting, when merged over a preset.

    Use it for a mapping whose keys are chosen by the user, such as the message types of
    the GASP model: merging two of them key by key would add the entries of the preset to
    those of the file without anyone noticing.
    """


def replaced_whole(field: FieldInfo) -> bool:
    """Return whether a field is marked with :class:`ReplacedWhole`."""
    return any(isinstance(item, ReplacedWhole) for item in field.metadata)


def mapped_section(annotation: object) -> type[ConfigSection] | None:
    """Return ``S`` if ``annotation`` is a mapping of named sections ``dict[str, S]``.

    Examples
    --------
    >>> class Item(ConfigSection):
    ...     size: int = 1
    >>> mapped_section(dict[str, Item]) is Item
    True
    >>> mapped_section(dict[str, int]) is None
    True
    """
    origin = typing.get_origin(annotation)
    if not (isinstance(origin, type) and issubclass(origin, Mapping)):
        return None
    arguments = typing.get_args(annotation)
    if len(arguments) != 2 or arguments[0] is not str:
        return None
    value = arguments[1]
    if isinstance(value, type) and issubclass(value, ConfigSection):
        return value
    return None
