"""Analysis of a finished experiment: tables, figures, manifest (ADR-0024, ADR-0026).

:func:`analyze_experiment` reads the directory of an experiment (ADR-0023), compares its
conditions with the metrics of the model (:mod:`gasp_sim.analysis`) and writes, in a new
directory ``analysis-<date>-<time>`` inside it::

    manifest.json            # settings, versions, metrics, description of every column
    condition_means.csv      # mean of every metric, per condition and cell
    paired_differences.csv   # condition - baseline, run by run, with intervals
    curves.csv               # metrics per time window, per condition and cell
    run_values.csv           # value of every metric in every run
    cells.csv                # with a grid: metrics across cells, side by side
    cell_differences.csv     # with a reference cell: every cell against it
    members.csv              # if the model declares members: one row per member and run
    member_differences.csv   # the same members, condition - baseline
    member_cell_differences.csv    # with groups of members and a reference cell
    member_group_differences.csv   # with contrasts between groups of members
    settings.yaml            # copy of the file of settings, if one was given
    figures/                 # curves, distributions, differences, effect per type

The settings come from the section ``analysis:`` of the experiment file, written before
the runs. A file of settings (ADR-0027), then the arguments given here, replace them; the
outputs then say that the settings differ from those declared.

What the experiment does not have is left out (ADR-0033): a metric whose summary was not
recorded, because the experiment was run with an earlier version, or has no row in any run,
because the model has nothing to report (work without tasks). The manifest says which.

The summaries of the experiment are read one run at a time (ADR-0029): only the summaries
of the members, which are short, are kept for the comparisons of members.
"""

from __future__ import annotations

import csv
import io
import itertools
import json
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from gasp_sim.analysis.cells import find_reference_cell
from gasp_sim.analysis.composition import CompositionResult, compose, descriptor_names
from gasp_sim.analysis.core import AnalysisError, AnalysisResult, Design, RunInfo, analyze
from gasp_sim.analysis.files import (
    TABLES,
    column_descriptions,
    read_rows,
    write_csv,
    write_tables,
)
from gasp_sim.analysis.groups import (
    GroupCellRow,
    GroupContrastRow,
    MemberData,
    check_groups,
    group_cell_differences,
    group_contrasts,
    member_data,
)
from gasp_sim.analysis.members import MemberSummaries, member_differences, member_table
from gasp_sim.analysis.metrics import Metric, RunTables, Value
from gasp_sim.analysis.settings import (
    DESCRIPTOR_STATISTICS,
    AnalysisSettings,
    CompositionSettings,
    descriptor_parts,
)
from gasp_sim.analysis.stats import CONFIDENCE
from gasp_sim.config.loader import ConfigError, read_yaml
from gasp_sim.experiment.batch import ExperimentSettings
from gasp_sim.experiment.definition import ModelDefinition
from gasp_sim.recording.files import write_json
from gasp_sim.recording.recorder import software_versions

__all__ = ["ANALYSIS_MANIFEST_VERSION", "ExperimentAnalysis", "analyze_experiment"]

#: Version of the layout of the manifest of an analysis; increased when it changes.
ANALYSIS_MANIFEST_VERSION = 1

_FINISHED = ("completed", "completed_with_failures")

_NOTE = (
    "Intervals measure the uncertainty due to the random draws of the simulation (Monte "
    "Carlo), under the assumptions of the model; they say nothing of real teams. With "
    "enough runs any difference, however small, has an interval that excludes 0: read the "
    "size of the differences first. No correction is made for multiple comparisons."
)

_MEMBERS_NOTE = (
    "The summaries of the members cover the whole run: their columns do not exclude the "
    "warm-up. A member is compared between two conditions only when its traits are the "
    "same in both runs."
)

_GROUPS_NOTE = (
    "A member of a group is compared only in the repetitions where its traits are the same "
    "in every run compared (the same person); the mean of the group is taken in every run "
    "first, then the interval over the repetitions, because the members of a run are not "
    "independent. On the log-odds scale, every member's value is turned into log-odds "
    "first; values of 0 or 1 are left out. The summaries of the members cover the whole "
    "run: they do not exclude the warm-up."
)

_REASON = (
    "Empty when repetitions were compared; otherwise why none could be: no completed runs, "
    "members not the same people (or absent) in any repetition, or no member with a value "
    "in every run (ADR-0028)."
)

#: Name of the copy of the file of settings in the directory of an analysis.
SETTINGS_COPY = "settings.yaml"


@dataclass(frozen=True)
class ExtraTable:
    """A table of the analysis whose columns depend on the model (ADR-0026)."""

    path: Path
    description: str
    columns: dict[str, str]


@dataclass(frozen=True)
class ExperimentAnalysis:
    """The outcome of :func:`analyze_experiment`.

    Attributes
    ----------
    path : Path
        Directory of the analysis.
    settings : AnalysisSettings
        Settings used.
    declared : AnalysisSettings
        Settings of the experiment file.
    changed : tuple of str
        Settings that differ from those declared.
    primary_metric : str or None
        Metric of the curves and distributions.
    result : AnalysisResult
        Everything computed.
    tables : dict of str to Path
        Files of the tables, by name.
    figures : tuple of Path
        Files of the figures.
    notes : tuple of str
        What the user should know about the tables: metrics left out because the experiment
        was recorded by an earlier version (ADR-0033), summaries of the members missing,
        members whose traits differ between conditions (ADR-0026), members of groups left
        out, tables of groups not written (ADR-0027).
    settings_file : Path or None
        File of settings given after the runs, if any (ADR-0027).
    """

    path: Path
    settings: AnalysisSettings
    declared: AnalysisSettings
    changed: tuple[str, ...]
    primary_metric: str | None
    result: AnalysisResult
    tables: dict[str, Path]
    figures: tuple[Path, ...]
    notes: tuple[str, ...] = ()
    settings_file: Path | None = None


