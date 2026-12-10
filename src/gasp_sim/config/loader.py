"""Loading of YAML configuration files, with readable errors (ADR-0014).

Loading a file goes through these stages; every problem found is reported at once, with
its location in the file and the rule it breaks:

1. **Reading the YAML**, strictly: a setting written twice is an error (YAML libraries
   usually keep the last value silently), setting names must be text, and dates are kept
   as text.
2. **Plugins**: the modules or files listed under ``plugins:`` are loaded into a copy of
   the registry, so that their components can be selected.
3. **Presets**: if the file names a ``preset:`` (a name, or a list of names applied in
   order), the values of the file are merged over those of the presets (:func:`merge`).
   A field marked ``ReplacedWhole`` (the message types of the GASP model) is replaced as a
   whole by a later preset or by the file (ADR-0021). **Overrides** given by the caller
   (the conditions and the grid of an experiment, ADR-0023) are then merged over the file,
   in order, as if they had been written in it.
4. **Validation** against the schema bound to the registry: unknown settings, missing
   settings, wrong types and values out of bounds; no silent conversion.
5. **Durations** in hours are checked against the time grid: a duration that must be a
   whole number of ticks is an error otherwise; any other duration is rounded to the
   nearest tick, with a warning.

The result is a :class:`LoadedConfig`: the validated, frozen configuration with every
default filled in (:meth:`LoadedConfig.resolved`), the registry used, and the warnings.
"""

from __future__ import annotations

import difflib
import math
import types
import typing
import warnings
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Union

import yaml
from pydantic import ValidationError
from pydantic.fields import FieldInfo
from pydantic_core import ErrorDetails

from gasp_sim.config.base import (
    ITEM,
    RESERVED_COMPONENT_KEY,
    ConfigSection,
    DurationCheck,
    mapped_section,
    replaced_whole,
)
from gasp_sim.config.schema import (
    BoundSchema,
    RunSettings,
    SlotBinding,
    TimeSettings,
    bind_schema,
    run_length_problem,
)
from gasp_sim.core.clock import TimeGrid
from gasp_sim.registry import PluginError, Registry, UnknownNameError

__all__ = [
    "ConfigError",
    "ConfigIssue",
    "LoadedConfig",
    "load_config",
    "merge",
    "parse_config",
    "read_yaml",
]

type Location = tuple[str | int, ...]


@dataclass(frozen=True, slots=True)
class ConfigIssue:
    """A problem found in a configuration: an error or a warning.

    Attributes
    ----------
    path : tuple[str | int, ...]
        Location of the setting, as names of settings (and positions in lists). Empty for
        a problem with the whole file.
    message : str
        What is wrong, in plain words.
    """

    path: Location
    message: str

    @property
    def location(self) -> str:
        """The path written for people, for example ``speaking_rule → feedback``."""
        return " → ".join(str(part) for part in self.path) or "(whole file)"

    def __str__(self) -> str:
        """Return ``location: message``."""
        return f"{self.location}: {self.message}"


class ConfigError(ValueError):
    """A configuration is invalid. The message lists every error, then every warning.

    Attributes
    ----------
    origin : str
        Where the configuration comes from (usually a file path).
    errors : tuple[ConfigIssue, ...]
        The errors, in the order of the file.
    warnings : tuple[ConfigIssue, ...]
        Warnings found before the errors stopped the loading.
    """

    def __init__(
        self,
        origin: str,
        errors: Sequence[ConfigIssue],
        warnings: Sequence[ConfigIssue] = (),
    ) -> None:
        self.origin = origin
        self.errors = tuple(errors)
        self.warnings = tuple(warnings)
        super().__init__(self.report())

    def report(self) -> str:
        """Return the full report, one line per problem."""
        counts = _plural(len(self.errors), "error")
        if self.warnings:
            counts += f", {_plural(len(self.warnings), 'warning')}"
        lines = [f"Invalid configuration {self.origin} ({counts}):"]
        lines += [f"  error: {issue}" for issue in self.errors]
        lines += [f"  warning: {issue}" for issue in self.warnings]
        return "\n".join(lines)


