"""Paired comparison of the conditions of an experiment (ADR-0024).

The analysis works on the *summaries* of the runs (the ``summary`` recording level is
enough) and on the plan of the experiment: which run belongs to which cell of the grid,
condition and repetition. For every metric it computes:

- the value of every run (:attr:`AnalysisResult.run_values`);
- the mean of every condition, in every cell, with its Student interval
  (:attr:`AnalysisResult.means`);
- the **paired difference** between every condition and the baseline, repetition by
  repetition (the two runs share their seed), with its interval, on the scale of the
  metric and, for proportions, on the log-odds scale (:attr:`AnalysisResult.paired`);
- for metrics computed per time window, the **curve** of every condition and of its
  paired difference, window by window (:attr:`AnalysisResult.curves`).

A pair is left out when one of its runs failed or has no value for the metric; on the
log-odds scale, also when one of the values is 0 or 1. The numbers left out are given.
A warm-up, declared in working hours, is excluded from every run of every condition by the
metrics computed per time window; the others cover the whole run, and the outputs say so.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from gasp_sim.analysis.metrics import (
    CurveMetric,
    Metric,
    MetricError,
    PositionedMetric,
    RunTables,
    WarmupError,
)
from gasp_sim.analysis.stats import MeanSummary, logit, summarize

__all__ = [
    "AnalysisError",
    "AnalysisResult",
    "CurveRow",
    "Design",
    "MeanRow",
    "MetricInfo",
    "PairedRow",
    "RunInfo",
    "RunValueRow",
    "analyze",
]


class AnalysisError(ValueError):
    """An experiment cannot be analysed with the settings given."""


@dataclass(frozen=True, slots=True)
class RunInfo:
    """One run of the plan of an experiment.

    Attributes
    ----------
    run_id : str
        Identifier of the run.
    cell, repetition : int
        Its cell of the grid and its repetition, from 0.
    condition : str
        Its condition.
    seed : int
        Its seed, shared by the runs of the same repetition.
    completed : bool
        Whether it completed; failed runs have no summaries.
    tick_minutes : int or None
        Length of a tick of the run, in minutes; ``None`` if it did not complete.
    """

    run_id: str
    cell: int
    condition: str
    repetition: int
    seed: int
    completed: bool
    tick_minutes: int | None


@dataclass(frozen=True, slots=True)
class Design:
    """The plan of an experiment, as the analysis needs it.

    Attributes
    ----------
    conditions : tuple of str
        Conditions, in the order of the experiment file.
    grid : tuple of str
        Dotted paths of the grid (none without grid).
    cells : tuple of tuple of str
        For every cell, the values of the grid as written in ``runs.csv``.
    runs : tuple of RunInfo
        Every run, in the order of the plan.
    """

    conditions: tuple[str, ...]
    grid: tuple[str, ...]
    cells: tuple[tuple[str, ...], ...]
    runs: tuple[RunInfo, ...]


@dataclass(frozen=True, slots=True)
class MetricInfo:
    """What the outputs say about a metric.

    ``group`` and ``position`` name the columns giving the groups of a grouped metric and
    their position on an axis (``None`` if the metric has none).
    """

    name: str
    description: str
    proportion: bool
    warmup_excluded: bool
    group: str | None = None
    position: str | None = None


@dataclass(frozen=True, slots=True)
class RunValueRow:
    """Value of a metric (for one group) in one completed run."""

    run: RunInfo
    metric: str
    group: str
    value: float | None


@dataclass(frozen=True, slots=True)
class MeanRow:
    """Mean of a metric over the completed runs of a condition, in one cell."""

    cell: int
    condition: str
    metric: str
    group: str
    values: MeanSummary
    missing: int


@dataclass(frozen=True, slots=True)
class PairedRow:
    """Paired difference between a condition and the baseline, in one cell.

    Attributes
    ----------
    excluded : int
        Repetitions left out: a run failed or has no value.
    baseline_mean, condition_mean : float or None
        Means of the two conditions over the pairs kept.
    difference : MeanSummary
        Differences ``condition - baseline``, pair by pair.
    logodds : MeanSummary or None
        Differences of log-odds, for proportions; ``None`` otherwise.
    logodds_excluded : int
        Pairs kept on the scale of the metric but left out in log-odds (a value of 0 or 1).
    """

    cell: int
    condition: str
    baseline: str
    metric: str
    group: str
    excluded: int
    baseline_mean: float | None
    condition_mean: float | None
    difference: MeanSummary
    logodds: MeanSummary | None
    logodds_excluded: int


@dataclass(frozen=True, slots=True)
class CurveRow:
    """One time window of the curve of a condition, in one cell.

    ``difference`` is the paired difference with the baseline in that window (``None`` for
    the baseline itself).
    """

    cell: int
    condition: str
    metric: str
    window: int
    start_hours: float
    in_warmup: bool
    values: MeanSummary
    difference: MeanSummary | None


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    """Everything computed by :func:`analyze`."""

    design: Design
    metrics: tuple[MetricInfo, ...]
    baseline: str
    warmup_hours: float
    run_values: tuple[RunValueRow, ...]
    means: tuple[MeanRow, ...]
    paired: tuple[PairedRow, ...]
    curves: tuple[CurveRow, ...]
    positions: Mapping[str, Mapping[str, float]]
    across_cells: tuple[str, ...] = ()


type _Values = dict[str, dict[str, dict[str, float | None]]]


def analyze(
    design: Design,
    tables: Mapping[str, RunTables],
    metrics: Sequence[Metric],
    *,
    baseline: str | None = None,
    warmup_hours: float = 0.0,
    across_cells: Sequence[str] = (),
) -> AnalysisResult:
    """Compare the conditions of an experiment.

    Parameters
    ----------
    design : Design
        The plan of the experiment.
    tables : mapping
        Summaries of every completed run, by run identifier.
    metrics : sequence of Metric
        The metrics to compute.
    baseline : str, optional
        Condition the others are compared with; by default the first one.
    warmup_hours : float
        Working hours excluded from the start of every run by metrics per window.
    across_cells : sequence of str
        Metrics compared across the cells of the grid (ADR-0025), each with one value per
        run; kept in the result for the table ``cells`` and its figures.

    Raises
    ------
    AnalysisError
        If the baseline is not a condition, the warm-up is not a whole number of ticks or
        does not end where a time window starts, or the summaries lack what a metric
        needs.
    """
    if not design.conditions:
        raise AnalysisError("the experiment has no condition")
    chosen = design.conditions[0] if baseline is None else baseline
    if chosen not in design.conditions:
        raise AnalysisError(
            f"the baseline {chosen!r} is not a condition of the experiment "
            f"({', '.join(design.conditions)})"
        )
    if warmup_hours < 0:
        raise AnalysisError(f"the warm-up must be at least 0 hours, got {warmup_hours:g}")
    unknown = [name for name in across_cells if name not in {metric.name for metric in metrics}]
    if unknown:
        raise AnalysisError(f"metrics across cells are not metrics: {', '.join(unknown)}")
    completed = [run for run in design.runs if run.completed]
    values = _values(completed, tables, metrics, warmup_hours)
    positions = _positions(completed, tables, metrics)
    groups = _groups(completed, metrics, values)
    infos = tuple(
        MetricInfo(
            metric.name,
            metric.description,
            metric.proportion,
            metric.per_window and warmup_hours > 0,
            getattr(metric, "group", None),
            getattr(metric, "position", None),
        )
        for metric in metrics
    )
    return AnalysisResult(
        design=design,
        metrics=infos,
        baseline=chosen,
        warmup_hours=warmup_hours,
        run_values=tuple(
            RunValueRow(run, metric.name, group, values[run.run_id][metric.name].get(group))
            for run in completed
            for metric in metrics
            for group in groups.get((metric.name, None), ())
            if group in values[run.run_id][metric.name]
        ),
        means=_means(design, metrics, groups, values),
        paired=_paired(design, chosen, metrics, groups, values),
        curves=_curves(design, chosen, completed, tables, metrics, warmup_hours),
        positions=positions,
        across_cells=tuple(across_cells),
    )


def _warmup_ticks(run: RunInfo, warmup_hours: float) -> int:
    if warmup_hours == 0 or run.tick_minutes is None:
        return 0
    ticks = warmup_hours * 60 / run.tick_minutes
    if abs(ticks - round(ticks)) > 1e-9:
        raise AnalysisError(
            f"the warm-up ({warmup_hours:g} h) is not a whole number of ticks of "
            f"{run.tick_minutes} minutes (run {run.run_id})"
        )
    return round(ticks)


def _values(
    runs: Sequence[RunInfo],
    tables: Mapping[str, RunTables],
    metrics: Sequence[Metric],
    warmup_hours: float,
) -> _Values:
    values: _Values = {}
    for run in runs:
        if run.run_id not in tables:
            raise AnalysisError(f"the summaries of run {run.run_id} are missing")
        ticks = _warmup_ticks(run, warmup_hours)
        values[run.run_id] = {}
        for metric in metrics:
            try:
                found = metric.values(tables[run.run_id], ticks if metric.per_window else 0)
            except WarmupError as error:
                raise AnalysisError(_misaligned(run, warmup_hours, error.starts)) from None
            except MetricError as error:
                raise AnalysisError(f"metric {metric.name!r}, run {run.run_id}: {error}") from None
            values[run.run_id][metric.name] = found
    return values


def _misaligned(run: RunInfo, warmup_hours: float, starts: Sequence[int]) -> str:
    """Explain, in hours, where the time windows of a run start."""
    if not starts:
        return f"the warm-up cannot be excluded: run {run.run_id} has no time window"
    minutes = run.tick_minutes or 0
    hours = ", ".join(f"{start * minutes / 60:g}" for start in starts[:5])
    more = ", ..." if len(starts) > 5 else ""
    return (
        f"the warm-up ({warmup_hours:g} h) does not end where a time window starts: the "
        f"time windows of run {run.run_id} start at {hours}{more} h "
        "(recording.window_hours of the experiment); choose one of these times, shorter "
        "than the runs"
    )


def _positions(
    runs: Sequence[RunInfo], tables: Mapping[str, RunTables], metrics: Sequence[Metric]
) -> dict[str, dict[str, float]]:
    positions: dict[str, dict[str, float]] = {}
    for metric in metrics:
        if not isinstance(metric, PositionedMetric) or metric.position is None:
            continue
        found: dict[str, float] = {}
        for run in runs:
            for group, position in metric.positions(tables[run.run_id]).items():
                found.setdefault(group, position)
        positions[metric.name] = found
    return positions


def _groups(
    runs: Sequence[RunInfo], metrics: Sequence[Metric], values: _Values
) -> dict[tuple[str, int | None], tuple[str, ...]]:
    """Return the groups of every metric, overall and per cell, in order of appearance.

    Keys are ``(metric, None)`` for every run and ``(metric, cell)`` for the runs of a
    cell: a group that never appears in a cell (a message type of another speech model)
    gives no row there.
    """
    groups: dict[tuple[str, int | None], dict[str, None]] = {}
    for metric in metrics:
        for run in runs:
            found = dict.fromkeys(values[run.run_id][metric.name])
            groups.setdefault((metric.name, None), {}).update(found)
            groups.setdefault((metric.name, run.cell), {}).update(found)
    return {key: tuple(seen) for key, seen in groups.items()}


def _by_case(design: Design) -> dict[tuple[int, str], dict[int, RunInfo]]:
    """Return the runs by (cell, condition), then by repetition."""
    cases: dict[tuple[int, str], dict[int, RunInfo]] = {}
    for run in design.runs:
        cases.setdefault((run.cell, run.condition), {})[run.repetition] = run
    return cases


def _value(values: _Values, run: RunInfo | None, metric: str, group: str) -> float | None:
    if run is None or not run.completed:
        return None
    return values[run.run_id][metric].get(group)


def _means(
    design: Design,
    metrics: Sequence[Metric],
    groups: Mapping[tuple[str, int | None], tuple[str, ...]],
    values: _Values,
) -> tuple[MeanRow, ...]:
    cases = _by_case(design)
    rows = []
    for cell in range(len(design.cells)):
        for condition in design.conditions:
            runs = cases.get((cell, condition), {})
            for metric in metrics:
                for group in groups.get((metric.name, cell), ()):
                    found = [_value(values, run, metric.name, group) for run in runs.values()]
                    kept = [value for value in found if value is not None]
                    rows.append(
                        MeanRow(
                            cell,
                            condition,
                            metric.name,
                            group,
                            summarize(kept),
                            len(found) - len(kept),
                        )
                    )
    return tuple(rows)


def _paired(
    design: Design,
    baseline: str,
    metrics: Sequence[Metric],
    groups: Mapping[tuple[str, int | None], tuple[str, ...]],
    values: _Values,
) -> tuple[PairedRow, ...]:
    cases = _by_case(design)
    rows = []
    for cell in range(len(design.cells)):
        reference = cases.get((cell, baseline), {})
        for condition in design.conditions:
            if condition == baseline:
                continue
            compared = cases.get((cell, condition), {})
            repetitions = sorted(set(reference) | set(compared))
            for metric in metrics:
                for group in groups.get((metric.name, cell), ()):
                    pairs = []
                    for repetition in repetitions:
                        first = _value(values, reference.get(repetition), metric.name, group)
                        second = _value(values, compared.get(repetition), metric.name, group)
                        if first is not None and second is not None:
                            pairs.append((first, second))
                    excluded = len(repetitions) - len(pairs)
                    rows.append(
                        _paired_row(cell, condition, baseline, metric, group, pairs, excluded)
                    )
    return tuple(rows)


def _paired_row(
    cell: int,
    condition: str,
    baseline: str,
    metric: Metric,
    group: str,
    pairs: Sequence[tuple[float, float]],
    excluded: int,
) -> PairedRow:
    logodds: MeanSummary | None = None
    logodds_excluded = 0
    if metric.proportion:
        differences = []
        for first, second in pairs:
            low, high = logit(first), logit(second)
            if low is None or high is None:
                logodds_excluded += 1
            else:
                differences.append(high - low)
        logodds = summarize(differences)
    return PairedRow(
        cell=cell,
        condition=condition,
        baseline=baseline,
        metric=metric.name,
        group=group,
        excluded=excluded,
        baseline_mean=summarize([first for first, _ in pairs]).mean,
        condition_mean=summarize([second for _, second in pairs]).mean,
        difference=summarize([second - first for first, second in pairs]),
        logodds=logodds,
        logodds_excluded=logodds_excluded,
    )


def _curves(
    design: Design,
    baseline: str,
    runs: Sequence[RunInfo],
    tables: Mapping[str, RunTables],
    metrics: Sequence[Metric],
    warmup_hours: float,
) -> tuple[CurveRow, ...]:
    cases = _by_case(design)
    rows = []
    for metric in metrics:
        name = metric.name
        if not isinstance(metric, CurveMetric):
            continue
        # curve[run_id][window] = (start_tick, value)
        curve: dict[str, dict[int, tuple[int, float | None]]] = {}
        for run in runs:
            try:
                points = metric.curve(tables[run.run_id])
            except MetricError as error:
                raise AnalysisError(f"metric {name!r}, run {run.run_id}: {error}") from None
            curve[run.run_id] = {window: (start, value) for window, start, value in points}
        for cell in range(len(design.cells)):
            reference = cases.get((cell, baseline), {})
            for condition in design.conditions:
                compared = cases.get((cell, condition), {})
                rows += _curve_rows(
                    cell,
                    condition,
                    name,
                    compared,
                    None if condition == baseline else reference,
                    curve,
                    warmup_hours,
                )
    return tuple(rows)


def _curve_rows(
    cell: int,
    condition: str,
    metric: str,
    compared: Mapping[int, RunInfo],
    reference: Mapping[int, RunInfo] | None,
    curve: Mapping[str, Mapping[int, tuple[int, float | None]]],
    warmup_hours: float,
) -> list[CurveRow]:
    """Rows of the curve of one condition; ``reference`` is ``None`` for the baseline."""

    def value(run: RunInfo | None, window: int) -> float | None:
        if run is None or run.run_id not in curve or window not in curve[run.run_id]:
            return None
        return curve[run.run_id][window][1]

    windows: dict[int, tuple[int, int]] = {}  # window -> (start tick, tick length)
    for run in compared.values():
        if run.run_id in curve and run.tick_minutes is not None:
            for window, (start, _) in curve[run.run_id].items():
                windows.setdefault(window, (start, run.tick_minutes))
    rows = []
    for window in sorted(windows):
        start, minutes = windows[window]
        found = [value(run, window) for run in compared.values()]
        difference: MeanSummary | None = None
        if reference is not None:
            differences = []
            for repetition, run in compared.items():
                before, after = value(reference.get(repetition), window), value(run, window)
                if before is not None and after is not None:
                    differences.append(after - before)
            difference = summarize(differences)
        start_hours = start * minutes / 60
        rows.append(
            CurveRow(
                cell=cell,
                condition=condition,
                metric=metric,
                window=window,
                start_hours=start_hours,
                in_warmup=start_hours < warmup_hours,
                values=summarize([item for item in found if item is not None]),
                difference=difference,
            )
        )
    return rows