def analyze_experiment(
    definition: ModelDefinition[Any],
    directory: str | Path,
    *,
    baseline: str | None = None,
    warmup_hours: float | None = None,
    figures: bool | None = None,
    figure_format: str | None = None,
    decline_start_hours: float | None = None,
    reference_cell: Mapping[str, Value] | None = None,
    settings_file: str | Path | None = None,
    clock: Callable[[], datetime] | None = None,
) -> ExperimentAnalysis:
    """Analyse a finished experiment and write the outputs in a new directory inside it.

    Parameters
    ----------
    definition : ModelDefinition
        The model of the experiment; it gives the metrics.
    directory : str or Path
        Directory of the experiment, as written by ``gasp-sim experiment``.
    baseline, warmup_hours, figures, figure_format, decline_start_hours, reference_cell
        Optional; replace the settings of the section ``analysis:`` of the experiment
        file, and those of the file of settings.
    settings_file : str or Path, optional
        YAML file of settings with the keys of the section ``analysis:`` (ADR-0027),
        merged key by key over those of the experiment file; used to give settings after
        the runs, such as groups of members. A copy is written in the analysis.
    clock : callable, optional
        Returns the current time (timezone-aware); for tests.

    Raises
    ------
    AnalysisError
        If the directory is not that of a finished experiment, or the experiment cannot
        be analysed with these settings (unknown baseline, warm-up that does not end
        where a time window starts, reference cell that is not a cell, invalid file of
        settings, groups of members without members...).
    """
    folder = Path(directory)
    experiment = _experiment_settings(folder)
    declared = experiment.analysis
    from_file, settings_text = (
        ({}, None) if settings_file is None else _settings_file(Path(settings_file))
    )
    given = {
        "baseline": baseline,
        "warmup_hours": warmup_hours,
        "figures": figures,
        "figure_format": figure_format,
        "decline_start_hours": decline_start_hours,
        "reference_cell": None if reference_cell is None else dict(reference_cell),
    }
    try:
        settings = AnalysisSettings.model_validate(
            {
                **declared.model_dump(),
                **from_file,
                **{key: value for key, value in given.items() if value is not None},
            }
        )
    except ValidationError as error:
        raise AnalysisError(_messages(error)) from None
    changed = tuple(
        name
        for name in AnalysisSettings.model_fields
        if getattr(settings, name) != getattr(declared, name)
    )
    across = _cell_metrics(definition, settings)
    design = _design(folder, experiment)
    reference = (
        None
        if settings.reference_cell is None
        else find_reference_cell(design.grid, design.cells, settings.reference_cell)
    )
    metrics, absent = _present_metrics(definition, folder)
    left_out = {
        metric.name: "; ".join(absent[name] for name in metric.summaries if name in absent)
        for metric in definition.analysis_metrics()
        if metric not in metrics
    }
    if settings.cell_metrics is None:
        across = tuple(name for name in across if name not in left_out)
    _check_present("cell_metrics", across, left_out)
    names = {name for metric in metrics for name in metric.summaries}
    members = definition.members
    if members is not None:
        members = members.without(absent, definition.member_columns())
    uses_members = [
        name for name in ("member_groups", "composition") if getattr(settings, name) is not None
    ]
    if uses_members and members is None:
        raise AnalysisError(
            f"{uses_members[0]}: model {definition.name!r} does not describe its members"
        )
    responses = _responses(definition, settings)
    _check_present("composition: responses", responses, left_out)
    missing: tuple[str, ...] = ()
    if members is not None:
        missing = tuple(
            name
            for name in members.summaries
            if name not in names and not (folder / "summary" / f"{name}.csv").exists()
        )
        names |= set(members.summaries) - set(missing)
        if uses_members and members.traits in missing:
            raise AnalysisError(
                f"{uses_members[0]}: the experiment has no summary {members.traits!r} of the "
                "traits of the members (recorded since gasp-sim 0.1); run it again to "
                "compare groups of members or relate the gain to the composition"
            )
    files = _summary_files(folder, design, names)
    # Filled while the runs are analysed, with the summaries of the members only.
    tables: dict[str, RunTables] = {}
    kept = () if members is None else members.summaries
    result = analyze(
        design,
        _runs(design, files, kept, tables),
        metrics,
        baseline=settings.baseline,
        warmup_hours=settings.warmup_hours,
        across_cells=across,
        decline_start_hours=settings.decline_start_hours,
        reference_cell=reference,
    )
    # Everything that can refuse the settings is checked before the directory is created.
    data = None if not uses_members or members is None else member_data(design, tables, members)
    if data is not None and settings.member_groups is not None:
        check_groups(data, settings.member_groups)
    composition = (
        None
        if data is None or settings.composition is None
        else _compose(design, data, result, settings.composition, responses, members)
    )
    now = (clock or _utc_now)()
    path = _new_directory(folder, now)
    written = write_tables(result, path, as_declared=not changed)
    extra, notes, report = _member_tables(definition, members, result, tables, missing, path)
    notes = (*_notes_on_metrics(definition, left_out), *notes)
    if data is not None and members is not None and report is not None:
        if settings.member_groups is not None:
            found, group_notes, report["groups"] = _group_tables(
                result, data, members, settings, not changed, path
            )
            extra.update(found)
            notes = (*notes, *group_notes)
        if composition is not None and settings.composition is not None:
            found, report["composition"] = _composition_tables(
                result, composition, settings.composition, responses, not changed, path
            )
            extra.update(found)
            notes = (*notes, *composition.notes)
    if settings_text is not None:
        (path / SETTINGS_COPY).write_text(settings_text, encoding="utf-8", newline="\n")
    drawn: tuple[Path, ...] = ()
    primary = definition.primary()
    if settings.figures:
        # matplotlib is imported only when figures are drawn: it takes time to load.
        from gasp_sim.viz.figures import draw_figures

        drawn = draw_figures(result, path / "figures", primary, settings.figure_format)
    manifest = _manifest(
        definition, experiment, settings, changed, result, written, drawn, path, now
    )
    manifest["metrics_left_out"] = left_out
    for name, table in extra.items():
        manifest["tables"][name] = {
            "file": table.path.name,
            "description": table.description,
            "columns": table.columns,
        }
    if report is not None:
        manifest["members"] = report
    manifest["settings_file"] = (
        None if settings_file is None else {"source": str(settings_file), "copy": SETTINGS_COPY}
    )
    write_json(path / "manifest.json", manifest)
    return ExperimentAnalysis(
        path=path,
        settings=settings,
        declared=declared,
        changed=changed,
        primary_metric=primary,
        result=result,
        tables={**written, **{name: table.path for name, table in extra.items()}},
        figures=drawn,
        notes=notes,
        settings_file=None if settings_file is None else Path(settings_file),
    )


