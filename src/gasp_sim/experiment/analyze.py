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
    figures/                 # curves, distributions, differences, effect per type

The settings come from the section ``analysis:`` of the experiment file, written before
the runs; arguments given here replace them, and the outputs then say that the settings
differ from those declared.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from gasp_sim.analysis.cells import find_reference_cell
from gasp_sim.analysis.core import AnalysisError, AnalysisResult, Design, RunInfo, analyze
from gasp_sim.analysis.files import (
    TABLES,
    column_descriptions,
    read_table,
    write_csv,
    write_tables,
)
from gasp_sim.analysis.members import member_differences, member_table
from gasp_sim.analysis.metrics import RunTables, Value
from gasp_sim.analysis.settings import AnalysisSettings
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
        What the user should know about the tables: summaries of the members missing,
        members whose traits differ between conditions (ADR-0026).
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
        file.
    clock : callable, optional
        Returns the current time (timezone-aware); for tests.

    Raises
    ------
    AnalysisError
        If the directory is not that of a finished experiment, or the experiment cannot
        be analysed with these settings (unknown baseline, warm-up that does not end
        where a time window starts, reference cell that is not a cell...).
    """
    folder = Path(directory)
    experiment = _experiment_settings(folder)
    declared = experiment.analysis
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
                **{key: value for key, value in given.items() if value is not None},
            }
        )
    except ValidationError as error:
        raise AnalysisError(_messages(error)) from None
    changed = tuple(name for name in given if getattr(settings, name) != getattr(declared, name))
    design = _design(folder, experiment)
    reference = (
        None
        if settings.reference_cell is None
        else find_reference_cell(design.grid, design.cells, settings.reference_cell)
    )
    metrics = definition.analysis_metrics()
    names = {name for metric in metrics for name in metric.summaries}
    members = definition.members
    missing: tuple[str, ...] = ()
    if members is not None:
        missing = tuple(
            name
            for name in members.summaries
            if name not in names and not (folder / "summary" / f"{name}.csv").exists()
        )
        names |= set(members.summaries) - set(missing)
    tables = _tables(folder, design, names)
    result = analyze(
        design,
        tables,
        metrics,
        baseline=settings.baseline,
        warmup_hours=settings.warmup_hours,
        across_cells=definition.across_cells(),
        decline_start_hours=settings.decline_start_hours,
        reference_cell=reference,
    )
    now = (clock or _utc_now)()
    path = _new_directory(folder, now)
    written = write_tables(result, path, as_declared=not changed)
    extra, notes, report = _member_tables(definition, result, tables, missing, path)
    drawn: tuple[Path, ...] = ()
    primary = definition.primary()
    if settings.figures:
        # matplotlib is imported only when figures are drawn: it takes time to load.
        from gasp_sim.viz.figures import draw_figures

        drawn = draw_figures(result, path / "figures", primary, settings.figure_format)
    manifest = _manifest(
        definition, experiment, settings, changed, result, written, drawn, path, now
    )
    for name, table in extra.items():
        manifest["tables"][name] = {
            "file": table.path.name,
            "description": table.description,
            "columns": table.columns,
        }
    if report is not None:
        manifest["members"] = report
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
    )


def _member_tables(
    definition: ModelDefinition[Any],
    result: AnalysisResult,
    tables: Mapping[str, RunTables],
    missing: tuple[str, ...],
    path: Path,
) -> tuple[dict[str, ExtraTable], tuple[str, ...], dict[str, Any] | None]:
    """Write ``members.csv`` and ``member_differences.csv`` if the model has members."""
    members = definition.members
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


def _tables(folder: Path, design: Design, names: set[str]) -> dict[str, RunTables]:
    rows: dict[str, dict[str, list[dict[str, Value]]]] = {
        run.run_id: {} for run in design.runs if run.completed
    }
    for name in sorted(names):
        file = folder / "summary" / f"{name}.csv"
        if not file.exists():
            raise AnalysisError(f"the summary {name!r} is missing ({file})")
        for row in read_table(file):
            run_id = str(row["run_id"])
            if run_id in rows:
                rows[run_id].setdefault(name, []).append(row)
    return {run_id: RunTables(found) for run_id, found in rows.items()}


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
