"""Experiments: batches of paired runs (ADR-0023).

An *experiment file* names an ordinary configuration file, the *base*, and says what to
vary around it::

    name: proxy_vs_control
    base: ../configs/article.yaml     # relative to the experiment file
    seeds: {first: 1, count: 100}     # or a list: [1, 2, 3]
    conditions:                       # paired: the same seeds in every condition
      control: {proxy: none}
      gasp: {}
    grid:                             # optional: every combination of these values
      reactions.courage.weight: [0.1, 0.2, 0.4]
      consultation_period:            # values that vary together (ADR-0025)
        labels: [30 min, 1 h]         # optional
        set:
          - {rhythm.period_hours: 0.5, participation_window_hours: 0.5}
          - {rhythm.period_hours: 1, participation_window_hours: 1}
    recording: {level: summary}       # optional; summary by default
    analysis: {baseline: control}     # optional; how gasp-sim analyze compares (ADR-0024)

Every run of the experiment uses the base, then the values of its *cell* of the grid,
then those of its *condition*, merged as if they had been written in the base file (short
forms, presets and blocks replaced as a whole work as in a file). A dotted path such as
``reactions.courage.weight`` names one setting. An *axis* of the grid is either a dotted path
with its values, or a named group of settings that vary together (``set``): each of its
values sets every path of the group at once, such as a period of consultations and the
windows that must follow it. A condition and the grid cannot touch the same setting, so
that no rule of precedence is needed; the seed, the plugins and the recording are settings
of the experiment, not of a condition or of the grid.

**One exception: a condition that replaces a component** (ADR-0025). A condition may
replace a component by one of another type, such as ``proxy: none`` in a control condition
while the grid varies ``proxy.trigger.threshold``. Merging follows the rule of files and
presets: a block whose type changes is replaced as a whole, so the values of the grid inside
it have no effect in that condition. This is never silent: it is reported as a warning,
when the experiment starts and in its manifest. A condition that writes the same type again
as a short form (``proxy: gasp``), or the same setting as the grid, is still an error.

**Pairing.** Repetition *r* has the same seed in every condition and in every cell, so
that differences between conditions or cells come from the settings, not from the teams
drawn. Seeds are consecutive (``first``, ``first + 1``...) or listed: every random stream
of a run is derived from its seed by ``SeedSequence``, which gives unrelated streams for
neighbouring seeds. A ``seed`` written in the base file is replaced by those of the
experiment, and this is reported.

**Outputs**, in a new directory ``<output>/<name>-<date>-<time>``::

    experiment.yaml   # the experiment file, as written
    base.yaml         # the base configuration, as written
    manifest.json     # status, versions, plan, counts, warnings
    runs.csv          # one row per run: cell, grid values, condition, seed, status...
    summary/<name>.csv  # the summaries of every completed run, concatenated
    runs/<run_id>/    # each run, as ``gasp-sim run`` records it

Files are the same, byte for byte, whatever the number of processes: rows follow the
order of the plan (cell, repetition, condition), and durations are only in the manifest.
A run that fails does not stop the others. An interrupted experiment can be resumed:
completed runs are kept, the directories of incomplete ones are moved to
``runs/_incomplete/`` (never deleted) and their runs are started again.

Runs are executed in separate processes, started with ``spawn`` on every system (the only
method on Windows, the default on macOS). A script that calls :func:`run_experiment` with
more than one process must therefore protect its main code with
``if __name__ == "__main__":``; the command ``gasp-sim experiment`` does it.
"""

from __future__ import annotations

import csv
import io
import itertools
import json
import multiprocessing
import os
import pickle
import re
import sys
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field, ValidationError, field_validator, model_validator

from gasp_sim.analysis.cells import find_reference_cell
from gasp_sim.analysis.settings import AnalysisSettings
from gasp_sim.config.base import ConfigSection
from gasp_sim.config.loader import ConfigError, read_yaml
from gasp_sim.experiment.definition import ModelDefinition
from gasp_sim.experiment.single import RunFailedError, run_single
from gasp_sim.recording.files import write_json
from gasp_sim.recording.recorder import software_versions
from gasp_sim.recording.tables import format_value
from gasp_sim.registry import PluginError

__all__ = [
    "EXPERIMENT_MANIFEST_VERSION",
    "Experiment",
    "ExperimentError",
    "ExperimentResult",
    "ExperimentSettings",
    "LinkedValues",
    "PlannedRun",
    "RunOutcome",
    "SeedRange",
    "check_experiment",
    "default_jobs",
    "load_experiment",
    "run_experiment",
]

#: Version of the layout of the manifest of an experiment; increased when it changes.
EXPERIMENT_MANIFEST_VERSION = 1

#: Name of the condition of an experiment file that gives none.
DEFAULT_CONDITION = "base"

#: Settings that belong to the experiment, not to a condition or to the grid.
_RESERVED = ("seed", "plugins", "recording")

_SEGMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_AXIS_NAME = re.compile(r"[a-z][a-z0-9_]*")
#: Columns of ``runs.csv`` that the name of an axis of linked values cannot take.
_RUN_COLUMNS = ("run_id", "cell", "condition", "repetition", "seed", "status", "error")
_INCOMPLETE = "_incomplete"


# --------------------------------------------------------------------------- settings