def _settings_file(file: Path) -> tuple[dict[str, Any], str]:
    """Read a file of settings of the analysis: a mapping of the keys of ``analysis:``."""
    try:
        text = file.read_text(encoding="utf-8")
    except OSError as error:
        raise AnalysisError(f"cannot read {file} ({error.strerror})") from None
    try:
        raw = read_yaml(text, str(file))
    except ConfigError as error:
        raise AnalysisError(error.report()) from None
    if "analysis" in raw:
        raise AnalysisError(
            f"{file}: write the keys of the section analysis: at the top of the file "
            "(member_groups: ..., cell_metrics: ...), without analysis: above them"
        )
    try:
        AnalysisSettings.model_validate(raw)
    except ValidationError as error:
        raise AnalysisError(f"{file}: {_messages(error)}") from None
    return dict(raw), text


def _cell_metrics(definition: ModelDefinition[Any], settings: AnalysisSettings) -> tuple[str, ...]:
    """Return the metrics compared across cells: those of the settings, or the model's."""
    if settings.cell_metrics is None:
        return definition.across_cells()
    allowed = definition.single_value_metrics()
    unknown = [name for name in settings.cell_metrics if name not in allowed]
    if unknown:
        raise AnalysisError(
            f"cell_metrics: {', '.join(map(repr, unknown))} is not a metric of model "
            f"{definition.name!r} with one value per run (metrics: {', '.join(allowed)})"
        )
    return settings.cell_metrics


_GROUP_SCALES = {
    "absolute": "the scale of the measure",
    "logodds": "the log-odds of every member, then their mean",
}


