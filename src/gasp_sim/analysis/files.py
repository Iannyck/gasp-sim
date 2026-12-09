r"""Reading of summary files and writing of the tables of an analysis (ADR-0024).

Tables are written in the format of the run files (ADR-0015): comma separator, decimal
point, UTF-8, ``\n`` line endings, numbers without loss, ``true``/``false``, empty cells
for missing values. Every table starts with the columns that locate a row (cell, values
of the grid, condition, metric, group), so that it can be filtered in a spreadsheet.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from gasp_sim.analysis.core import AnalysisResult
from gasp_sim.analysis.metrics import Value
from gasp_sim.analysis.stats import MeanSummary
from gasp_sim.recording.tables import format_value

__all__ = ["TABLES", "parse_value", "read_table", "write_tables"]

_INTEGER = re.compile(r"-?[0-9]+")

#: Tables of an analysis: file name, description, and description of every column. The
#: columns of the grid (one per dotted path) come after ``cell``.
TABLES: dict[str, tuple[str, dict[str, str]]] = {
    "condition_means": (
        "Mean of every metric for every condition and cell, over the completed runs.",
        {
            "cell": "Cell of the grid, from 0.",
            "condition": "Condition.",
            "metric": "Metric.",
            "group": "Group of the metric (for example the message type); empty if none.",
            "runs": "Runs with a value.",
            "missing": "Completed or failed runs without a value.",
            "mean": "Mean over the runs.",
            "sd": "Standard deviation over the runs.",
            "ci_low": "Lower bound of the 95 % Student interval of the mean.",
            "ci_high": "Upper bound of the 95 % Student interval of the mean.",
            "warmup_hours": "Working hours excluded from the start of every run.",
            "warmup_excluded": "Whether this metric excludes the warm-up (metrics per window).",
            "as_declared": "Whether the settings of the analysis are those of the experiment file.",
        },
    ),
    "paired_differences": (
        "Difference between every condition and the baseline, repetition by repetition "
        "(the two runs share their seed), on the scale of the metric and, for proportions, "
        "in log-odds.",
        {
            "cell": "Cell of the grid, from 0.",
            "condition": "Condition compared with the baseline.",
            "baseline": "Condition it is compared with.",
            "metric": "Metric.",
            "group": "Group of the metric (for example the message type); empty if none.",
            "pairs": "Pairs of runs compared.",
            "excluded_pairs": "Repetitions left out: a run failed or has no value.",
            "baseline_mean": "Mean of the baseline over the pairs.",
            "condition_mean": "Mean of the condition over the pairs.",
            "difference": "Mean of the differences (condition - baseline).",
            "difference_sd": "Standard deviation of the differences.",
            "ci_low": "Lower bound of the 95 % Student interval of the mean difference.",
            "ci_high": "Upper bound of the 95 % Student interval of the mean difference.",
            "positive_share": "Share of the pairs where the condition is above the baseline.",
            "logodds_pairs": "Pairs compared in log-odds (proportions only).",
            "logodds_excluded": "Pairs left out in log-odds: a value of 0 or 1.",
            "logodds_difference": "Mean of the differences of log-odds.",
            "logodds_ci_low": "Lower bound of the 95 % Student interval, in log-odds.",
            "logodds_ci_high": "Upper bound of the 95 % Student interval, in log-odds.",
            "warmup_hours": "Working hours excluded from the start of every run.",
            "warmup_excluded": "Whether this metric excludes the warm-up (metrics per window).",
            "as_declared": "Whether the settings of the analysis are those of the experiment file.",
        },
    ),
    "curves": (
        "Mean of every metric per time window, for every condition and cell, with the paired "
        "difference from the baseline in each window.",
        {
            "cell": "Cell of the grid, from 0.",
            "condition": "Condition.",
            "metric": "Metric.",
            "window": "Time window, from 0.",
            "start_hours": "Working hours from the start of the run to the start of the window.",
            "in_warmup": "Whether the window starts during the warm-up.",
            "runs": "Runs with a value in this window.",
            "mean": "Mean over the runs.",
            "ci_low": "Lower bound of the 95 % Student interval of the mean.",
            "ci_high": "Upper bound of the 95 % Student interval of the mean.",
            "pairs": "Pairs compared with the baseline in this window; empty for the baseline.",
            "difference": "Mean paired difference from the baseline; empty for the baseline.",
            "difference_ci_low": "Lower bound of the 95 % Student interval of the difference.",
            "difference_ci_high": "Upper bound of the 95 % Student interval of the difference.",
        },
    ),
    "run_values": (
        "Value of every metric in every completed run.",
        {
            "run_id": "Run.",
            "cell": "Cell of the grid, from 0.",
            "condition": "Condition.",
            "repetition": "Repetition, from 0.",
            "seed": "Seed of the run.",
            "metric": "Metric.",
            "group": "Group of the metric (for example the message type); empty if none.",
            "value": "Value; empty if it cannot be computed.",
        },
    ),
}


def parse_value(text: str) -> Value:
    """Read a cell written in the format of the run files.

    Empty cells give ``None``, ``true`` and ``false`` booleans, whole numbers ``int``,
    other numbers ``float``; anything else stays text.
    """
    if text == "":
        return None
    if text in ("true", "false"):
        return text == "true"
    if _INTEGER.fullmatch(text):
        return int(text)
    try:
        return float(text)
    except ValueError:
        return text


def read_table(path: Path) -> list[dict[str, Value]]:
    """Read a CSV table of the run files; every cell is read by :func:`parse_value`."""
    with path.open(encoding="utf-8", newline="") as stream:
        return [
            {name: parse_value(cell) for name, cell in row.items()}
            for row in csv.DictReader(stream)
        ]


def write_tables(result: AnalysisResult, directory: Path, *, as_declared: bool) -> dict[str, Path]:
    """Write the tables of an analysis in ``directory`` and return their paths, by name."""
    grid = result.design.grid
    cells = result.design.cells
    warmup_by_metric = {info.name: info.warmup_excluded for info in result.metrics}
    common = (result.warmup_hours,)
    paths: dict[str, Path] = {}

    def place(cell: int) -> list[object]:
        return [cell, *cells[cell]]

    means = [
        [
            *place(row.cell),
            row.condition,
            row.metric,
            row.group,
            row.values.count,
            row.missing,
            *_interval(row.values),
            *common,
            warmup_by_metric[row.metric],
            as_declared,
        ]
        for row in result.means
    ]
    paths["condition_means"] = _write(directory, "condition_means", grid, means)
    paired = []
    for row in result.paired:
        logodds = row.logodds
        paired.append(
            [
                *place(row.cell),
                row.condition,
                row.baseline,
                row.metric,
                row.group,
                row.difference.count,
                row.excluded,
                row.baseline_mean,
                row.condition_mean,
                row.difference.mean,
                row.difference.sd,
                row.difference.low,
                row.difference.high,
                row.difference.positive_share,
                None if logodds is None else logodds.count,
                None if logodds is None else row.logodds_excluded,
                None if logodds is None else logodds.mean,
                None if logodds is None else logodds.low,
                None if logodds is None else logodds.high,
                *common,
                warmup_by_metric[row.metric],
                as_declared,
            ]
        )
    paths["paired_differences"] = _write(directory, "paired_differences", grid, paired)
    curves = []
    for point in result.curves:
        difference = point.difference
        curves.append(
            [
                *place(point.cell),
                point.condition,
                point.metric,
                point.window,
                point.start_hours,
                point.in_warmup,
                point.values.count,
                point.values.mean,
                point.values.low,
                point.values.high,
                None if difference is None else difference.count,
                None if difference is None else difference.mean,
                None if difference is None else difference.low,
                None if difference is None else difference.high,
            ]
        )
    paths["curves"] = _write(directory, "curves", grid, curves)
    values = [
        [
            row.run.run_id,
            row.run.cell,
            row.run.condition,
            row.run.repetition,
            row.run.seed,
            row.metric,
            row.group,
            row.value,
        ]
        for row in result.run_values
    ]
    paths["run_values"] = _write(directory, "run_values", (), values)
    return paths


def _interval(summary: MeanSummary) -> tuple[float | None, ...]:
    return (summary.mean, summary.sd, summary.low, summary.high)


def header(name: str, grid: Sequence[str]) -> list[str]:
    """Return the columns of a table: those of :data:`TABLES`, the grid after ``cell``."""
    columns = list(TABLES[name][1])
    if columns[0] == "cell":
        return ["cell", *grid, *columns[1:]]
    return columns


def _write(
    directory: Path, name: str, grid: Sequence[str], rows: Iterable[Sequence[object]]
) -> Path:
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(header(name, grid))
    writer.writerows([format_value(value) for value in row] for row in rows)
    path = directory / f"{name}.csv"
    with path.open("x", encoding="utf-8", newline="") as file:
        file.write(stream.getvalue())
    return path


def column_descriptions(name: str, grid: Sequence[str]) -> Mapping[str, str]:
    """Return the description of every column of a table, grid columns included."""
    described = TABLES[name][1]
    return {
        column: described.get(column, f"Value of {column} in the cell (grid).")
        for column in header(name, grid)
    }