@dataclass(frozen=True, slots=True)
class LoadedConfig[S: RunSettings]:
    """A validated configuration and what is needed to use it.

    Attributes
    ----------
    config : S
        The validated configuration, frozen, with every default filled in.
    registry : Registry
        The registry used for validation, including the plugins of the file. Build the
        components of the configuration with it (:meth:`Registry.create`).
    schema : BoundSchema[S]
        The schema bound to that registry.
    warnings : tuple[ConfigIssue, ...]
        Warnings (for example rounded durations), to show to the user.
    origin : str
        Where the configuration comes from.
    """

    config: S
    registry: Registry
    schema: BoundSchema[S]
    warnings: tuple[ConfigIssue, ...]
    origin: str

    def resolved(self) -> dict[str, Any]:
        """Return every setting, defaults included, as plain data.

        This is the complete record of the configuration of a run: loading it again gives
        the same configuration.
        """
        data = self.config.model_dump(mode="json")
        _type_first(data, self.schema.slots)
        return data

    def to_yaml(self) -> str:
        """Return :meth:`resolved` as YAML text."""
        header = "# Resolved configuration: every setting, including defaults.\n"
        return header + yaml.safe_dump(
            self.resolved(), sort_keys=False, allow_unicode=True, default_flow_style=False
        )


def load_config[S: RunSettings](
    path: str | Path,
    schema: type[S],
    registry: Registry,
    *,
    overrides: Sequence[Mapping[str, Any]] = (),
) -> LoadedConfig[S]:
    """Load and validate a YAML configuration file.

    Parameters
    ----------
    path : str or Path
        The configuration file. Local plugins are looked for relative to its directory.
    schema : type[S]
        The configuration schema of the model.
    registry : Registry
        Components and presets available; it is not modified (plugins are loaded into a
        copy, available as :attr:`LoadedConfig.registry`).
    overrides : sequence of mappings, optional
        Settings merged over those of the file, in order, as if they had been written in
        it: short forms, presets and blocks replaced as a whole work as in the file. A
        ``preset`` in an override replaces the one of the file. An override cannot change
        ``plugins``. A key of an override may be a dotted path (``proxy.trigger.threshold``)
        that names one setting; a dotted path that enters a field replaced as a whole (such
        as ``message_types.help_request.social_risk``) changes the entry it names, which
        must exist, instead of replacing the whole field (ADR-0025).

    Returns
    -------
    LoadedConfig[S]
        The validated configuration.

    Raises
    ------
    ConfigError
        If the file cannot be read or the configuration is invalid; the message lists
        every problem.
    """
    file = Path(path)
    try:
        text = file.read_text(encoding="utf-8")
    except OSError as error:
        raise ConfigError(
            str(file), [ConfigIssue((), f"cannot read the file ({error.strerror})")]
        ) from None
    return parse_config(
        text, schema, registry, origin=str(file), base_dir=file.parent, overrides=overrides
    )


def parse_config[S: RunSettings](
    text: str,
    schema: type[S],
    registry: Registry,
    *,
    origin: str = "<text>",
    base_dir: Path | None = None,
    overrides: Sequence[Mapping[str, Any]] = (),
) -> LoadedConfig[S]:
    """Validate a configuration given as YAML text.

    Parameters are those of :func:`load_config`; ``origin`` names the text in messages and
    ``base_dir`` is the directory of local plugin files.
    """
    raw = _read_yaml(text, origin)
    layers = [_normalise(layer) for layer in overrides]
    if any("plugins" in layer for layer in layers):
        raise ConfigError(origin, [ConfigIssue(("plugins",), "cannot be changed by an override")])
    for layer in layers:
        if "preset" in layer:
            # The presets are chosen before anything is merged: an override that names
            # presets replaces those of the file.
            raw = {**raw, "preset": layer["preset"]}
    registry = _load_plugins(raw, registry, origin, base_dir)
    bound = bind_schema(schema, registry)
    whole = _whole_paths(bound.model)
    short: dict[Location, str] = {}
    preset = _preset_values(raw, registry, bound, origin, short, whole)
    raw = _expand_short_forms(raw, bound, short, base=preset, whole=whole)
    if preset is not None:
        raw = _merge_over(preset, raw, whole)
    for layer in layers:
        values, opened = _dotted_paths(
            {key: value for key, value in layer.items() if key != "preset"}, raw, whole, origin
        )
        expanded = _expand_short_forms(values, bound, short, base=raw, whole=whole - opened)
        raw = _merge_over(raw, expanded, whole - opened)
    try:
        config = bound.model.model_validate(raw)
    except ValidationError as error:
        # Durations are still checked, as far as the invalid configuration allows, so that
        # every problem is reported at once.
        errors, rounding = _check_durations(_raw_durations(bound, raw), _raw_grid(raw))
        issues = _validation_issues(error, bound, short)
        # The length rule runs only once every setting is valid; report it now anyway.
        length = run_length_problem(raw.get("days"), raw.get("hours"))
        if length is not None and ConfigIssue((), length) not in issues:
            issues.append(ConfigIssue((), length))
        raise ConfigError(origin, [*issues, *errors], rounding) from None
    errors, rounding = _check_durations(_durations(config, ()), config.time.grid())
    if errors:
        raise ConfigError(origin, errors, rounding)
    return LoadedConfig(
        config=config,
        registry=registry,
        schema=bound,
        warnings=tuple(rounding),
        origin=origin,
    )