def _group_tables(
    result: AnalysisResult,
    data: MemberData,
    members: MemberSummaries,
    settings: AnalysisSettings,
    as_declared: bool,
    path: Path,
) -> tuple[dict[str, ExtraTable], tuple[str, ...], dict[str, Any]]:
    """Write the comparisons of groups of members (ADR-0027)."""
    groups = settings.member_groups or {}
    design = result.design
    notes: list[str] = []
    extra: dict[str, ExtraTable] = {}
    report: dict[str, Any] = {
        "member_groups": {name: list(group) for name, group in groups.items()},
        "member_contrasts": [list(pair) for pair in settings.member_contrasts],
        "measures": list(members.compared),
        "logodds": list(members.proportions),
        "note": _GROUPS_NOTE,
    }
    grid_columns = {axis: f"Value of {axis} in the cell (grid)." for axis in design.grid}
    statistics = _difference_columns()
    if result.reference_cell is None:
        notes.append(
            "member_cell_differences.csv not written: comparing groups of members between "
            "cells needs a grid and a reference cell (reference_cell)"
        )
    else:
        rows = group_cell_differences(
            design, data, members, groups, result.baseline, result.reference_cell
        )
        header = (
            "group",
            "cell",
            *design.grid,
            "reference_cell",
            "condition",
            "measure",
            "scale",
            "comparison",
            "baseline",
            "pairs",
            "excluded_pairs",
            "members",
            "excluded_members",
            "reference_mean",
            "cell_mean",
            *statistics,
            "as_declared",
            "reason",
        )
        columns = {
            "group": "Group of members (member_groups).",
            "cell": "Cell of the grid compared with the reference cell, from 0.",
            **grid_columns,
            "reference_cell": "The reference cell, from 0.",
            "condition": "Condition.",
            "measure": "Result of the members compared, over the whole run.",
            "scale": (
                "absolute: the scale of the measure. logodds: every member's value in "
                "log-odds, then the mean of the group."
            ),
            "comparison": (
                "level: the mean of the group in the cell minus its mean in the reference "
                "cell, in this condition. gain: the gain of the group (this condition minus "
                "the baseline) in the cell minus its gain in the reference cell (an "
                "interaction)."
            ),
            "baseline": "For gain, the condition the gains are measured from; empty for level.",
            "pairs": "Repetitions compared.",
            "excluded_pairs": (
                "Repetitions left out: a run failed, or no member of the group could be compared."
            ),
            "members": "Mean number of members of the group compared per repetition.",
            "excluded_members": (
                "Members of the group left out, added up over the repetitions: traits that "
                "differ between the runs compared (not the same person), absent, or without "
                "value (in log-odds, also at 0 or 1)."
            ),
            "reference_mean": (
                "Mean in the reference cell over the repetitions kept: of the mean of the "
                "group (level) or of its gain (gain)."
            ),
            "cell_mean": (
                "Mean in the cell over the repetitions kept: of the mean of the group "
                "(level) or of its gain (gain)."
            ),
            **{
                name: text.format(what="cell - reference cell") for name, text in statistics.items()
            },
            "as_declared": "Whether the settings of the analysis are those of the experiment file.",
            "reason": _REASON,
        }
        extra["member_cell_differences"] = ExtraTable(
            write_csv(
                path,
                "member_cell_differences",
                header,
                [_group_cell_values(row, design, as_declared) for row in rows],
            ),
            "Every group of members compared between every cell and the reference cell, "
            "repetition by repetition, with only the members whose traits are the same in "
            "the runs compared: the difference of level in every condition and the "
            "difference of the gains over the baseline (ADR-0027).",
            columns,
        )
        left = sum(row.excluded_members for row in rows if row.scale == "absolute")
        report["cell_differences"] = {
            "rows": len(rows),
            "excluded_members": left,
        }
        empty = sorted({row.group for row in rows if row.difference.count == 0})
        if empty:
            notes.append(
                "member_cell_differences.csv: no member of "
                + ", ".join(map(repr, empty))
                + " is the same person in a cell and in the reference cell (its traits "
                "differ): those rows are empty"
            )
    if settings.member_contrasts:
        contrasts = group_contrasts(
            design, data, members, groups, settings.member_contrasts, result.baseline
        )
        header = (
            "first_group",
            "second_group",
            "cell",
            *design.grid,
            "condition",
            "measure",
            "scale",
            "comparison",
            "baseline",
            "pairs",
            "excluded_pairs",
            "first_members",
            "second_members",
            "excluded_members",
            "first_mean",
            "second_mean",
            *statistics,
            "as_declared",
            "reason",
        )
        columns = {
            "first_group": "First group of members; differences are first - second.",
            "second_group": "Second group of members.",
            "cell": "Cell of the grid, from 0.",
            **grid_columns,
            "condition": "Condition.",
            "measure": "Result of the members compared, over the whole run.",
            "scale": (
                "absolute: the scale of the measure. logodds: every member's value in "
                "log-odds, then the mean of the group."
            ),
            "comparison": (
                "level: the mean of the first group minus the mean of the second, in the "
                "runs of this condition. gain: the gain of the first group (this condition "
                "minus the baseline) minus the gain of the second."
            ),
            "baseline": "For gain, the condition the gains are measured from; empty for level.",
            "pairs": "Repetitions compared.",
            "excluded_pairs": (
                "Repetitions left out: a run failed, or a group has no member that could be "
                "compared."
            ),
            "first_members": "Mean number of members of the first group compared per repetition.",
            "second_members": (
                "Mean number of members of the second group compared per repetition."
            ),
            "excluded_members": (
                "Members of either group left out, added up over the repetitions: for gain, "
                "traits that differ between the baseline and the condition; absent, or "
                "without value (in log-odds, also at 0 or 1)."
            ),
            "first_mean": (
                "Mean over the repetitions kept of the mean (level) or of the gain (gain) of "
                "the first group."
            ),
            "second_mean": (
                "Mean over the repetitions kept of the mean (level) or of the gain (gain) of "
                "the second group."
            ),
            **{name: text.format(what="first - second") for name, text in statistics.items()},
            "as_declared": "Whether the settings of the analysis are those of the experiment file.",
            "reason": _REASON,
        }
        extra["member_group_differences"] = ExtraTable(
            write_csv(
                path,
                "member_group_differences",
                header,
                [_group_contrast_values(row, design, as_declared) for row in contrasts],
            ),
            "Pairs of groups of members compared in every cell, in the same runs, repetition "
            "by repetition: the difference of their levels in every condition and of their "
            "gains over the baseline (ADR-0027).",
            columns,
        )
        report["contrasts"] = {"rows": len(contrasts)}
    return extra, tuple(notes), report


def _responses(definition: ModelDefinition[Any], settings: AnalysisSettings) -> tuple[str, ...]:
    """Return the responses related to the composition: those declared, or the primary."""
    if settings.composition is None:
        return ()
    allowed = definition.single_value_metrics()
    if settings.composition.responses is None:
        primary = definition.primary()
        if primary is None:
            raise AnalysisError(
                f"composition: model {definition.name!r} has no primary metric; name the "
                f"responses (metrics: {', '.join(allowed)})"
            )
        return (primary,)
    unknown = [name for name in settings.composition.responses if name not in allowed]
    if unknown:
        raise AnalysisError(
            f"composition: responses: {', '.join(map(repr, unknown))} is not a metric of model "
            f"{definition.name!r} with one value per run (metrics: {', '.join(allowed)})"
        )
    return settings.composition.responses


def _compose(
    design: Design,
    data: MemberData,
    result: AnalysisResult,
    settings: CompositionSettings,
    responses: tuple[str, ...],
    members: MemberSummaries | None,
) -> CompositionResult:
    """Check the columns of the members, then relate the gain to the composition."""
    columns = {key for traits, _ in data.runs.values() for row in traits.values() for key in row}
    unknown = [name for name in settings.traits if name not in columns]
    if unknown:
        found = sorted(columns - {"agent" if members is None else members.column})
        raise AnalysisError(
            f"composition: traits: {', '.join(map(repr, unknown))} is not a column of the "
            f"summary of the members (columns: {', '.join(found)})"
        )
    return compose(design, data, result, settings, responses)


