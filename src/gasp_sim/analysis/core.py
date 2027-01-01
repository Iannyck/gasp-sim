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
  paired difference, window by window (:attr:`AnalysisResult.curves`);
- with a grid and a reference cell, the **differences between every cell and the
  reference cell**, repetition by repetition (the runs of a repetition share their seed in
  every cell), for the metrics compared across cells: the difference of level in every
  condition, and the difference of the gains of every condition over the baseline, which
  measures an interaction (:attr:`AnalysisResult.cell_differences`, ADR-0026).

A pair is left out when one of its runs failed or has no value for the metric; on the
log-odds scale, also when one of the values is 0 or 1. The numbers left out are given.
A warm-up, declared in working hours, is excluded from every run of every condition by the
metrics computed per time window; the others cover the whole run, and the outputs say so.

The summaries are read one run at a time: what the analysis needs from a run (the values of
the metrics, the points of the curves) is computed from its rows, which are then forgotten
(ADR-0029).
"""

from __future__ import annotations

import dataclasses
from array import array
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from gasp_sim.analysis.metrics import (
    SINGLE,
    CurveMetric,
    Metric,
    MetricError,
    PeriodBoundaryError,
    PeriodChange,
    PositionedMetric,
    RunTables,
    WarmupError,
)
from gasp_sim.analysis.stats import MeanSummary, logit, summarize

__all__ = [
    "AnalysisError",
    "AnalysisResult",
    "CellDifferenceRow",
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
class CellDifferenceRow:
    """Difference between a cell and the reference cell, for one condition (ADR-0026).

    Attributes
    ----------
    cell, reference_cell : int
        The cell compared and the reference cell.
    condition : str
        The condition.
    metric : str
        A metric compared across cells.
    comparison : {"level", "gain"}
        ``level``: the value of the metric in the cell minus its value in the reference
        cell, in the same condition. ``gain``: the gain of the condition over the baseline
        in the cell minus its gain in the reference cell (an interaction).
    baseline : str or None
        For ``gain``, the condition the gains are measured from; ``None`` for ``level``.
    excluded : int
        Repetitions left out: a run failed or has no value.
    reference_mean, cell_mean : float or None
        Means over the repetitions kept: of the value (``level``) or of the gain (``gain``),
        in the reference cell and in the cell.
    difference : MeanSummary
        Differences ``cell - reference cell``, repetition by repetition.
    reason : str
        Empty when repetitions were compared; otherwise why none could be (ADR-0028):
        ``no value in <condition>`` (the metric has no value in any run of a condition,
        such as the exposure to the proxy without proxy), ``no completed run of
        <condition>``, or ``no repetition with every value``.
    """

    cell: int
    reference_cell: int
    condition: str
    metric: str
    comparison: Literal["level", "gain"]
    baseline: str | None
    excluded: int
    reference_mean: float | None
    cell_mean: float | None
    difference: MeanSummary
    reason: str = ""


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
    decline_start_hours: float | None = None
    reference_cell: int | None = None
    cell_differences: tuple[CellDifferenceRow, ...] = ()


type _Values = dict[str, dict[str, dict[str, float | None]]]

#: Windows of a curve: number and first tick of each.
type _Windows = tuple[tuple[int, int], ...]


@dataclass(frozen=True, slots=True)
class _Curve:
    """The curve of one run, in a compact form: an experiment can have millions of points.

    ``windows`` is shared by the runs that have the same time windows; ``numbers`` holds the
    value of each, and ``missing`` the positions of those without a value.
    """

    windows: _Windows
    numbers: array[float]
    missing: frozenset[int]

    def points(self) -> dict[int, tuple[int, float | None]]:
        """Return the first tick and the value of every window, by window."""
        return {
            window: (start, None if index in self.missing else self.numbers[index])
            for index, (window, start) in enumerate(self.windows)
        }


@dataclass(frozen=True, slots=True)
class _Extract:
    """What the analysis keeps of the runs once their rows are forgotten (ADR-0029)."""

    values: _Values
    positions: dict[str, dict[str, float]]
    curves: dict[str, dict[str, _Curve]]  # by metric, then by run


def analyze(
    design: Design,
    tables: Mapping[str, RunTables] | Iterable[tuple[str, RunTables]],
    metrics: Sequence[Metric],
    *,
    baseline: str | None = None,
    warmup_hours: float = 0.0,
    across_cells: Sequence[str] = (),
    decline_start_hours: float | None = None,
    reference_cell: int | None = None,
) -> AnalysisResult:
    """Compare the conditions of an experiment.

    Parameters
    ----------
    design : Design
        The plan of the experiment.
    tables : mapping or iterable
        Summaries of every completed run, by run identifier; or pairs of a run identifier
        and its summaries, in any order, read once and not kept (ADR-0029): with an
        iterator that reads the runs one at a time, their rows are never in memory
        together.
    metrics : sequence of Metric
        The metrics to compute.
    baseline : str, optional
        Condition the others are compared with; by default the first one.
    warmup_hours : float
        Working hours excluded from the start of every run by metrics per window.
    across_cells : sequence of str
        Metrics compared across the cells of the grid (ADR-0025), each with one value per
        run; kept in the result for the table ``cells`` and its figures.
    decline_start_hours : float, optional
        Length of the start period of the metrics of kind
        :class:`~gasp_sim.analysis.metrics.PeriodChange`, in working hours after the
        warm-up (ADR-0026); by default, their own start period.
    reference_cell : int, optional
        Cell of the grid the other cells are compared with, for the metrics across cells
        (ADR-0026); by default, no comparison.

    Raises
    ------
    AnalysisError
        If the baseline is not a condition, the warm-up or the start period of the decline
        is not a whole number of ticks or does not end where a time window starts, the
        reference cell is not a cell, or the summaries lack what a metric needs.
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
    if decline_start_hours is not None and decline_start_hours <= 0:
        raise AnalysisError(
            f"the start period of the decline must be longer than 0 hours, got "
            f"{decline_start_hours:g}"
        )
    unknown = [name for name in across_cells if name not in {metric.name for metric in metrics}]
    if unknown:
        raise AnalysisError(f"metrics across cells are not metrics: {', '.join(unknown)}")
    if reference_cell is not None and not 0 <= reference_cell < len(design.cells):
        raise AnalysisError(f"the reference cell {reference_cell} is not a cell of the grid")
    completed = [run for run in design.runs if run.completed]
    extract = _extract(
        completed, _pairs(completed, tables), metrics, warmup_hours, decline_start_hours
    )
    values = extract.values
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
        curves=_curves(design, chosen, extract.curves, warmup_hours),
        positions=extract.positions,
        across_cells=tuple(across_cells),
        decline_start_hours=decline_start_hours,
        reference_cell=reference_cell,
        cell_differences=(
            ()
            if reference_cell is None
            else _cell_differences(design, chosen, reference_cell, across_cells, values)
        ),
    )