def merge(
    base: Mapping[str, Any],
    override: Mapping[str, Any],
    *,
    whole: Iterable[tuple[str, ...]] = (),
) -> dict[str, Any]:
    """Merge configuration values: those of ``override`` win.

    Groups of settings are merged setting by setting. A component block whose ``type``
    differs from the one in ``base`` replaces it entirely, since the parameters of one
    component mean nothing to another. Lists and single values are replaced, and so are the
    groups at the paths listed in ``whole`` (fields marked ``ReplacedWhole``).

    Examples
    --------
    >>> merge({"rule": {"type": "a", "x": 1, "y": 2}}, {"rule": {"y": 3}})
    {'rule': {'type': 'a', 'x': 1, 'y': 3}}
    >>> merge({"rule": {"type": "a", "x": 1}}, {"rule": {"type": "b"}})
    {'rule': {'type': 'b'}}
    >>> merge({"kinds": {"a": {"n": 1}}}, {"kinds": {"b": {"n": 2}}}, whole=[("kinds",)])
    {'kinds': {'b': {'n': 2}}}
    """
    return _merge(base, override, frozenset(whole), ())


def _merge(
    base: Mapping[str, Any],
    override: Mapping[str, Any],
    whole: frozenset[tuple[str, ...]],
    path: tuple[str, ...],
) -> dict[str, Any]:
    result = dict(base)
    for key, value in override.items():
        previous = result.get(key)
        here = (*path, key)
        if (
            here not in whole
            and isinstance(previous, Mapping)
            and isinstance(value, Mapping)
            and value.get(RESERVED_COMPONENT_KEY, previous.get(RESERVED_COMPONENT_KEY))
            == previous.get(RESERVED_COMPONENT_KEY)
        ):
            result[key] = _merge(previous, value, whole, here)
        else:
            result[key] = value
    return result


def _dotted_paths(
    values: Mapping[str, Any],
    current: Mapping[str, Any],
    whole: frozenset[tuple[str, ...]],
    origin: str,
) -> tuple[dict[str, Any], frozenset[tuple[str, ...]]]:
    """Write the dotted keys of an override as nested groups (ADR-0025).

    A dotted path that enters a field replaced as a whole names one of its entries, which
    must exist in ``current`` (the configuration merged so far); that field is returned as
    *opened*, so that the override changes the entry instead of replacing the field.

    Examples
    --------
    >>> _dotted_paths({"a.b": 1, "c": 2}, {}, frozenset(), "<text>")
    ({'c': 2, 'a': {'b': 1}}, frozenset())
    """
    nested: dict[str, Any] = {key: value for key, value in values.items() if "." not in key}
    opened: set[tuple[str, ...]] = set()
    errors: list[ConfigIssue] = []
    for key, value in values.items():
        if "." not in key:
            continue
        parts = tuple(key.split("."))
        if not all(parts):
            errors.append(ConfigIssue((key,), "is not a setting: write names separated by dots"))
            continue
        problem = None
        for depth in range(1, len(parts)):
            field = parts[:depth]
            if field not in whole:
                continue
            entries = _value_of(current, field)
            if not isinstance(entries, Mapping) or parts[depth] not in entries:
                available = ", ".join(entries) if isinstance(entries, Mapping) else "none"
                problem = ConfigIssue(
                    parts[: depth + 1],
                    f"there is no {parts[depth]!r} to change in {'.'.join(field)} "
                    f"(available: {available})",
                )
                break
            opened.add(field)
        if problem is not None:
            errors.append(problem)
            continue
        group = nested
        for index, name in enumerate(parts[:-1]):
            inner = group.setdefault(name, {})
            if not isinstance(inner, dict):
                problem = ConfigIssue(parts[: index + 1], f"is set twice (by {key})")
                break
            group = inner
        if problem is None and parts[-1] in group:
            problem = ConfigIssue(parts, "is set twice")
        if problem is not None:
            errors.append(problem)
            continue
        group[parts[-1]] = value
    if errors:
        raise ConfigError(origin, errors)
    return nested, frozenset(opened)