def _composition_tables(
    result: AnalysisResult,
    composition: CompositionResult,
    settings: CompositionSettings,
    responses: tuple[str, ...],
    as_declared: bool,
    path: Path,
) -> tuple[dict[str, ExtraTable], dict[str, Any]]:
    """Write the descriptors of the teams, the correlations and the models (ADR-0028)."""
    design = result.design
    descriptors = descriptor_names(settings.traits)
    gains = [
        (response, condition)
        for response in responses
        for condition in design.conditions
        if condition != result.baseline
    ]
    grid_columns = {axis: f"Value of {axis} in the cell (grid)." for axis in design.grid}
    header = (
        "cell",
        *design.grid,
        "repetition",
        "seed",
        "same_traits",
        *descriptors,
        *(f"{response}_{result.baseline}" for response in responses),
        *(f"{response}_gain_{condition}" for response, condition in gains),
    )
    columns: dict[str, str] = {
        "cell": "Cell of the grid, from 0.",
        **grid_columns,
        "repetition": "Repetition: one team, the same in every condition (same seed).",
        "seed": "Seed of the repetition.",
        "same_traits": (
            "Whether every member has the same row of traits in every condition; if not, the "
            "team is left out of the correlations and models."
        ),
    }
    for descriptor in descriptors:
        trait, statistic = descriptor_parts(descriptor, settings.traits) or (descriptor, "")
        columns[descriptor] = (
            f"{trait} of the members, {DESCRIPTOR_STATISTICS[statistic]}, in the baseline."
        )
    for response in responses:
        columns[f"{response}_{result.baseline}"] = (
            f"{response} in the baseline ({result.baseline}): the level."
        )
    for response, condition in gains:
        columns[f"{response}_gain_{condition}"] = (
            f"{response} in {condition} minus {response} in {result.baseline}, same team."
        )
    teams = [
        [
            team.cell,
            *design.cells[team.cell],
            team.repetition,
            team.seed,
            team.same_traits,
            *(team.descriptors[name] for name in descriptors),
            *(team.levels[response] for response in responses),
            *(team.gains[response, condition] for response, condition in gains),
        ]
        for team in composition.teams.teams
    ]
    extra = {
        "team_descriptors": ExtraTable(
            write_csv(path, "team_descriptors", header, teams),
            "One row per team (a cell and a repetition): descriptors of the team computed "
            "from the members of the baseline, the level of every response in the baseline "
            "and its gain in every other condition (ADR-0028).",
            columns,
        )
    }
    response_columns = {
        "response": "Metric related to the composition.",
        "comparison": (
            "level: the metric in the baseline. gain: the metric in the condition minus the "
            "metric in the baseline, same team."
        ),
        "condition": "Condition (for level, the baseline).",
        "baseline": "For gain, the condition the gains are measured from; empty for level.",
    }
    header = (
        "cell",
        *design.grid,
        "response",
        "comparison",
        "condition",
        "baseline",
        "descriptor",
        "r",
        "ci_low",
        "ci_high",
        "teams",
        "status",
        "as_declared",
    )
    rows = [
        [
            row.cell,
            *design.cells[row.cell],
            row.response,
            row.comparison,
            row.condition,
            row.baseline,
            row.descriptor,
            row.r,
            row.low,
            row.high,
            row.teams,
            row.status,
            as_declared,
        ]
        for row in composition.correlations
    ]
    extra["composition_correlations"] = ExtraTable(
        write_csv(path, "composition_correlations", header, rows),
        "Correlation of every descriptor of the team with every response, over the teams "
        "of each cell, with a 95 % interval from Fisher's transformation (ADR-0028).",
        {
            "cell": "Cell of the grid, from 0.",
            **grid_columns,
            **response_columns,
            "descriptor": "Descriptor of the team (see team_descriptors.csv).",
            "r": "Pearson's correlation of the descriptor with the response over the teams.",
            "ci_low": "Lower bound of the 95 % interval (Fisher's transformation).",
            "ci_high": "Upper bound of the 95 % interval (Fisher's transformation).",
            "teams": "Teams used: same members in every condition and a value.",
            "status": "ok, or why there is no value (too few teams, constant values).",
            "as_declared": "Whether the settings of the analysis are those of the experiment file.",
        },
    )
    report: dict[str, Any] = {
        "traits": list(settings.traits),
        "responses": list(responses),
        "models": {name: list(terms) for name, terms in settings.models.items()},
        "teams": len(composition.teams.teams),
        "teams_without_baseline": composition.teams.missing,
        "teams_with_other_members": sum(
            1 for team in composition.teams.teams if not team.same_traits
        ),
    }
    if not settings.models:
        return extra, report
    header = (
        "cell",
        *design.grid,
        "model",
        "response",
        "comparison",
        "condition",
        "baseline",
        "term",
        "coefficient",
        "standard_error",
        "ci_low",
        "ci_high",
        "coefficient_per_sd",
        "ci_low_per_sd",
        "ci_high_per_sd",
        "vif",
        "teams",
        "excluded_teams",
        "r_squared",
        "status",
        "as_declared",
    )
    rows = [
        [
            row.cell,
            *design.cells[row.cell],
            row.model,
            row.response,
            row.comparison,
            row.condition,
            row.baseline,
            row.term,
            row.coefficient,
            row.standard_error,
            row.low,
            row.high,
            row.per_sd,
            row.per_sd_low,
            row.per_sd_high,
            row.vif,
            row.teams,
            row.excluded,
            row.r_squared,
            row.status,
            as_declared,
        ]
        for row in composition.effects
    ]
    extra["composition_effects"] = ExtraTable(
        write_csv(path, "composition_effects", header, rows),
        "Linear models of every response on descriptors of the team, in each cell: ordinary "
        "least squares with an intercept, main effects only, HC3 standard errors and 95 % "
        "Student intervals with n - k - 1 degrees of freedom (ADR-0028).",
        {
            "cell": "Cell of the grid, from 0.",
            **grid_columns,
            "model": "Model (composition: models).",
            **response_columns,
            "term": "Descriptor of the team, or intercept.",
            "coefficient": "Change of the response for one unit of the descriptor.",
            "standard_error": "Standard error robust to heteroscedasticity (HC3).",
            "ci_low": "Lower bound of the 95 % Student interval of the coefficient.",
            "ci_high": "Upper bound of the 95 % Student interval of the coefficient.",
            "coefficient_per_sd": (
                "Change of the response for one standard deviation of the descriptor between "
                "the teams (sample standard deviation over the teams used); empty for the "
                "intercept."
            ),
            "ci_low_per_sd": "Lower bound of the interval, per standard deviation.",
            "ci_high_per_sd": "Upper bound of the interval, per standard deviation.",
            "vif": (
                "Variance inflation factor of the descriptor: 1 / (1 - R²) of it on the other "
                "descriptors of the model; empty for the intercept."
            ),
            "teams": "Teams used: same members in every condition and a value.",
            "excluded_teams": "Teams of the cell left out (other members, failed run, no value).",
            "r_squared": "Share of the variance of the response the model accounts for.",
            "status": (
                "ok, or why the model has no value (too few teams, constant descriptor, "
                "descriptors that depend linearly on each other)."
            ),
            "as_declared": "Whether the settings of the analysis are those of the experiment file.",
        },
    )
    return extra, report