def _ticks(run: RunInfo, hours: float, what: str) -> int:
    if hours == 0 or run.tick_minutes is None:
        return 0
    ticks = hours * 60 / run.tick_minutes
    if abs(ticks - round(ticks)) > 1e-9:
        raise AnalysisError(
            f"{what} ({hours:g} h) is not a whole number of ticks of "
            f"{run.tick_minutes} minutes (run {run.run_id})"
        )
    return round(ticks)


def _pairs(
    runs: Sequence[RunInfo], tables: Mapping[str, RunTables] | Iterable[tuple[str, RunTables]]
) -> Iterator[tuple[str, RunTables]]:
    """Return the runs and their summaries one by one, in the order of the plan for a mapping."""
    if not isinstance(tables, Mapping):
        yield from tables
        return
    for run in runs:
        if run.run_id in tables:
            yield run.run_id, tables[run.run_id]


def _extract(
    runs: Sequence[RunInfo],
    tables: Iterable[tuple[str, RunTables]],
    metrics: Sequence[Metric],
    warmup_hours: float,
    decline_start_hours: float | None,
) -> _Extract:
    """Compute what the analysis needs from every run, without keeping its rows."""
    completed = {run.run_id: run for run in runs}
    values: _Values = {}
    positions: dict[str, dict[str, float]] = {
        metric.name: {}
        for metric in metrics
        if isinstance(metric, PositionedMetric) and metric.position is not None
    }
    curves: dict[str, dict[str, _Curve]] = {
        metric.name: {} for metric in metrics if isinstance(metric, CurveMetric)
    }
    windows: dict[_Windows, _Windows] = {}
    for run_id, found in tables:
        run = completed.get(run_id)
        if run is None:
            continue
        values[run_id] = _run_values(run, found, metrics, warmup_hours, decline_start_hours)
        for metric in metrics:
            if isinstance(metric, PositionedMetric) and metric.position is not None:
                for group, position in metric.positions(found).items():
                    positions[metric.name].setdefault(group, position)
            if isinstance(metric, CurveMetric):
                try:
                    points = metric.curve(found)
                except MetricError as error:
                    raise AnalysisError(f"metric {metric.name!r}, run {run_id}: {error}") from None
                curves[metric.name][run_id] = _compact(points, windows)
    for run in runs:
        if run.run_id not in values:
            raise AnalysisError(f"the summaries of run {run.run_id} are missing")
    return _Extract(values, positions, curves)


