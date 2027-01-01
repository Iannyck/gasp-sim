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
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path

from gasp_sim.analysis.core import AnalysisResult
from gasp_sim.analysis.metrics import SINGLE, Value
from gasp_sim.analysis.stats import MeanSummary
from gasp_sim.recording.tables import format_value

__all__ = ["TABLES", "parse_value", "read_rows", "write_csv", "write_tables"]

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
    "cells": (
        "Metrics compared across the cells of the grid, side by side: for every cell and every "
        "condition other than the baseline, the mean of the baseline, the mean of the "
        "condition and their paired difference (ADR-0025). Written only with a grid.",
        {
            "cell": "Cell of the grid, from 0.",
            "condition": "Condition compared with the baseline.",
            "baseline": "Condition it is compared with.",
            "{metric}_baseline": "Mean of {metric} in the baseline, over its completed runs.",
            "{metric}_baseline_ci_low": "Lower bound of the 95 % Student interval of that mean.",
            "{metric}_baseline_ci_high": "Upper bound of the 95 % Student interval of that mean.",
            "{metric}_condition": "Mean of {metric} in the condition, over its completed runs.",
            "{metric}_difference": "Mean paired difference of {metric} (condition - baseline).",
            "{metric}_ci_low": "Lower bound of the 95 % Student interval of the difference.",
            "{metric}_ci_high": "Upper bound of the 95 % Student interval of the difference.",
            "{metric}_pairs": "Pairs of runs compared for {metric}.",
            "warmup_hours": "Working hours excluded from the start of every run.",
            "as_declared": "Whether the settings of the analysis are those of the experiment file.",
        },
    ),
    "cell_differences": (
        "Every cell compared with the reference cell, repetition by repetition (the runs of "
        "a repetition share their seed in every cell), for the metrics compared across "
        "cells: the difference of level in every condition, and the difference of the gains "
        "of every condition over the baseline (an interaction) (ADR-0026). Written only with "
        "a reference cell.",
        {
            "cell": "Cell of the grid compared with the reference cell, from 0.",
            "reference_cell": "The reference cell, from 0.",
            "condition": "Condition.",
            "metric": "Metric compared across cells.",
            "comparison": (
                "level: the metric in the cell minus the metric in the reference cell, in "
                "this condition. gain: the gain of this condition over the baseline in the "
                "cell minus its gain in the reference cell (an interaction)."
            ),
            "baseline": "For gain, the condition the gains are measured from; empty for level.",
            "pairs": "Repetitions compared.",
            "excluded_pairs": "Repetitions left out: a run failed or has no value.",
            "reference_mean": (
                "Mean in the reference cell over the repetitions kept: of the metric (level) "
                "or of the gain (gain)."
            ),
            "cell_mean": (
                "Mean in the cell over the repetitions kept: of the metric (level) or of the "
                "gain (gain)."
            ),
            "difference": "Mean of the differences (cell - reference cell).",
            "difference_sd": "Standard deviation of the differences.",
            "ci_low": "Lower bound of the 95 % Student interval of the mean difference.",
            "ci_high": "Upper bound of the 95 % Student interval of the mean difference.",
            "positive_share": "Share of the repetitions where the cell is above the reference.",
            "warmup_hours": "Working hours excluded from the start of every run.",
            "decline_start_hours": (
                "Length of the start period of the decline after the warm-up, in working "
                "hours; empty: the first time window."
            ),
            "as_declared": "Whether the settings of the analysis are those of the experiment file.",
            "reason": (
                "Empty when repetitions were compared; otherwise why none could be: no value "
                "in a condition (such as the exposure to the proxy without proxy), no "
                "completed run of a condition, or no repetition with every value."
            ),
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


def read_rows(path: Path) -> Iterator[dict[str, Value]]:
    """Read a CSV table of the run files row by row, without keeping the rows read.

    Every cell is read by :func:`parse_value`.
    """
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            yield {name: parse_value(cell) for name, cell in row.items()}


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
    if grid and result.across_cells:
        paths["cells"] = _write(
            directory, "cells", grid, _cell_rows(result, as_declared), result.across_cells
        )
    if result.reference_cell is not None:
        differences = [
            [
                *place(row.cell),
                row.reference_cell,
                row.condition,
                row.metric,
                row.comparison,
                row.baseline,
                row.difference.count,
                row.excluded,
                row.reference_mean,
                row.cell_mean,
                row.difference.mean,
                row.difference.sd,
                row.difference.low,
                row.difference.high,
                row.difference.positive_share,
                result.warmup_hours,
                result.decline_start_hours,
                as_declared,
                row.reason,
            ]
            for row in result.cell_differences
        ]
        paths["cell_differences"] = _write(directory, "cell_differences", grid, differences)
    return paths


def _cell_rows(result: AnalysisResult, as_declared: bool) -> list[list[object]]:
    """Rows of the table ``cells``: one per cell and condition other than the baseline."""
    means = {
        (row.cell, row.condition, row.metric): row.values
        for row in result.means
        if row.group == SINGLE
    }
    paired = {
        (row.cell, row.condition, row.metric): row for row in result.paired if row.group == SINGLE
    }
    rows: list[list[object]] = []
    for cell, values in enumerate(result.design.cells):
        for condition in result.design.conditions:
            if condition == result.baseline:
                continue
            row: list[object] = [cell, *values, condition, result.baseline]
            for metric in result.across_cells:
                level = means.get((cell, result.baseline, metric))
                compared = means.get((cell, condition, metric))
                pair = paired.get((cell, condition, metric))
                row += [
                    None if level is None else level.mean,
                    None if level is None else level.low,
                    None if level is None else level.high,
                    None if compared is None else compared.mean,
                    None if pair is None else pair.difference.mean,
                    None if pair is None else pair.difference.low,
                    None if pair is None else pair.difference.high,
                    None if pair is None else pair.difference.count,
                ]
            rows.append([*row, result.warmup_hours, as_declared])
    return rows


def _interval(summary: MeanSummary) -> tuple[float | None, ...]:
    return (summary.mean, summary.sd, summary.low, summary.high)


def header(name: str, grid: Sequence[str], metrics: Sequence[str] = ()) -> list[str]:
    """Return the columns of a table: those of :data:`TABLES`, the grid after ``cell``.

    Columns written ``{metric}_...`` are repeated for every metric of ``metrics``.
    """
    columns = _columns(name, metrics)
    if columns[0] == "cell":
        return ["cell", *grid, *columns[1:]]
    return columns


def _columns(name: str, metrics: Sequence[str]) -> list[str]:
    columns: list[str] = []
    template = [column for column in TABLES[name][1] if column.startswith("{metric}")]
    for column in TABLES[name][1]:
        if column.startswith("{metric}"):
            if column == template[0]:
                columns += [item.format(metric=metric) for metric in metrics for item in template]
            continue
        columns.append(column)
    return columns


def _write(
    directory: Path,
    name: str,
    grid: Sequence[str],
    rows: Iterable[Sequence[object]],
    metrics: Sequence[str] = (),
) -> Path:
    return write_csv(directory, name, header(name, grid, metrics), rows)


def write_csv(
    directory: Path, name: str, columns: Sequence[str], rows: Iterable[Sequence[object]]
) -> Path:
    """Write ``directory/<name>.csv`` in the format of the run files; never overwrite."""
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows([format_value(value) for value in row] for row in rows)
    path = directory / f"{name}.csv"
    with path.open("x", encoding="utf-8", newline="") as file:
        file.write(stream.getvalue())
    return path


def column_descriptions(
    name: str, grid: Sequence[str], metrics: Sequence[str] = ()
) -> Mapping[str, str]:
    """Return the description of every column of a table, grid columns included."""
    described = dict(TABLES[name][1])
    for column, text in TABLES[name][1].items():
        if column.startswith("{metric}"):
            for metric in metrics:
                described[column.format(metric=metric)] = text.format(metric=metric)
    return {
        column: described.get(column, f"Value of {column} in the cell (grid).")
        for column in header(name, grid, metrics)
    }