def _difference_columns() -> dict[str, str]:
    return {
        "difference": "Mean of the differences ({what}), repetition by repetition.",
        "difference_sd": "Standard deviation of the differences.",
        "ci_low": "Lower bound of the 95 % Student interval of the mean difference.",
        "ci_high": "Upper bound of the 95 % Student interval of the mean difference.",
        "positive_share": "Share of the repetitions where the difference ({what}) is above 0.",
    }


def _group_cell_values(row: GroupCellRow, design: Design, as_declared: bool) -> list[object]:
    summary = row.difference
    return [
        row.group,
        row.cell,
        *design.cells[row.cell],
        row.reference_cell,
        row.condition,
        row.measure,
        row.scale,
        row.comparison,
        row.baseline,
        summary.count,
        row.excluded,
        row.members,
        row.excluded_members,
        row.reference_mean,
        row.cell_mean,
        summary.mean,
        summary.sd,
        summary.low,
        summary.high,
        summary.positive_share,
        as_declared,
        row.reason,
    ]


def _group_contrast_values(
    row: GroupContrastRow, design: Design, as_declared: bool
) -> list[object]:
    summary = row.difference
    return [
        row.first,
        row.second,
        row.cell,
        *design.cells[row.cell],
        row.condition,
        row.measure,
        row.scale,
        row.comparison,
        row.baseline,
        summary.count,
        row.excluded,
        row.first_members,
        row.second_members,
        row.excluded_members,
        row.first_mean,
        row.second_mean,
        summary.mean,
        summary.sd,
        summary.low,
        summary.high,
        summary.positive_share,
        as_declared,
        row.reason,
    ]


def _member_tables(
    definition: ModelDefinition[Any],
    members: MemberSummaries | None,
    result: AnalysisResult,
    tables: Mapping[str, RunTables],
    missing: tuple[str, ...],
    path: Path,
) -> tuple[dict[str, ExtraTable], tuple[str, ...], dict[str, Any] | None]:
    """Write ``members.csv`` and ``member_differences.csv`` if the model has members."""
    if members is None:
        return {}, (), None
    design = result.design
    descriptions = {
        "run_id": "Run.",
        "condition": "Condition.",
        "cell": "Cell of the grid, from 0.",
        **{axis: f"Value of {axis} in the cell (grid)." for axis in design.grid},
        "repetition": "Repetition, from 0.",
        "seed": "Seed of the run, shared by the runs of the same repetition.",
        **definition.member_descriptions(),
        members.column: "Member of the team, from 0.",
    }
    notes: list[str] = []
    joined = member_table(design, tables, members, definition.member_columns(), missing)
    extra = {
        "members": ExtraTable(
            write_csv(path, "members", joined.header, joined.rows),
            "One row per member of every completed run: the traits of the member, then its "
            "results over the whole run (ADR-0026).",
            {column: descriptions[column] for column in joined.header},
        )
    }
    report: dict[str, Any] = {
        "traits": members.traits,
        "results": list(members.results),
        "compared": list(members.compared),
        "missing_summaries": list(missing),
        "note": _MEMBERS_NOTE,
    }
    if missing:
        notes.append(
            "summaries of the members missing (recorded since gasp-sim 0.1; run the "
            f"experiment again to have them): {', '.join(missing)}; their columns are empty"
        )
    if members.traits in missing:
        notes.append(
            "member_differences.csv not written: without the traits of the members, the "
            "same member cannot be recognised in two conditions"
        )
        return extra, tuple(notes), report
    compared = member_differences(design, tables, members, result.baseline)
    suffixes = {
        "baseline": f"in the baseline ({result.baseline}).",
        "condition": "in the condition.",
        "difference": "difference, condition - baseline; empty if the traits differ.",
    }
    differences = {
        "cell": "Cell of the grid, from 0.",
        **{axis: f"Value of {axis} in the cell (grid)." for axis in design.grid},
        "condition": "Condition compared with the baseline.",
        "baseline": "Condition it is compared with.",
        "repetition": "Repetition, from 0.",
        "seed": "Seed of the two runs.",
        members.column: "Member of the team, from 0.",
        "baseline_run_id": "Run of the baseline.",
        "condition_run_id": "Run of the condition.",
        "same_traits": (
            f"Whether the member has the same row of the summary {members.traits!r} in both "
            "runs; if not, the differences are empty."
        ),
        **{
            f"{name}_{suffix}": (f"{name} of the member over the whole run, {text}")
            for name in members.compared
            for suffix, text in suffixes.items()
        },
    }
    extra["member_differences"] = ExtraTable(
        write_csv(path, "member_differences", compared.header, compared.rows),
        "Every member compared between every condition and the baseline, in the runs of the "
        "same repetition (same seed): the results compared and their difference (ADR-0026).",
        {column: differences[column] for column in compared.header},
    )
    report.update(
        pairs=compared.pairs,
        excluded_pairs=compared.excluded_pairs,
        members_with_different_traits=compared.different,
    )
    if compared.different:
        notes.append(
            f"{compared.different} member rows have traits that differ between the baseline "
            "and the condition (a condition changes how members are drawn): their "
            "differences are empty in member_differences.csv"
        )
    return extra, tuple(notes), report