def _compact(
    points: Sequence[tuple[int, int, float | None]], windows: dict[_Windows, _Windows]
) -> _Curve:
    """Store a curve; ``windows`` holds the time windows already seen, to share them."""
    found = tuple((window, start) for window, start, _ in points)
    return _Curve(
        windows.setdefault(found, found),
        array("d", [0.0 if value is None else value for _, _, value in points]),
        frozenset(index for index, (_, _, value) in enumerate(points) if value is None),
    )


def _run_values(
    run: RunInfo,
    tables: RunTables,
    metrics: Sequence[Metric],
    warmup_hours: float,
    decline_start_hours: float | None,
) -> dict[str, dict[str, float | None]]:
    """Compute every metric of one run, by group."""
    ticks = _ticks(run, warmup_hours, "the warm-up")
    start = (
        None
        if decline_start_hours is None
        else _ticks(run, decline_start_hours, "the start period of the decline")
    )
    values: dict[str, dict[str, float | None]] = {}
    for metric in metrics:
        used = metric
        if start is not None and isinstance(metric, PeriodChange):
            used = dataclasses.replace(metric, start_ticks=start)
        try:
            found = used.values(tables, ticks if metric.per_window else 0)
        except WarmupError as error:
            raise AnalysisError(_misaligned(run, warmup_hours, error.starts)) from None
        except PeriodBoundaryError as error:
            raise AnalysisError(
                _start_misaligned(run, warmup_hours, decline_start_hours, error.starts)
            ) from None
        except MetricError as error:
            raise AnalysisError(f"metric {metric.name!r}, run {run.run_id}: {error}") from None
        values[metric.name] = found
    return values


def _start_misaligned(
    run: RunInfo, warmup_hours: float, start_hours: float | None, starts: Sequence[int]
) -> str:
    """Explain, in hours after the warm-up, where the start period of the decline may end."""
    minutes = run.tick_minutes or 0
    after = [start * minutes / 60 - warmup_hours for start in starts]
    hours = ", ".join(f"{value:g}" for value in after[1:6])
    more = ", ..." if len(after) > 6 else ""
    return (
        f"the start period of the decline ({start_hours:g} h after the warm-up) does not end "
        f"where a time window starts: after the warm-up, the time windows of run "
        f"{run.run_id} start at {hours}{more} h (recording.window_hours of the experiment); "
        "choose one of these times, shorter than the runs"
    )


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