def _value_of(values: Mapping[str, Any], path: tuple[str, ...]) -> Any:
    found: Any = values
    for name in path:
        if not isinstance(found, Mapping):
            return None
        found = found.get(name)
    return found


def _merge_over(
    base: Mapping[str, Any], override: Mapping[str, Any], whole: frozenset[tuple[str, ...]]
) -> dict[str, Any]:
    """Merge ``override`` (a file or a later preset) over ``base`` (the presets so far).

    The length of a run is one setting, written in days or in hours: when ``override``
    gives it, it replaces the length of ``base`` in either unit.
    """
    if "days" in override or "hours" in override:
        base = {key: value for key, value in base.items() if key not in _LENGTH}
    return merge(base, override, whole=whole)


def _whole_paths(section: type[ConfigSection]) -> frozenset[tuple[str, ...]]:
    """Paths of the fields marked ``ReplacedWhole``, in the schema and its sections."""
    found: set[tuple[str, ...]] = set()

    def walk(current: type[ConfigSection], path: tuple[str, ...]) -> None:
        for name, info in current.model_fields.items():
            if replaced_whole(info):
                found.add((*path, name))
            annotation = info.annotation
            if isinstance(annotation, type) and issubclass(annotation, ConfigSection):
                walk(annotation, (*path, name))

    walk(section, ())
    return frozenset(found)


# --------------------------------------------------------------------------- YAML


class _StrictLoader(yaml.SafeLoader):
    """Safe YAML loader that refuses repeated settings and keeps dates as text."""