def _messages(error: ValidationError) -> str:
    parts = []
    for detail in error.errors(include_url=False):
        location = ".".join(str(part) for part in detail["loc"])
        parts.append(f"{location}: {str(detail['msg']).removeprefix('Value error, ')}")
    return "; ".join(parts)


def _experiment_settings(folder: Path) -> ExperimentSettings:
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = None
    if not isinstance(manifest, dict) or manifest.get("kind") != "experiment":
        raise AnalysisError(
            f"{folder} is not the directory of an experiment (no manifest of an experiment)"
        )
    status = manifest.get("status")
    if status not in _FINISHED:
        raise AnalysisError(
            f"the experiment in {folder} has not finished (status {status!r}); complete it "
            "with gasp-sim experiment --resume"
        )
    file = folder / "experiment.yaml"
    try:
        raw = read_yaml(file.read_text(encoding="utf-8"), str(file))
        return ExperimentSettings.model_validate(raw)
    except OSError as error:
        raise AnalysisError(f"cannot read {file} ({error.strerror})") from None
    except ConfigError as error:
        raise AnalysisError(error.report()) from None
    except ValidationError as error:
        raise AnalysisError(f"{file}: {_messages(error)}") from None


def _design(folder: Path, experiment: ExperimentSettings) -> Design:
    file = folder / "runs.csv"
    try:
        text = file.read_text(encoding="utf-8")
    except OSError as error:
        raise AnalysisError(f"cannot read {file} ({error.strerror})") from None
    reader = csv.reader(io.StringIO(text, newline=""))
    header = next(reader)
    grid = tuple(header[header.index("cell") + 1 : header.index("condition")])
    cells: dict[int, tuple[str, ...]] = {}
    runs = []
    for row in reader:
        record = dict(zip(header, row, strict=True))
        cell = int(record["cell"])
        cells.setdefault(cell, tuple(record[path] for path in grid))
        completed = record["status"] == "completed"
        runs.append(
            RunInfo(
                run_id=record["run_id"],
                cell=cell,
                condition=record["condition"],
                repetition=int(record["repetition"]),
                seed=int(record["seed"]),
                completed=completed,
                tick_minutes=_tick_minutes(folder, record["run_id"]) if completed else None,
            )
        )
    if not any(run.completed for run in runs):
        raise AnalysisError(f"no run of the experiment in {folder} completed")
    return Design(
        conditions=tuple(experiment.conditions),
        grid=grid,
        cells=tuple(cells[index] for index in sorted(cells)),
        runs=tuple(runs),
    )


def _tick_minutes(folder: Path, run_id: str) -> int:
    file = folder / "runs" / run_id / "manifest.json"
    try:
        minutes = json.loads(file.read_text(encoding="utf-8"))["time"]["tick_minutes"]
    except (OSError, ValueError, KeyError, TypeError):
        raise AnalysisError(f"cannot read the length of a tick in {file}") from None
    return int(minutes)


#: Why a summary is not read: not recorded by the version that ran the experiment.
_NOT_RECORDED = (
    "the experiment has no summary {name!r} (recorded by an earlier version of gasp-sim)"
)
#: Why a summary is not read: nothing to report.
_NO_ROW = "the summary {name!r} has no row in any run"


def _present_metrics(
    definition: ModelDefinition[Any], folder: Path
) -> tuple[tuple[Metric, ...], dict[str, str]]:
    """Return the metrics that the experiment can have, and why summaries are absent (ADR-0033).

    The manifest of the experiment lists the summaries recorded: one that is listed but
    whose file is gone is not absent, it is an error, found later. The primary metric is
    always kept, so that an experiment without it is refused rather than half analysed.
    """
    metrics = definition.analysis_metrics()
    recorded = _recorded_summaries(folder)
    names = {name for metric in metrics for name in metric.summaries}
    if definition.members is not None:
        names |= set(definition.members.results)
    absent = {}
    for name in sorted(names):
        if recorded is not None and name not in recorded:
            absent[name] = _NOT_RECORDED.format(name=name)
        elif not _has_rows(folder / "summary" / f"{name}.csv"):
            absent[name] = _NO_ROW.format(name=name)
    primary = definition.primary()
    return (
        tuple(
            metric
            for metric in metrics
            if metric.name == primary or not set(metric.summaries) & absent.keys()
        ),
        absent,
    )


def _recorded_summaries(folder: Path) -> set[str] | None:
    """Return the summaries listed by the manifest of the experiment; ``None`` if it has no list."""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    listed = manifest.get("files", {}).get("summaries")
    return set(listed) if isinstance(listed, dict) else None


def _has_rows(file: Path) -> bool:
    """Whether a summary has a row; a missing file is left to :func:`_summary_files`."""
    if not file.exists():
        return True
    with file.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        next(reader, None)
        return any(reader)


def _check_present(setting: str, names: Sequence[str], left_out: Mapping[str, str]) -> None:
    """Refuse settings that name a metric the experiment does not have."""
    for name in names:
        if name in left_out:
            raise AnalysisError(f"{setting}: {name!r} has no value here: {left_out[name]}")