class SeedRange(ConfigSection):
    """Consecutive seeds: ``first``, ``first + 1``... (``count`` of them)."""

    first: int = Field(ge=0, description="First seed.")
    count: int = Field(ge=1, description="Number of seeds, one per repetition.")


def _default_conditions() -> dict[str, dict[str, Any]]:
    return {DEFAULT_CONDITION: {}}


class LinkedValues(ConfigSection):
    """An axis of the grid whose values are groups of settings that vary together.

    Each group sets every one of its dotted paths at once; every group names the same
    paths (ADR-0025).
    """

    groups: tuple[dict[str, Any], ...] = Field(
        alias="set",
        description=(
            "The values of the axis: groups of settings by dotted path, each naming the "
            "same paths, such as {rhythm.period_hours: 1, participation_window_hours: 1}."
        ),
    )
    labels: tuple[str, ...] | None = Field(
        default=None,
        description=(
            "Names of the values, one per group, written in runs.csv and on figures; by "
            "default each group is written in full."
        ),
    )

    def paths(self) -> tuple[str, ...]:
        """Return the dotted paths that the axis sets, in the order of its first group."""
        return tuple(self.groups[0]) if self.groups else ()

    def label(self, index: int) -> str:
        """Return the name of value ``index`` of the axis."""
        if self.labels is not None:
            return self.labels[index]
        return _show(self.groups[index])


#: The values of an axis of the grid: a list of values of one setting, or linked values.
GridAxis = tuple[Any, ...] | LinkedValues