def _cell_differences(
    design: Design,
    baseline: str,
    reference: int,
    metrics: Sequence[str],
    values: _Values,
) -> tuple[CellDifferenceRow, ...]:
    """Compare every cell with the reference cell, repetition by repetition (ADR-0026)."""
    cases = _by_case(design)
    rows = []
    for cell in range(len(design.cells)):
        if cell == reference:
            continue
        for metric in metrics:
            for condition in design.conditions:
                before = cases.get((reference, condition), {})
                after = cases.get((cell, condition), {})
                repetitions = sorted(set(before) | set(after))
                pairs = []
                for repetition in repetitions:
                    first = _value(values, before.get(repetition), metric, SINGLE)
                    second = _value(values, after.get(repetition), metric, SINGLE)
                    if first is not None and second is not None:
                        pairs.append((first, second))
                reason = _reason(values, ((before, condition), (after, condition)), metric, pairs)
                rows.append(
                    _cell_row(
                        cell, reference, condition, metric, "level", None, pairs, repetitions,
                        reason,
                    )
                )  # fmt: skip
            for condition in design.conditions:
                if condition == baseline:
                    continue
                runs = [
                    cases.get((reference, baseline), {}),
                    cases.get((reference, condition), {}),
                    cases.get((cell, baseline), {}),
                    cases.get((cell, condition), {}),
                ]
                repetitions = sorted(set().union(*runs))
                pairs = []
                for repetition in repetitions:
                    found = [_value(values, run.get(repetition), metric, SINGLE) for run in runs]
                    if all(value is not None for value in found):
                        a, b, c, d = (value or 0.0 for value in found)
                        pairs.append((b - a, d - c))
                involved = zip(runs, (baseline, condition, baseline, condition), strict=True)
                reason = _reason(values, tuple(involved), metric, pairs)
                rows.append(
                    _cell_row(
                        cell, reference, condition, metric, "gain", baseline, pairs, repetitions,
                        reason,
                    )
                )  # fmt: skip
    return tuple(rows)


def _reason(
    values: _Values,
    involved: Sequence[tuple[Mapping[int, RunInfo], str]],
    metric: str,
    pairs: Sequence[tuple[float, float]],
) -> str:
    """Why no repetition could be compared; empty if some were (ADR-0028)."""
    if pairs:
        return ""
    for case, condition in involved:
        completed = [run for run in case.values() if run.completed]
        if not completed:
            return f"no completed run of {condition}"
        if all(_value(values, run, metric, SINGLE) is None for run in completed):
            return f"no value in {condition}"
    return "no repetition with every value"


def _cell_row(
    cell: int,
    reference: int,
    condition: str,
    metric: str,
    comparison: Literal["level", "gain"],
    baseline: str | None,
    pairs: Sequence[tuple[float, float]],
    repetitions: Sequence[int],
    reason: str,
) -> CellDifferenceRow:
    return CellDifferenceRow(
        cell=cell,
        reference_cell=reference,
        condition=condition,
        metric=metric,
        comparison=comparison,
        baseline=baseline,
        excluded=len(repetitions) - len(pairs),
        reference_mean=summarize([first for first, _ in pairs]).mean,
        cell_mean=summarize([second for _, second in pairs]).mean,
        difference=summarize([second - first for first, second in pairs]),
        reason=reason,
    )


def _curves(
    design: Design,
    baseline: str,
    curves: Mapping[str, Mapping[str, _Curve]],
    warmup_hours: float,
) -> tuple[CurveRow, ...]:
    cases = _by_case(design)
    rows = []
    for name, found in curves.items():
        for cell in range(len(design.cells)):
            reference = cases.get((cell, baseline), {})
            for condition in design.conditions:
                compared = cases.get((cell, condition), {})
                # Only the runs compared are put back in full: curve[run_id][window] is
                # (start_tick, value).
                curve = {
                    run.run_id: found[run.run_id].points()
                    for run in (*reference.values(), *compared.values())
                    if run.run_id in found
                }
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