def _notes_on_metrics(
    definition: ModelDefinition[Any], left_out: Mapping[str, str]
) -> tuple[str, ...]:
    """Tell which metrics an earlier version did not record.

    A summary without any row (no tasks) is expected, and only said in the manifest.
    """
    reasons: dict[str, list[str]] = {}
    for metric in definition.analysis_metrics():
        for name in metric.summaries:
            reason = _NOT_RECORDED.format(name=name)
            if reason in left_out.get(metric.name, ""):
                reasons.setdefault(reason, []).append(metric.name)
    return tuple(
        f"metrics left out: {', '.join(names)}; {reason}" for reason, names in reasons.items()
    )


def _summary_files(folder: Path, design: Design, names: set[str]) -> dict[str, Path]:
    """Return the files of the summaries, once checked that their rows can be read in order.

    An experiment writes the rows of every run together, in the order of the plan
    (ADR-0023). A file sorted or edited since would give a run only some of its rows.
    """
    order = {run.run_id: index for index, run in enumerate(design.runs) if run.completed}
    files = {}
    for name in sorted(names):
        file = folder / "summary" / f"{name}.csv"
        if not file.exists():
            raise AnalysisError(f"the summary {name!r} is missing ({file})")
        with file.open(encoding="utf-8", newline="") as stream:
            reader = csv.reader(stream)
            column = next(reader, ["run_id"]).index("run_id")
            last = -1
            for row in reader:
                index = order.get(row[column], last) if row else last
                if index < last:
                    raise AnalysisError(
                        f"the rows of {file} are not in the order of the runs of the "
                        f"experiment (run {row[column]}): the file was sorted or edited. "
                        f"Write it again with 'gasp-sim experiment FILE --resume {folder}', "
                        "where FILE is the experiment file; the completed runs are kept"
                    )
                last = index
        files[name] = file
    return files


def _runs(
    design: Design, files: Mapping[str, Path], kept: Sequence[str], tables: dict[str, RunTables]
) -> Iterator[tuple[str, RunTables]]:
    """Read the summaries of the completed runs one run at a time, in the order of the plan.

    The summaries named in ``kept`` are also stored in ``tables``, by run; the rows of the
    others are forgotten once the run has been analysed.
    """
    completed = {run.run_id for run in design.runs if run.completed}
    streams = {name: _by_run(file, completed) for name, file in files.items()}
    heads = {name: next(stream, None) for name, stream in streams.items()}
    for run in design.runs:
        if not run.completed:
            continue
        found: dict[str, list[dict[str, Value]]] = {}
        for name, stream in streams.items():
            head = heads[name]
            if head is not None and head[0] == run.run_id:
                found[name] = head[1]
                heads[name] = next(stream, None)
        tables[run.run_id] = RunTables({name: found[name] for name in kept if name in found})
        yield run.run_id, RunTables(found)


def _by_run(file: Path, completed: Collection[str]) -> Iterator[tuple[str, list[dict[str, Value]]]]:
    """Read a summary as the rows of each completed run, one run after the other."""
    rows = (row for row in read_rows(file) if str(row["run_id"]) in completed)
    for run_id, found in itertools.groupby(rows, key=lambda row: str(row["run_id"])):
        yield run_id, list(found)


def _new_directory(folder: Path, now: datetime) -> Path:
    stem = f"analysis-{now.astimezone():%Y%m%d-%H%M%S}"
    path, number = folder / stem, 1
    while path.exists():
        number += 1
        path = folder / f"{stem}-{number}"
    path.mkdir()
    return path


def _manifest(
    definition: ModelDefinition[Any],
    experiment: ExperimentSettings,
    settings: AnalysisSettings,
    changed: tuple[str, ...],
    result: AnalysisResult,
    tables: Mapping[str, Path],
    figures: tuple[Path, ...],
    path: Path,
    now: datetime,
) -> dict[str, Any]:
    runs = result.design.runs
    completed = sum(run.completed for run in runs)
    grid = result.design.grid
    return {
        "manifest_version": ANALYSIS_MANIFEST_VERSION,
        "kind": "analysis",
        "experiment": experiment.name,
        "model": definition.name,
        "created_at": now.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "software": {
            **software_versions(),
            "scipy": _installed("scipy"),
            "matplotlib": _installed("matplotlib"),
        },
        "settings": settings.model_dump(),
        "declared": experiment.analysis.model_dump(),
        "as_declared": not changed,
        "changed_after_runs": list(changed),
        "baseline": result.baseline,
        "reference_cell": (
            None
            if result.reference_cell is None
            else {
                "cell": result.reference_cell,
                "values": dict(zip(grid, result.design.cells[result.reference_cell], strict=True)),
            }
        ),
        "decline_start_hours": result.decline_start_hours,
        "statistics": {
            "confidence": CONFIDENCE,
            "interval": "Student, n - 1 degrees of freedom",
            "pairing": "the runs of the same repetition share their seed",
            "logodds": "pairs with a value of 0 or 1 are left out on this scale, and counted",
            "note": _NOTE,
        },
        "runs": {"planned": len(runs), "completed": completed, "failed": len(runs) - completed},
        "primary_metric": definition.primary(),
        "metrics": [
            {
                "name": info.name,
                "description": info.description,
                "proportion": info.proportion,
                "warmup_excluded": info.warmup_excluded,
            }
            for info in result.metrics
        ],
        "tables": {
            name: {
                "file": file.name,
                "description": TABLES[name][0],
                "columns": dict(
                    column_descriptions(
                        name, () if name == "run_values" else grid, result.across_cells
                    )
                ),
            }
            for name, file in tables.items()
        },
        "figures": [figure.relative_to(path).as_posix() for figure in figures],
    }


def _installed(distribution: str) -> str | None:
    try:
        return version(distribution)
    except PackageNotFoundError:
        return None


def _utc_now() -> datetime:
    return datetime.now(UTC)