class ExperimentSettings(ConfigSection):
    """Contents of an experiment file."""

    name: str = Field(
        pattern=r"^[a-z0-9][a-z0-9_-]*$",
        description=(
            "Name of the experiment, used for its directory: lowercase letters, digits, "
            "'_' and '-'."
        ),
    )
    base: str = Field(
        min_length=1,
        description="Configuration file of the runs, relative to the experiment file.",
    )
    seeds: SeedRange | tuple[int, ...] = Field(
        description=(
            "Seeds of the repetitions, the same in every condition and cell: "
            "{first: 1, count: 100}, or a list."
        )
    )
    conditions: dict[str, dict[str, Any]] = Field(
        default_factory=_default_conditions,
        description=(
            "Conditions compared, by name: settings merged over the base. Without "
            f"conditions, one condition {DEFAULT_CONDITION!r} runs the base as it is."
        ),
    )
    grid: dict[str, GridAxis] = Field(
        default_factory=dict,
        description=(
            "Settings to vary, by dotted path (reactions.courage.weight), with their "
            "values, or by name with a group of linked values ({set: [...]}); every "
            "combination is a cell."
        ),
    )
    recording: dict[str, Any] = Field(
        default_factory=dict,
        description="Recording settings of every run; the level is 'summary' by default.",
    )
    analysis: AnalysisSettings = Field(
        default_factory=AnalysisSettings,
        description=(
            "How the experiment is analysed (gasp-sim analyze): baseline, warm-up, figures; "
            "declared before the runs."
        ),
    )

    @field_validator("seeds")
    @classmethod
    def _seeds_are_valid(cls, value: SeedRange | tuple[int, ...]) -> SeedRange | tuple[int, ...]:
        if isinstance(value, SeedRange):
            return value
        if not value:
            raise ValueError("the list of seeds is empty")
        if any(seed < 0 for seed in value):
            raise ValueError("seeds must be at least 0")
        repeated = sorted({seed for seed in value if value.count(seed) > 1})
        if repeated:
            raise ValueError(f"seeds are repeated: {repeated}")
        return value

    @field_validator("conditions")
    @classmethod
    def _conditions_are_valid(cls, value: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        if not value:
            raise ValueError("give at least one condition, or leave out 'conditions'")
        for name, settings in value.items():
            if re.fullmatch(r"[a-z][a-z0-9_]*", name) is None:
                raise ValueError(
                    f"condition {name!r}: a name starts with a lowercase letter, followed by "
                    "lowercase letters, digits or '_'"
                )
            reserved = [key for key in _RESERVED if key in settings]
            if reserved:
                raise ValueError(
                    f"condition {name!r} cannot set {', '.join(reserved)}: " + _RESERVED_REASON
                )
        return value

    @field_validator("grid")
    @classmethod
    def _grid_is_valid(cls, value: dict[str, GridAxis]) -> dict[str, GridAxis]:
        for name, values in value.items():
            if isinstance(values, LinkedValues):
                _check_linked(name, values)
                continue
            _check_path(name, name)
            if not values:
                raise ValueError(f"{name!r} has no values")
            _check_repeated(name, values)
        varied = [(name, path) for name, axis in value.items() for path in _axis_paths(name, axis)]
        for (first_axis, first), (second_axis, second) in itertools.permutations(varied, 2):
            if first_axis != second_axis and _contains(first, second):
                raise ValueError(f"{first!r} and {second!r} vary the same setting")
        linked = [name for name, axis in value.items() if isinstance(axis, LinkedValues)]
        for name in linked:
            if any(path == name for _, path in varied):
                raise ValueError(
                    f"the axis {name!r} has the name of a setting of the grid: give it another name"
                )
        return value

    @model_validator(mode="after")
    def _conditions_and_grid_do_not_overlap(self) -> ExperimentSettings:
        varied = [path for name, axis in self.grid.items() for path in _axis_paths(name, axis)]
        for name, settings in self.conditions.items():
            for leaf in _leaves(settings):
                for path in varied:
                    if (
                        leaf != path
                        and _contains(leaf, path)
                        and isinstance(_value_at(settings, leaf), str)
                    ):
                        # A component chosen by name above a setting of the grid: whether it
                        # replaces the component (allowed) is checked with the configuration.
                        continue
                    if _contains(leaf, path) or _contains(path, leaf):
                        raise ValueError(
                            f"condition {name!r} sets {leaf!r}, which the grid varies "
                            f"({path!r}): set it in one place only"
                        )
        baseline = self.analysis.baseline
        if baseline is not None and baseline not in self.conditions:
            raise ValueError(
                f"analysis: the baseline {baseline!r} is not a condition "
                f"({', '.join(self.conditions)})"
            )
        if self.analysis.reference_cell is not None:
            labels = [
                [axis.label(index) for index in range(len(axis.groups))]
                if isinstance(axis, LinkedValues)
                else [_show(value) for value in axis]
                for axis in self.grid.values()
            ]
            try:
                find_reference_cell(
                    tuple(self.grid),
                    list(itertools.product(*labels)),
                    self.analysis.reference_cell,
                )
            except ValueError as error:
                raise ValueError(f"analysis.{error}") from None
        return self

    def seed_list(self) -> tuple[int, ...]:
        """Return the seeds of the repetitions, in order."""
        if isinstance(self.seeds, SeedRange):
            return tuple(range(self.seeds.first, self.seeds.first + self.seeds.count))
        return self.seeds


_RESERVED_REASON = "the seed, the plugins and the recording are settings of the experiment"


def _check_path(where: str, path: str) -> None:
    """Check that ``path`` names a setting that the grid may vary."""
    segments = path.split(".")
    if not all(_SEGMENT.fullmatch(segment) for segment in segments):
        prefix = "" if where == path else f"{where!r}: "
        raise ValueError(
            f"{prefix}{path!r} is not a setting: write names separated by dots, such as "
            "reactions.courage.weight"
        )
    if segments[0] in _RESERVED:
        raise ValueError(f"the grid cannot vary {segments[0]}: " + _RESERVED_REASON)


def _check_repeated(name: str, values: Sequence[Any]) -> None:
    repeated = [item for index, item in enumerate(values) if item in values[:index]]
    if repeated:
        raise ValueError(f"{name!r}: values are repeated: {list(repeated)}")


def _check_linked(name: str, axis: LinkedValues) -> None:
    """Check an axis of linked values (ADR-0025)."""
    if _AXIS_NAME.fullmatch(name) is None:
        raise ValueError(
            f"{name!r}: the name of an axis of linked values starts with a lowercase letter, "
            "followed by lowercase letters, digits or '_'"
        )
    if name in _RUN_COLUMNS:
        raise ValueError(f"{name!r}: this name is taken by a column of runs.csv")
    if not axis.groups:
        raise ValueError(f"{name!r} has no values")
    paths = axis.paths()
    for index, group in enumerate(axis.groups):
        if not group:
            raise ValueError(f"{name!r}: value {index + 1} sets nothing")
        for path in group:
            _check_path(name, path)
        if set(group) != set(paths):
            raise ValueError(
                f"{name!r}: every value must set the same settings; value {index + 1} sets "
                f"{', '.join(group)}, value 1 sets {', '.join(paths)}"
            )
    for first, second in itertools.permutations(paths, 2):
        if _contains(first, second):
            raise ValueError(f"{name!r}: {first!r} and {second!r} are the same setting")
    _check_repeated(name, axis.groups)
    if axis.labels is not None:
        if len(axis.labels) != len(axis.groups):
            raise ValueError(
                f"{name!r}: give one label per value ({len(axis.groups)}), got {len(axis.labels)}"
            )
        if any(not label.strip() for label in axis.labels):
            raise ValueError(f"{name!r}: a label is empty")
        _check_repeated(f"{name}.labels", axis.labels)


def _axis_paths(name: str, axis: GridAxis) -> tuple[str, ...]:
    """Dotted paths that an axis of the grid sets."""
    return axis.paths() if isinstance(axis, LinkedValues) else (name,)


def _contains(outer: str, inner: str) -> bool:
    """Whether setting ``inner`` is ``outer`` or inside it (dotted paths)."""
    return inner == outer or inner.startswith(outer + ".")


def _value_at(settings: Mapping[str, Any], path: str) -> Any:
    """Value of a dotted path in groups of settings, nested or dotted (``None`` if absent)."""
    value: Any = _nested(settings)
    for name in path.split("."):
        if not isinstance(value, Mapping) or name not in value:
            return None
        value = value[name]
    return value


def _written_type(settings: Mapping[str, Any], path: str) -> tuple[str, bool] | None:
    """Type of component that a group of settings writes at ``path``, if any.

    Returns the type and whether it is written as a short form (``proxy: none``).
    """
    value = _value_at(settings, path)
    if isinstance(value, str):
        return value, True
    if isinstance(value, Mapping) and isinstance(value.get("type"), str):
        return value["type"], False
    return None


def _component_type(resolved: Mapping[str, Any], path: str) -> str | None:
    """Type of the component at ``path`` of a resolved configuration, if it is one."""
    value = _value_at(resolved, path)
    if isinstance(value, Mapping) and isinstance(value.get("type"), str):
        return str(value["type"])
    return None


def _leaves(settings: Mapping[str, Any], prefix: str = "") -> Iterator[str]:
    """Yield the dotted paths of the values of a group of settings."""
    for key, value in settings.items():
        path = f"{prefix}{key}"
        if isinstance(value, Mapping) and value:
            yield from _leaves(value, path + ".")
        else:
            yield path


# --------------------------------------------------------------------------- the plan


@dataclass(frozen=True, slots=True)
class PlannedRun:
    """One run of an experiment.

    Attributes
    ----------
    run_id : str
        Name of its directory, such as ``gasp-c02-r007-seed8``.
    cell : int
        Number of its cell of the grid, from 0 (0 without grid).
    condition : str
        Name of its condition.
    repetition : int
        Number of its repetition, from 0.
    seed : int
        Its seed, the same for every run of the repetition.
    """

    run_id: str
    cell: int
    condition: str
    repetition: int
    seed: int


class ExperimentError(ValueError):
    """An experiment file, or the configuration of one of its cases, is invalid.

    Attributes
    ----------
    origin : str
        The experiment file.
    errors : tuple of str
        One entry per problem; for an invalid case, the report of its configuration.
    """

    def __init__(self, origin: str, errors: Sequence[str]) -> None:
        self.origin = origin
        self.errors = tuple(errors)
        lines = [f"Invalid experiment {origin} ({_plural(len(self.errors), 'error')}):"]
        for error in self.errors:
            first, *rest = error.splitlines()
            lines.append(f"  error: {first}")
            lines += [f"    {line}" for line in rest]
        super().__init__("\n".join(lines))


@dataclass(frozen=True)
class Experiment:
    """A loaded experiment file and its base configuration.

    Attributes
    ----------
    settings : ExperimentSettings
        The validated experiment file.
    path : Path
        The experiment file.
    text : str
        Its text, as written.
    base_path : Path
        The base configuration file.
    base_text : str
        Its text, as written.
    base_seed : int or None
        The seed written in the base file, replaced by those of the experiment.
    """

    settings: ExperimentSettings
    path: Path
    text: str
    base_path: Path
    base_text: str
    base_seed: int | None

    @property
    def seeds(self) -> tuple[int, ...]:
        """Seeds of the repetitions."""
        return self.settings.seed_list()

    @property
    def cells(self) -> tuple[dict[str, Any], ...]:
        """Cells of the grid, in order.

        Each cell maps every axis of the grid to its value: a value of the setting, or the
        group of settings of an axis of linked values. Without grid there is one empty cell.
        The last axis of the grid varies fastest.
        """
        axes = tuple(self.settings.grid)
        levels = [
            axis.groups if isinstance(axis, LinkedValues) else axis
            for axis in self.settings.grid.values()
        ]
        return tuple(dict(zip(axes, values, strict=True)) for values in itertools.product(*levels))

    def cell_settings(self, cell: int) -> dict[str, Any]:
        """Return the settings of a cell, by dotted path (linked values spelled out)."""
        settings: dict[str, Any] = {}
        for name, value in self.cells[cell].items():
            if isinstance(self.settings.grid[name], LinkedValues):
                settings.update(value)
            else:
                settings[name] = value
        return settings

    def cell_labels(self, cell: int) -> dict[str, str]:
        """Return the value of every axis of a cell, as written in ``runs.csv``."""
        labels: dict[str, str] = {}
        for name, value in self.cells[cell].items():
            axis = self.settings.grid[name]
            if isinstance(axis, LinkedValues):
                labels[name] = axis.label(axis.groups.index(value))
            else:
                labels[name] = _show(value)
        return labels

    def runs(self) -> tuple[PlannedRun, ...]:
        """Every run, in the order of the plan: cell, then repetition, then condition."""
        cells, seeds = self.cells, self.seeds
        cell_width = max(2, len(str(len(cells) - 1)))
        repetition_width = max(3, len(str(len(seeds) - 1)))
        return tuple(
            PlannedRun(
                f"{condition}-c{cell:0{cell_width}d}-r{repetition:0{repetition_width}d}-seed{seed}",
                cell,
                condition,
                repetition,
                seed,
            )
            for cell in range(len(cells))
            for repetition, seed in enumerate(seeds)
            for condition in self.settings.conditions
        )

    def overrides(self, cell: int, condition: str, seed: int) -> tuple[dict[str, Any], ...]:
        """Return the settings merged over the base for a run.

        In order: the cell (by dotted path, so that a path that enters a table replaced
        as a whole changes one of its entries, ADR-0025), the condition, the recording,
        the seed.
        """
        return (
            self.cell_settings(cell),
            dict(self.settings.conditions[condition]),
            {"recording": {"level": "summary", **self.settings.recording}},
            {"seed": seed},
        )

    def describe_case(self, cell: int, condition: str) -> str:
        """Name a case for messages: its condition and, with a grid, its cell."""
        if not self.settings.grid:
            return f"condition {condition!r}"
        values = ", ".join(f"{name}={label}" for name, label in self.cell_labels(cell).items())
        return f"condition {condition!r}, cell {cell} ({values})"


def _nested(settings: Mapping[str, Any]) -> dict[str, Any]:
    """Write dotted keys as nested groups: ``{"a.b": 1}`` becomes ``{"a": {"b": 1}}``."""
    result: dict[str, Any] = {}
    for key, value in settings.items():
        *parents, last = key.split(".")
        group = result
        for name in parents:
            inner = group.setdefault(name, {})
            group = inner if isinstance(inner, dict) else {}
        group[last] = _nested(value) if isinstance(value, Mapping) else value
    return result


def load_experiment(path: str | Path) -> Experiment:
    """Load and validate an experiment file and read its base configuration.

    The configurations of the runs are checked by :func:`check_experiment`.

    Raises
    ------
    ExperimentError
        If a file cannot be read, or the experiment file is invalid.
    """
    file = Path(path)
    origin = str(file)
    text = _read(file, origin)
    try:
        raw = read_yaml(text, origin)
    except ConfigError as error:
        raise ExperimentError(origin, [str(issue) for issue in error.errors]) from None
    try:
        settings = ExperimentSettings.model_validate(raw)
    except ValidationError as error:
        raise ExperimentError(origin, _validation_messages(error)) from None
    base_path = file.parent / settings.base
    base_text = _read(base_path, origin, what=f"base: cannot read {base_path}")
    try:
        base_raw = read_yaml(base_text, str(base_path))
    except ConfigError as error:
        raise ExperimentError(origin, [error.report()]) from None
    seed = base_raw.get("seed")
    return Experiment(
        settings=settings,
        path=file,
        text=text,
        base_path=base_path,
        base_text=base_text,
        base_seed=seed if isinstance(seed, int) and not isinstance(seed, bool) else None,
    )


def _read(file: Path, origin: str, *, what: str = "cannot read the file") -> str:
    try:
        return file.read_text(encoding="utf-8")
    except OSError as error:
        raise ExperimentError(origin, [f"{what} ({error.strerror})"]) from None


def _validation_messages(error: ValidationError) -> list[str]:
    messages = []
    for detail in error.errors(include_url=False):
        location = " → ".join(str(part) for part in detail["loc"]) or "(whole file)"
        message = str(detail["msg"]).removeprefix("Value error, ")
        if detail["type"] == "extra_forbidden":
            message = "unknown setting"
        elif detail["type"] == "missing":
            message = "required setting is missing"
        messages.append(f"{location}: {message}")
    return messages


def check_experiment(definition: ModelDefinition[Any], experiment: Experiment) -> tuple[str, ...]:
    """Validate the configuration of every case (cell and condition) of an experiment.

    Seeds do not change whether a configuration is valid; each case is checked once.

    Returns
    -------
    tuple of str
        Warnings, each once, with the number of cases concerned if not all.

    Raises
    ------
    ExperimentError
        If the configuration of a case is invalid; every invalid case is reported.
    """
    errors: list[str] = []
    found: dict[str, int] = {}
    cases = [
        (cell, condition)
        for cell in range(len(experiment.cells))
        for condition in experiment.settings.conditions
    ]
    before: dict[int, dict[str, Any] | str] = {}
    for cell, condition in cases:
        if cell not in before:
            before[cell] = _cell_configuration(definition, experiment, cell)
        notes, problems = _replacements(experiment, cell, condition, before[cell])
        errors += problems
        for note in notes:
            found[note] = found.get(note, 0) + 1
        try:
            loaded = definition.parse(
                experiment.base_text,
                origin=f"{experiment.base_path} [{experiment.describe_case(cell, condition)}]",
                base_dir=experiment.base_path.parent,
                overrides=experiment.overrides(cell, condition, experiment.seeds[0]),
            )
        except (ConfigError, PluginError) as error:
            errors.append(str(error))
            continue
        for issue in loaded.warnings:
            found[str(issue)] = found.get(str(issue), 0) + 1
    if errors:
        raise ExperimentError(str(experiment.path), errors)
    return tuple(
        message if count == len(cases) else f"{message} ({count} of {len(cases)} cases)"
        for message, count in found.items()
    )


def _cell_configuration(
    definition: ModelDefinition[Any], experiment: Experiment, cell: int
) -> dict[str, Any] | str:
    """Return the resolved configuration of the base with a cell, before any condition.

    Returns the first line of the error report instead when it is not a valid
    configuration.
    """
    if not experiment.settings.grid:
        return {}
    cell_settings, _, *rest = experiment.overrides(
        cell, next(iter(experiment.settings.conditions)), experiment.seeds[0]
    )
    try:
        loaded = definition.parse(
            experiment.base_text,
            origin=f"{experiment.base_path} [cell {cell}]",
            base_dir=experiment.base_path.parent,
            overrides=(cell_settings, *rest),
        )
    except (ConfigError, PluginError) as error:
        return str(error).splitlines()[0]
    return loaded.resolved()


def _replacements(
    experiment: Experiment, cell: int, condition: str, before: dict[str, Any] | str
) -> tuple[list[str], list[str]]:
    """Find the components of a cell that a condition replaces (ADR-0025).

    For every setting of the grid, the outermost component above it whose type the
    condition writes is compared with the component in effect before the condition. A
    replacement by another type is reported as a warning: the setting of the grid has no
    effect in that condition. The same type written again as a short form is an error.

    Returns
    -------
    tuple of (list of str, list of str)
        Warnings and errors.
    """
    settings = experiment.settings.conditions[condition]
    replaced: dict[tuple[str, str, str], list[str]] = {}
    problems: list[str] = []
    for path in experiment.cell_settings(cell):
        segments = path.split(".")
        for depth in range(1, len(segments)):
            outer = ".".join(segments[:depth])
            written = _written_type(settings, outer)
            if written is None:
                continue
            new, short = written
            if isinstance(before, str):
                problems.append(
                    f"{experiment.describe_case(cell, condition)}: cannot tell whether the "
                    f"condition replaces {outer}, since the base with the values of the grid "
                    f"is not a valid configuration ({before})"
                )
                break
            old = _component_type(before, outer)
            if old is not None and new != old:
                replaced.setdefault((outer, old, new), []).append(path)
                break
            if short:
                problems.append(
                    f"condition {condition!r} sets {outer}: {new}, and the grid varies {path} "
                    "inside it: set it in one place only"
                )
                break
    notes = [
        f"in condition {condition!r}, {outer} {old} is replaced by {new}: the grid "
        f"{'settings' if len(paths) > 1 else 'setting'} {', '.join(paths)} "
        f"{'have' if len(paths) > 1 else 'has'} no effect there"
        for (outer, old, new), paths in replaced.items()
    ]
    return notes, list(dict.fromkeys(problems))


# --------------------------------------------------------------------------- running


@dataclass(frozen=True, slots=True)
class RunOutcome:
    """What became of a run of an experiment.

    Attributes
    ----------
    run : PlannedRun
        The run.
    status : str
        ``completed`` or ``failed``.
    error : str or None
        Why it failed.
    headline : tuple of str
        Its headline values, as written in CSV files (empty if it failed).
    previous : bool
        Whether it had already been completed before the experiment was resumed.
    """

    run: PlannedRun
    status: Literal["completed", "failed"]
    error: str | None
    headline: tuple[str, ...]
    previous: bool = False


@dataclass(frozen=True, slots=True)
class ExperimentResult:
    """Outcome of an experiment.

    Attributes
    ----------
    path : Path
        Directory of the experiment.
    status : str
        ``completed``, or ``completed_with_failures`` if a run failed.
    outcomes : tuple of RunOutcome
        Every run, in the order of the plan.
    """

    path: Path
    status: Literal["completed", "completed_with_failures"]
    outcomes: tuple[RunOutcome, ...]

    @property
    def failed(self) -> int:
        """Number of runs that failed."""
        return sum(outcome.status == "failed" for outcome in self.outcomes)

    @property
    def previous(self) -> int:
        """Number of runs already completed before the experiment was resumed."""
        return sum(outcome.previous for outcome in self.outcomes)


def default_jobs() -> int:
    """Return the default number of processes: the available processors but one, at least 1.

    The processors available to this program are counted (``os.process_cpu_count``, new in
    Python 3.13), not all those of the machine; Python 3.12 counts those of the machine
    (``os.cpu_count``). The function is looked up rather than chosen by version, so that the
    same line runs, and is covered, on every version. On Windows the number is at most
    :data:`WINDOWS_MAX_PROCESSES`.
    """
    count: Callable[[], int | None] = getattr(os, "process_cpu_count", os.cpu_count)
    return _within_limit(max(1, (count() or 1) - 1))


WINDOWS_MAX_PROCESSES = 61
"""Most processes a pool may start on Windows.

``ProcessPoolExecutor`` refuses more there (``max_workers must be <= 61``): the system
call that waits for the processes handles a limited number of them.
"""


def _within_limit(processes: int) -> int:
    """Return ``processes``, lowered to :data:`WINDOWS_MAX_PROCESSES` on Windows.

    The platform is read from a local name, not compared directly, so that the type checker
    does not treat one of the two branches as unreachable on the system it runs on.
    """
    platform = sys.platform
    if platform == "win32":
        return min(processes, WINDOWS_MAX_PROCESSES)
    return processes


@dataclass(frozen=True, slots=True)
class _Task:
    """What a process needs to execute one run (sent to it with pickle)."""

    definition: ModelDefinition[Any]
    run: PlannedRun
    base_text: str
    origin: str
    base_dir: Path
    overrides: tuple[dict[str, Any], ...]
    runs: Path


def _execute(task: _Task) -> RunOutcome:
    """Load the configuration of a run, run it and record it; never raises for a failure."""
    try:
        loaded = task.definition.parse(
            task.base_text, origin=task.origin, base_dir=task.base_dir, overrides=task.overrides
        )
        result = run_single(task.definition, loaded, task.runs, run_id=task.run.run_id)
    except RunFailedError as error:
        cause = error.__cause__
        return RunOutcome(task.run, "failed", f"{type(cause).__name__}: {cause}", ())
    except Exception as error:
        return RunOutcome(task.run, "failed", f"{type(error).__name__}: {error}", ())
    return RunOutcome(
        task.run, "completed", None, tuple(format_value(value) for _, value in result.headline)
    )


def run_experiment(
    definition: ModelDefinition[Any],
    experiment: Experiment,
    output: str | Path,
    *,
    jobs: int | None = None,
    resume: str | Path | None = None,
    on_run: Callable[[RunOutcome], None] | None = None,
    clock: Callable[[], datetime] | None = None,
) -> ExperimentResult:
    """Run every run of an experiment and record them in a new directory.

    Parameters
    ----------
    definition : ModelDefinition
        The model.
    experiment : Experiment
        The experiment, loaded with :func:`load_experiment`.
    output : str or Path
        Directory in which the directory of the experiment is created.
    jobs : int, optional
        Number of processes; by default :func:`default_jobs`. Results do not depend on it.
        On Windows, at most :data:`WINDOWS_MAX_PROCESSES` processes are started.
    resume : str or Path, optional
        Directory of an interrupted run of the same experiment, to complete instead of
        creating a new one (``output`` is then not used).
    on_run : callable, optional
        Called with each outcome as runs end, in the order of the plan.
    clock : callable, optional
        Returns the current time (timezone-aware); for tests.

    Returns
    -------
    ExperimentResult
        The directory, the status and the outcome of every run.

    Raises
    ------
    ExperimentError
        If the configuration of a case is invalid (nothing is run), or ``resume`` is not
        the directory of this experiment.
    ValueError
        If ``jobs`` is less than 1, or if ``jobs`` is more than 1 and the model definition
        cannot be sent to other processes (it holds a ``lambda`` or a local function).
    """
    jobs = default_jobs() if jobs is None else jobs
    if jobs < 1:
        raise ValueError(f"The number of processes must be at least 1, got {jobs}.")
    if jobs > 1:
        try:
            pickle.dumps(definition)
        except Exception as error:
            raise ValueError(
                f"The model definition {definition.name!r} cannot be sent to other processes "
                f"({type(error).__name__}: {error}): define its functions at the top level "
                "of a module, or use one process (jobs=1)."
            ) from error
    now = clock if clock is not None else _utc_now
    warnings = check_experiment(definition, experiment)
    path = _directory(experiment, output, resume, now)
    started, started_at = time.perf_counter(), _timestamp(now())
    plan = experiment.runs()
    manifest = _manifest(definition, experiment, plan, jobs, warnings, resume is not None)
    manifest.update(status="running", started_at=started_at)
    write_json(path / "manifest.json", manifest)
    runs = path / "runs"
    runs.mkdir(exist_ok=True)
    previous = {run.run_id: _previous(definition, runs, run) for run in plan}
    tasks = [
        _Task(
            definition,
            run,
            experiment.base_text,
            f"{experiment.base_path} [{run.run_id}]",
            experiment.base_path.parent,
            experiment.overrides(run.cell, run.condition, run.seed),
            runs,
        )
        for run in plan
        if previous[run.run_id] is None
    ]
    outcomes: dict[str, RunOutcome] = {}
    try:
        for run in plan:
            done = previous[run.run_id]
            if done is not None:
                outcomes[run.run_id] = done
                if on_run is not None:
                    on_run(done)
        for outcome in _execute_all(tasks, jobs):
            outcomes[outcome.run.run_id] = outcome
            if on_run is not None:
                on_run(outcome)
    except BaseException:
        manifest.update(status="interrupted", finished_at=_timestamp(now()))
        write_json(path / "manifest.json", manifest)
        raise
    ordered = tuple(outcomes[run.run_id] for run in plan)
    _write_runs(path / "runs.csv", experiment, definition, ordered)
    _write_summaries(path / "summary", runs, definition, ordered)
    failed = sum(outcome.status == "failed" for outcome in ordered)
    status: Literal["completed", "completed_with_failures"] = (
        "completed" if failed == 0 else "completed_with_failures"
    )
    manifest.update(
        status=status,
        finished_at=_timestamp(now()),
        duration_seconds=round(time.perf_counter() - started, 3),
    )
    manifest["execution"].update(
        completed=len(ordered) - failed,
        failed=failed,
        previously_completed=sum(outcome.previous for outcome in ordered),
    )
    write_json(path / "manifest.json", manifest)
    return ExperimentResult(path, status, ordered)


def _execute_all(tasks: Sequence[_Task], jobs: int) -> Iterator[RunOutcome]:
    """Execute tasks in order, in this process or in ``jobs`` processes (``spawn``)."""
    if jobs == 1 or len(tasks) <= 1:
        for task in tasks:
            yield _execute(task)
        return
    workers = _within_limit(min(jobs, len(tasks)))
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
        yield from pool.map(_execute, tasks, chunksize=max(1, len(tasks) // (workers * 8)))


def _directory(
    experiment: Experiment,
    output: str | Path,
    resume: str | Path | None,
    now: Callable[[], datetime],
) -> Path:
    """Create the directory of a new experiment, or check the one to resume."""
    if resume is None:
        parent = Path(output)
        parent.mkdir(parents=True, exist_ok=True)
        path = parent / f"{experiment.settings.name}-{now().astimezone():%Y%m%d-%H%M%S}"
        path.mkdir()
        (path / "experiment.yaml").write_text(experiment.text, encoding="utf-8", newline="")
        (path / "base.yaml").write_text(experiment.base_text, encoding="utf-8", newline="")
        return path
    path = Path(resume)
    for name, text in (("experiment.yaml", experiment.text), ("base.yaml", experiment.base_text)):
        try:
            same = (path / name).read_text(encoding="utf-8") == text
        except OSError:
            same = False
        if not same:
            raise ExperimentError(
                str(experiment.path),
                [
                    f"cannot resume {path}: its {name} is missing or differs from the "
                    "current files; an experiment is resumed with the same files"
                ],
            )
    return path


def _previous(definition: ModelDefinition[Any], runs: Path, run: PlannedRun) -> RunOutcome | None:
    """Return the outcome of a run completed before, or move its incomplete directory away."""
    directory = runs / run.run_id
    if not directory.exists():
        return None
    manifest = _read_manifest(directory)
    if manifest.get("status") == "completed":
        return RunOutcome(
            run, "completed", None, _headline_from_files(definition, directory), previous=True
        )
    aside = runs / _INCOMPLETE
    aside.mkdir(exist_ok=True)
    number = 1
    while (aside / f"{run.run_id}-{number}").exists():
        number += 1
    directory.rename(aside / f"{run.run_id}-{number}")
    return None


def _read_manifest(directory: Path) -> dict[str, Any]:
    try:
        data = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _headline_from_files(definition: ModelDefinition[Any], directory: Path) -> tuple[str, ...]:
    """Read the headline values of a completed run from its summaries."""
    values = []
    for table, column in definition.headline:
        rows = _read_csv(directory / "summary" / f"{table}.csv")
        header, first = (rows[0], rows[1]) if len(rows) > 1 else ([], [])
        values.append(first[header.index(column)] if column in header else "")
    return tuple(values)


def _read_csv(path: Path) -> list[list[str]]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    return list(csv.reader(io.StringIO(text, newline="")))


def _write_runs(
    path: Path,
    experiment: Experiment,
    definition: ModelDefinition[Any],
    outcomes: Sequence[RunOutcome],
) -> None:
    grid = tuple(experiment.settings.grid)
    header = [
        "run_id",
        "cell",
        *grid,
        "condition",
        "repetition",
        "seed",
        "status",
        "error",
        *(column for _, column in definition.headline),
    ]
    rows: list[list[str]] = []
    for outcome in outcomes:
        run = outcome.run
        cell = experiment.cell_labels(run.cell)
        headline = outcome.headline or ("",) * len(definition.headline)
        rows.append(
            [
                run.run_id,
                str(run.cell),
                *(cell[name] for name in grid),
                run.condition,
                str(run.repetition),
                str(run.seed),
                outcome.status,
                outcome.error or "",
                *headline,
            ]
        )
    _write_csv(path, header, rows)


def _write_summaries(
    directory: Path, runs: Path, definition: ModelDefinition[Any], outcomes: Sequence[RunOutcome]
) -> None:
    """Concatenate the summaries of the completed runs, in the order of the plan.

    One run is read at a time and written before the next one is read: the rows of all the
    runs are never in memory together. A summary that no run has gives no file.
    """
    for summary in definition.summaries:
        tables = _tables(runs, summary.name, outcomes)
        first = next(tables, None)
        if first is None:
            continue
        header, *rows = first
        later = itertools.chain.from_iterable(table[1:] for table in tables)
        _write_csv(directory / f"{summary.name}.csv", header, itertools.chain(rows, later))


def _tables(runs: Path, summary: str, outcomes: Iterable[RunOutcome]) -> Iterator[list[list[str]]]:
    """Read a summary of the completed runs one run at a time, skipping runs without it."""
    for outcome in outcomes:
        if outcome.status != "completed":
            continue
        table = _read_csv(runs / outcome.run.run_id / "summary" / f"{summary}.csv")
        if table:
            yield table


def _write_csv(path: Path, header: Sequence[str], rows: Iterable[Sequence[str]]) -> None:
    """Write a CSV file in the format of the run files, replacing ``path`` atomically.

    Rows are written as they come, never gathered: ``rows`` can be a generator over more
    rows than memory holds.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(rows)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _manifest(
    definition: ModelDefinition[Any],
    experiment: Experiment,
    plan: Sequence[PlannedRun],
    jobs: int,
    warnings: Sequence[str],
    resumed: bool,
) -> dict[str, Any]:
    settings = experiment.settings
    return {
        "manifest_version": EXPERIMENT_MANIFEST_VERSION,
        "kind": "experiment",
        "name": settings.name,
        "model": definition.name,
        "status": "running",
        "started_at": None,
        "finished_at": None,
        "duration_seconds": None,
        "software": software_versions(),
        "files": {
            "experiment": "experiment.yaml",
            "base": "base.yaml",
            "runs": "runs.csv",
            "summaries": {
                summary.name: f"summary/{summary.name}.csv" for summary in definition.summaries
            },
            "run_directories": "runs",
        },
        "sources": {
            "experiment": experiment.path.name,
            "base": experiment.base_path.name,
            "base_seed_replaced": experiment.base_seed,
        },
        "plan": {
            "seeds": list(experiment.seeds),
            "conditions": list(settings.conditions),
            "grid": {name: _axis_json(axis) for name, axis in settings.grid.items()},
            "cells": len(experiment.cells),
            "runs": len(plan),
            "order": "cell, repetition, condition",
        },
        "execution": {
            "jobs": jobs,
            "start_method": "spawn",
            "resumed": resumed,
            "completed": None,
            "failed": None,
            "previously_completed": None,
        },
        "warnings": list(warnings),
    }


def _axis_json(axis: GridAxis) -> Any:
    """Return the values of an axis of the grid, for the manifest."""
    if isinstance(axis, LinkedValues):
        return {
            "set": [_jsonable(group) for group in axis.groups],
            "labels": [axis.label(index) for index in range(len(axis.groups))],
        }
    return [_jsonable(value) for value in axis]


def _jsonable(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, tuple | list):
        return [_jsonable(item) for item in value]
    return value


def _show(value: Any) -> str:
    """Write a value of the grid for a CSV cell or a message.

    Single values are written as in CSV files; lists and groups in YAML flow style.
    """
    if isinstance(value, Mapping | tuple | list):
        return yaml.safe_dump(_jsonable(value), default_flow_style=True, sort_keys=False).strip()
    return format_value(value)


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _timestamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