_TIMESTAMP = "tag:yaml.org,2002:timestamp"
_MERGE = "tag:yaml.org,2002:merge"
_StrictLoader.yaml_implicit_resolvers = {
    first: [(tag, regexp) for tag, regexp in resolvers if tag != _TIMESTAMP]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def _construct_mapping(loader: _StrictLoader, node: yaml.MappingNode) -> dict[str, Any]:
    written = sum(1 for key_node, _ in node.value if key_node.tag != _MERGE)
    # Settings brought by YAML merge keys (<<) come first; those written in the group may
    # override them, but not each other.
    loader.flatten_mapping(node)
    merged = len(node.value) - written
    mapping: dict[str, Any] = {}
    explicit: set[str] = set()
    for index, (key_node, value_node) in enumerate(node.value):
        key = loader.construct_object(key_node, deep=True)
        if not isinstance(key, str):
            raise yaml.constructor.ConstructorError(
                None, None, f"setting names must be text, got {key!r}", key_node.start_mark
            )
        if index >= merged:
            if key in explicit:
                raise yaml.constructor.ConstructorError(
                    None, None, f"'{key}' is set twice in the same group", key_node.start_mark
                )
            explicit.add(key)
        mapping[key] = loader.construct_object(value_node, deep=True)
    return mapping


def _construct_sequence(loader: _StrictLoader, node: yaml.SequenceNode) -> tuple[Any, ...]:
    return tuple(loader.construct_object(child, deep=True) for child in node.value)


_StrictLoader.add_constructor("tag:yaml.org,2002:map", _construct_mapping)
_StrictLoader.add_constructor("tag:yaml.org,2002:seq", _construct_sequence)


def read_yaml(text: str, origin: str) -> dict[str, Any]:
    """Read YAML text strictly, as configuration files are read.

    A setting written twice is an error, setting names must be text, dates are kept as
    text and lists are read as tuples. ``origin`` names the text in messages.

    Raises
    ------
    ConfigError
        If the text is not valid YAML, or is not a group of settings.
    """
    return _read_yaml(text, origin)


def _read_yaml(text: str, origin: str) -> dict[str, Any]:
    try:
        data = yaml.load(text, Loader=_StrictLoader)  # a SafeLoader subclass
    except yaml.MarkedYAMLError as error:
        mark = error.problem_mark or error.context_mark
        where = f"line {mark.line + 1}, column {mark.column + 1}: " if mark else ""
        problem = error.problem or error.context or "invalid YAML"
        raise ConfigError(origin, [ConfigIssue((), f"{where}{problem}")]) from None
    except yaml.YAMLError as error:
        raise ConfigError(origin, [ConfigIssue((), f"invalid YAML: {error}")]) from None
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(
            origin,
            [ConfigIssue((), f"must be a group of settings (name: value), got {_show(data)}")],
        )
    return data


def _normalise(value: Any) -> Any:
    """Give values written in Python (presets) the shapes produced by the YAML loader."""
    if isinstance(value, Mapping):
        return {key: _normalise(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return tuple(_normalise(item) for item in value)
    return value


# --------------------------------------------------------------------------- plugins, preset


_LENGTH = ("days", "hours")


def _load_plugins(
    raw: Mapping[str, Any], registry: Registry, origin: str, base_dir: Path | None
) -> Registry:
    """Load the local plugins of a file into a copy of ``registry``."""
    errors: list[ConfigIssue] = []
    registry = registry.copy()
    plugins = raw.get("plugins", ())
    if not isinstance(plugins, tuple) or not all(isinstance(item, str) for item in plugins):
        errors.append(
            ConfigIssue(("plugins",), "must be a list of module names or Python file paths")
        )
    else:
        for index, reference in enumerate(plugins):
            try:
                registry.load_plugin(reference, base_dir=base_dir)
            except PluginError as error:
                errors.append(ConfigIssue(("plugins", index), _lower_first(str(error))))
    if errors:
        raise ConfigError(origin, errors)
    return registry


def _preset_values(
    raw: Mapping[str, Any],
    registry: Registry,
    bound: BoundSchema[Any],
    origin: str,
    short: dict[Location, str],
    whole: frozenset[tuple[str, ...]],
) -> dict[str, Any] | None:
    """Return the values of the presets chosen by the file, merged in order, if any.

    Short forms are expanded in each preset before it is merged over the previous ones.
    """
    chosen = raw.get("preset")
    if isinstance(chosen, str):
        names: tuple[str, ...] = (chosen,)
        locations: tuple[Location, ...] = (("preset",),)
    elif isinstance(chosen, tuple) and all(isinstance(name, str) for name in chosen):
        names = chosen
        locations = tuple(("preset", index) for index in range(len(chosen)))
    else:
        return None  # absent, or reported by the validation
    errors = []
    if not names:
        errors.append(ConfigIssue(("preset",), "the list of presets is empty"))
    presets = []
    for index, (name, location) in enumerate(zip(names, locations, strict=True)):
        if name in names[:index]:
            errors.append(ConfigIssue(location, f"preset {name!r} is already in the list"))
            continue
        try:
            presets.append(registry.preset(name))
        except UnknownNameError as error:
            errors.append(ConfigIssue(location, _lower_first(str(error))))
    if errors:
        raise ConfigError(origin, errors)
    values: dict[str, Any] = {}
    for preset in presets:
        expanded = _expand_short_forms(
            _normalise(preset.values), bound, short, base=values, whole=whole
        )
        values = _merge_over(values, expanded, whole)
    return values


# --------------------------------------------------------------------------- short forms


def _expand_short_forms(
    data: Mapping[str, Any],
    bound: BoundSchema[Any],
    short: dict[Location, str],
    *,
    base: Mapping[str, Any] | None = None,
    whole: frozenset[tuple[str, ...]] = frozenset(),
) -> dict[str, Any]:
    """Write every component chosen by its name alone as a block (ADR-0018).

    ``proxy: none`` becomes ``proxy: {type: none}``, in the schema, inside components and
    inside the sections of a mapping of named sections. This happens before the preset is
    merged, so that a short form keeps the parameters that the preset gives to the same
    component. ``base`` holds the (expanded) values of the preset: a block of the file that
    does not repeat the name of its component takes it from there, except under a field
    replaced as a whole (``whole``). The locations written in short form are added to
    ``short``, with the name of their component.
    """

    def walk(
        values: Mapping[str, Any],
        section: type[ConfigSection],
        scope: Mapping[tuple[str, ...], SlotBinding],
        relative: tuple[str, ...],
        location: Location,
        under: Mapping[str, Any],
    ) -> dict[str, Any]:
        result = dict(values)
        for name, value in values.items():
            here, inner = (*location, name), (*relative, name)
            below = under.get(name)
            below = below if isinstance(below, Mapping) else {}
            binding = scope.get(inner)
            if binding is not None:
                if isinstance(value, str):
                    short[here] = value
                    value = {RESERVED_COMPONENT_KEY: value}
                if isinstance(value, Mapping):
                    tag = value.get(RESERVED_COMPONENT_KEY, below.get(RESERVED_COMPONENT_KEY))
                    member = binding.members.get(tag) if isinstance(tag, str) else None
                    if member is not None:
                        value = walk(value, member, binding.slots_of(str(tag)), (), here, below)
                result[name] = value
                continue
            info = section.model_fields.get(name)
            annotation = info.annotation if info is not None else None
            if not isinstance(value, Mapping):
                continue
            if isinstance(annotation, type) and issubclass(annotation, ConfigSection):
                result[name] = walk(value, annotation, scope, inner, here, below)
                continue
            item = mapped_section(annotation)
            if item is not None:
                if here in whole:
                    below = {}
                items = {}
                for key, entry in value.items():
                    under_entry = below.get(key)
                    items[key] = (
                        walk(
                            entry,
                            item,
                            scope,
                            (*inner, ITEM),
                            (*here, key),
                            under_entry if isinstance(under_entry, Mapping) else {},
                        )
                        if isinstance(entry, Mapping)
                        else entry
                    )
                result[name] = items
        return result

    return walk(data, bound.model, bound.slots, (), (), base or {})


def _type_first(data: dict[str, Any], slots: Mapping[tuple[str, ...], SlotBinding]) -> None:
    """Write the name of every component first, as people write it, also inside components."""
    for path, binding in slots.items():
        for parent in _parents(data, path[:-1]):
            selection = parent[path[-1]]
            tag = selection.pop(RESERVED_COMPONENT_KEY)
            parent[path[-1]] = {RESERVED_COMPONENT_KEY: tag, **selection}
            _type_first(parent[path[-1]], binding.slots_of(tag))


def _parents(data: dict[str, Any], path: tuple[str, ...]) -> Iterator[dict[str, Any]]:
    """Yield the groups of settings at ``path``; :data:`ITEM` stands for every key of a mapping."""
    if not path:
        yield data
        return
    head, rest = path[0], path[1:]
    children = data.values() if head == ITEM else (data[head],)
    for child in children:
        yield from _parents(child, rest)


# --------------------------------------------------------------------------- validation errors


def _validation_issues(
    error: ValidationError, bound: BoundSchema[Any], short: Mapping[Location, str]
) -> list[ConfigIssue]:
    issues = []
    for detail in error.errors(include_url=False):
        path, section, slot = _resolve(detail["loc"], bound)
        message = _message(detail, path, section, slot)
        component = short.get(path[:-1])
        if detail["type"] == "missing" and component is not None:
            message += (
                f"; '{path[-2]}: {component}' is written in short form, which needs a default "
                f"for every setting: write it as a block with 'type: {component}' and this "
                "setting"
            )
        issues.append(ConfigIssue(path, message))
    return issues


def _resolve(
    loc: tuple[str | int, ...], bound: BoundSchema[Any]
) -> tuple[Location, type[ConfigSection] | None, SlotBinding | None]:
    """Clean a pydantic location; find the section holding its last setting, and its slot.

    Pydantic inserts the name of the selected component right after the location of a
    component slot; it is removed. The section is used to suggest names of settings. The
    slot is that of the location itself, if it is one (also inside components).
    """
    path: list[str | int] = []
    section: type[ConfigSection] | None = bound.model
    parent: type[ConfigSection] | None = bound.model
    scope: Mapping[tuple[str, ...], SlotBinding] = bound.slots
    relative: list[str | int] = []
    expected_tag: SlotBinding | None = None
    item_section: type[ConfigSection] | None = None
    for item in loc:
        if expected_tag is not None and isinstance(item, str) and item in expected_tag.members:
            section = expected_tag.members[item]
            # Slots inside this component are relative to it.
            scope, relative = expected_tag.slots_of(item), []
            expected_tag = None
            continue
        path.append(item)
        if item_section is not None:
            # A key of a mapping of named sections: slots inside are found under ITEM.
            relative.append(ITEM)
            expected_tag = scope.get(tuple(str(part) for part in relative))
            parent, section, item_section = section, item_section, None
            continue
        relative.append(item)
        expected_tag = scope.get(tuple(str(part) for part in relative))
        field = section.model_fields.get(str(item)) if section is not None else None
        annotation = field.annotation if field is not None else None
        parent = section
        if isinstance(annotation, type) and issubclass(annotation, ConfigSection):
            section = annotation
        else:
            section = None
            item_section = mapped_section(annotation)
    return tuple(path), parent, expected_tag


_BOUNDS = {
    "greater_than": "must be greater than {gt}",
    "greater_than_equal": "must be at least {ge}",
    "less_than": "must be less than {lt}",
    "less_than_equal": "must be at most {le}",
    "literal_error": "must be one of: {expected}",
}

_TYPES = {
    "int_type": "must be a whole number",
    "float_type": "must be a number",
    "finite_number": "must be a finite number",
    "bool_type": "must be true or false",
    "string_type": "must be text",
    "tuple_type": "must be a list",
    "model_type": "must be a group of settings (name: value)",
    "model_attributes_type": "must be a group of settings (name: value)",
    "dict_type": "must be a group of settings (name: value)",
    "none_required": "must be empty (null)",
}


def _message(
    detail: ErrorDetails,
    path: Location,
    section: type[ConfigSection] | None,
    slot: SlotBinding | None,
) -> str:
    kind = detail["type"]
    context = detail.get("ctx", {})
    value = detail["input"]
    if kind == "missing":
        return "required setting is missing"
    if kind == "extra_forbidden":
        return "unknown setting" + _suggestion(path[-1], section)
    if kind in ("union_tag_invalid", "union_tag_not_found"):
        assert slot is not None  # pydantic reports these errors at a slot
        available = ", ".join(sorted(slot.members))
        if kind == "union_tag_not_found":
            return f"missing 'type': choose {_a(slot.point.name)} among: {available}"
        return f"unknown {slot.point.name} {_show(context['tag'])}; available: {available}"
    if slot is not None and kind in _TYPES:
        available = ", ".join(sorted(slot.members))
        return (
            f"must be the name of {_a(slot.point.name)} or a group of settings with 'type' "
            f"(got {_show(value)}); available: {available}" + _hint("string_type", value)
        )
    if kind in _BOUNDS:
        text = _BOUNDS[kind].format(**{k: _show_bound(v) for k, v in context.items()})
    elif kind in _TYPES:
        text = _TYPES[kind] + _hint(kind, value)
    elif kind == "value_error":
        return _lower_first(str(context.get("error", detail["msg"])))
    else:
        text = detail["msg"][:1].lower() + detail["msg"][1:]
    return f"{text} (got {_show(value)})"


def _suggestion(name: str | int, section: type[ConfigSection] | None) -> str:
    if section is None:
        return ""
    known = [key for key in section.model_fields if key != RESERVED_COMPONENT_KEY]
    close = difflib.get_close_matches(str(name), known, n=1, cutoff=0.6)
    return f"; did you mean '{close[0]}'?" if close else ""


def _hint(kind: str, value: object) -> str:
    if kind in ("int_type", "float_type") and isinstance(value, str):
        try:
            float(value)
        except ValueError:
            return ""
        if "e" in value.lower():
            return "; in YAML, write exponents with a decimal point and no quotes, as in 1.0e-3"
        return "; write numbers without quotes"
    if kind == "string_type" and isinstance(value, bool):
        return "; YAML reads yes/no/on/off as true/false: put the text in quotes"
    return ""


def _a(name: str) -> str:
    """Return ``name`` after the indefinite article: ``a greeter``, ``an affective_proxy``."""
    return f"{'an' if name[:1] in 'aeiou' else 'a'} {name}"


def _show(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, str):
        return repr(value)
    if isinstance(value, Mapping):
        return "a group of settings"
    if isinstance(value, tuple):
        return "a list"
    return repr(value)


def _show_bound(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


# --------------------------------------------------------------------------- durations


type _Duration = tuple[Location, float, DurationCheck]


def _check_durations(
    durations: Iterable[_Duration], grid: TimeGrid | None
) -> tuple[list[ConfigIssue], list[ConfigIssue]]:
    """Check durations in hours against the time grid; return errors and warnings."""
    errors: list[ConfigIssue] = []
    rounded: list[ConfigIssue] = []
    if grid is None:
        return errors, rounded
    tick = f"{grid.tick_minutes}-minute tick"
    for path, hours, check in durations:
        if check.exact:
            try:
                grid.hours_to_ticks_exact(hours)
            except ValueError:
                errors.append(
                    ConfigIssue(path, f"must be a whole number of {tick}s (got {hours:g})")
                )
            continue
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            ticks = grid.hours_to_ticks(hours)
        if ticks == 0 and hours > 0:
            errors.append(
                ConfigIssue(
                    path, f"is shorter than half a {tick} and would be rounded to 0 (got {hours:g})"
                )
            )
        elif caught:
            rounded.append(
                ConfigIssue(
                    path,
                    f"{hours:g} h is not a whole number of {tick}s; rounded to {ticks} ticks "
                    f"({grid.ticks_to_hours(ticks):g} h)",
                )
            )
    return errors, rounded


def _duration_check(field: FieldInfo) -> DurationCheck | None:
    """Return the duration check of a field, also when the duration is optional."""
    found = next((item for item in field.metadata if isinstance(item, DurationCheck)), None)
    if found is None and typing.get_origin(field.annotation) in (Union, types.UnionType):
        # An optional duration (``Hours | None``) keeps its marks inside the union.
        for member in typing.get_args(field.annotation):
            marks = getattr(member, "__metadata__", ())
            found = next((item for item in marks if isinstance(item, DurationCheck)), None)
            if found is not None:
                break
    return found


def _durations(section: ConfigSection, path: Location) -> Iterator[_Duration]:
    """Durations of a validated configuration, defaults included."""
    for name, field in type(section).model_fields.items():
        value = getattr(section, name)
        check = _duration_check(field)
        if check is not None:
            if value is not None:
                yield (*path, name), float(value), check
        elif isinstance(value, ConfigSection):
            yield from _durations(value, (*path, name))
        elif isinstance(value, Mapping):
            for key, item in value.items():
                if isinstance(item, ConfigSection):
                    yield from _durations(item, (*path, name, key))


def _raw_durations(bound: BoundSchema[Any], raw: Mapping[str, Any]) -> Iterator[_Duration]:
    """Durations written in an invalid configuration that are at least valid numbers."""

    def walk(
        section: type[ConfigSection],
        data: Mapping[str, Any],
        path: tuple[str, ...],
        scope: Mapping[tuple[str, ...], SlotBinding],
        relative: tuple[str, ...],
    ) -> Iterator[_Duration]:
        for name, info in section.model_fields.items():
            if name not in data:
                continue
            value, here, inner = data[name], (*path, name), (*relative, name)
            check = _duration_check(info)
            slot = scope.get(inner)
            if check is not None:
                is_number = isinstance(value, int | float) and not isinstance(value, bool)
                if is_number and math.isfinite(value) and value >= 0:
                    yield here, float(value), check
            elif isinstance(value, Mapping):
                annotation = info.annotation
                item = mapped_section(annotation)
                if slot is not None:
                    tag = value.get(RESERVED_COMPONENT_KEY)
                    member = slot.members.get(tag) if isinstance(tag, str) else None
                    if member is not None:
                        yield from walk(member, value, here, slot.slots_of(str(tag)), ())
                elif isinstance(annotation, type) and issubclass(annotation, ConfigSection):
                    yield from walk(annotation, value, here, scope, inner)
                elif item is not None:
                    for key, entry in value.items():
                        if isinstance(entry, Mapping):
                            yield from walk(item, entry, (*here, key), scope, (*inner, ITEM))

    return walk(bound.model, raw, (), bound.slots, ())


def _raw_grid(raw: Mapping[str, Any]) -> TimeGrid | None:
    """Time grid of an invalid configuration, if its own settings are valid."""
    try:
        return TimeSettings.model_validate(raw.get("time", {})).grid()
    except (ValidationError, ValueError):
        return None


# --------------------------------------------------------------------------- text


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _lower_first(text: str) -> str:
    text = text.rstrip(".")
    return text[:1].lower() + text[1:]
