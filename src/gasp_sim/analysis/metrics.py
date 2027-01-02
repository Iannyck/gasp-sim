"""Measures of the analysis, declared by each model (ADR-0024).

A *metric* turns the summaries of one run into one value, or into one value per group
(for example per message type). The analysis compares these values between conditions,
run by run with the same seed. A model declares its metrics with its definition
(:class:`~gasp_sim.experiment.definition.ModelDefinition`), so that the analysis knows
nothing of any particular model; an extension developer declares the metrics of their
model with the kinds below, or writes their own (see :class:`Metric`).

Kinds of metrics:

- :class:`PeriodMean`: a column of the summaries per time window and of the whole run.
  It can exclude a warm-up, and it gives curves (one value per window).
- :class:`PeriodChange`: how much a column per time window changes between the start and
  the end of a run (the decline of participation, ADR-0025). It can exclude a warm-up, and
  the analysis can set the length of its start period (ADR-0026).
- :class:`RunValue`: a column of a summary of the whole run, with one row per run.
- :class:`Ratio`: sums of columns divided by sums of columns, over the rows of a summary
  of the whole run, possibly per group (``expressed / decisions`` per message type).
- :class:`RowMean`: plain mean of a column over the rows of a summary (tasks completed per
  member).
- :class:`WeightedMean`: mean of a column weighted by another, over the rows of a summary
  (mean social risk of the messages expressed).
- :class:`Gini`: Gini coefficient of a column over the rows of a summary (speech of the
  members).

A metric marked as a *proportion* (a value between 0 and 1 that is a share of events) is
also compared on the log-odds scale.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol, runtime_checkable

from gasp_sim.analysis.stats import gini

__all__ = [
    "SINGLE",
    "Gini",
    "Metric",
    "MetricError",
    "PeriodBoundaryError",
    "PeriodChange",
    "PeriodMean",
    "Ratio",
    "RowMean",
    "RunTables",
    "RunValue",
    "Value",
    "WarmupError",
    "WeightedMean",
]

#: A value read from a summary file.
type Value = int | float | bool | str | None

#: Group of a metric that gives one value per run.
SINGLE = ""


class MetricError(ValueError):
    """The summaries of a run do not hold what a metric needs."""


class WarmupError(MetricError):
    """A warm-up does not end where a time window starts.

    Attributes
    ----------
    starts : tuple of int
        Ticks at which the time windows of the run start.
    """

    def __init__(self, message: str, starts: tuple[int, ...]) -> None:
        super().__init__(message)
        self.starts = starts


class PeriodBoundaryError(MetricError):
    """The start period of a :class:`PeriodChange` does not end where a time window starts.

    Attributes
    ----------
    starts : tuple of int
        Ticks at which the time windows of the run start, after the warm-up.
    """

    def __init__(self, message: str, starts: tuple[int, ...]) -> None:
        super().__init__(message)
        self.starts = starts


@dataclass(frozen=True, slots=True)
class RunTables:
    """Rows of the summaries of one run, by summary name."""

    rows: Mapping[str, Sequence[Mapping[str, Value]]]

    def table(self, name: str) -> Sequence[Mapping[str, Value]]:
        """Return the rows of a summary; none if the run has no such summary."""
        return self.rows.get(name, ())


class Metric(Protocol):
    """What the analysis needs from a metric.

    Attributes
    ----------
    name : str
        Name of the metric in the outputs (lowercase letters, digits and ``_``).
    description : str
        What it measures, written in the manifest of the analysis.
    proportion : bool
        Whether it is a share of events between 0 and 1, compared also in log-odds.
    per_window : bool
        Whether it is computed from time windows, and can therefore exclude a warm-up.
    summaries : tuple of str
        The summaries it reads.
    """

    @property
    def name(self) -> str:
        """Name of the metric."""

    @property
    def description(self) -> str:
        """What the metric measures."""

    @property
    def proportion(self) -> bool:
        """Whether the metric is a share of events between 0 and 1."""

    @property
    def per_window(self) -> bool:
        """Whether the metric can exclude a warm-up."""

    @property
    def summaries(self) -> tuple[str, ...]:
        """Summaries read by the metric."""

    def values(self, run: RunTables, warmup_ticks: int) -> dict[str, float | None]:
        """Return the values of one run, by group (:data:`SINGLE` for a single value).

        ``warmup_ticks`` is the number of ticks to exclude from the start of the run; a
        metric that is not :attr:`per_window` ignores it. A value is ``None`` when it
        cannot be computed (no event, no member who spoke...).
        """


@runtime_checkable
class CurveMetric(Protocol):
    """A metric that also gives one value per time window (for curves)."""

    def curve(self, run: RunTables) -> list[tuple[int, int, float | None]]:
        """Return ``(window, start_tick, value)`` for every window of the run."""


@runtime_checkable
class PositionedMetric(Protocol):
    """A grouped metric whose groups have a position on an axis (for figures)."""

    @property
    def position(self) -> str | None:
        """Column giving the position of each group, or ``None``."""

    def positions(self, run: RunTables) -> dict[str, float]:
        """Return the position of each group seen in the run."""


def _number(row: Mapping[str, Value], column: str, where: str) -> float | None:
    """Read a number from a row; ``None`` if the cell is empty."""
    if column not in row:
        raise MetricError(f"{where}: no column {column!r}")
    value = row[column]
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise MetricError(f"{where}: column {column!r} holds {value!r}, not a number")
    return float(value)


@dataclass(frozen=True, slots=True)
class PeriodMean:
    """A column of the summaries per window and of the whole run.

    Without warm-up, the value is that of the summary of the whole run. With a warm-up,
    it is computed from the windows that start at or after its end: the mean of their
    values weighted by ``weight`` (for example the number of updates of the climate, over
    which the mean participation of a window is taken), or their sum if ``weight`` is
    ``None`` (for counts such as messages per member).

    Parameters
    ----------
    name, description : str
        Name and description of the metric.
    column : str
        Column of the two summaries.
    weight : str or None
        Column of the window summary weighting each window; ``None`` to add windows up.
    proportion : bool
        Whether the column is a share of events between 0 and 1.
    windows, run : str
        Names of the summary per window and of the summary of the whole run.
    """

    name: str
    description: str
    column: str
    weight: str | None
    proportion: bool = False
    windows: str = "windows"
    run: str = "run"
    per_window: bool = field(default=True, init=False)

    @property
    def summaries(self) -> tuple[str, ...]:
        """Summaries read by the metric."""
        return (self.windows, self.run)

    def values(self, run: RunTables, warmup_ticks: int) -> dict[str, float | None]:
        """Return the value of the run, excluding the warm-up."""
        if warmup_ticks == 0:
            rows = run.table(self.run)
            if len(rows) != 1:
                raise MetricError(f"summary {self.run!r}: {len(rows)} rows, expected 1")
            return {SINGLE: _number(rows[0], self.column, f"summary {self.run!r}")}
        where = f"summary {self.windows!r}"
        rows = run.table(self.windows)
        # The weights first: without them, no warm-up can be excluded, whatever its length.
        if self.weight is not None and rows and self.weight not in rows[0]:
            raise MetricError(
                f"{where}: no column {self.weight!r}, needed to exclude a warm-up; these "
                "summaries were recorded by an earlier version of gasp-sim: run the "
                "experiment again"
            )
        starts = tuple(_start(row, where) for row in rows)
        if warmup_ticks not in starts:
            raise WarmupError(
                f"the warm-up ({warmup_ticks} ticks) does not end where a time window of "
                f"{where} starts (ticks {', '.join(map(str, starts[:5]))}"
                f"{', ...' if len(starts) > 5 else ''})",
                starts,
            )
        total = weights = 0.0
        for row in rows:
            if _start(row, where) < warmup_ticks:
                continue
            value = _number(row, self.column, where)
            if self.weight is None:
                total += value or 0.0
                weights = 1.0
                continue
            weight = _number(row, self.weight, where)
            if value is None or not weight:
                continue
            total += value * weight
            weights += weight
        if self.weight is None:
            return {SINGLE: total if weights else None}
        return {SINGLE: total / weights if weights else None}

    def curve(self, run: RunTables) -> list[tuple[int, int, float | None]]:
        """Return ``(window, start_tick, value)`` for every window of the run."""
        where = f"summary {self.windows!r}"
        return [
            (_integer(row, "window", where), _start(row, where), _number(row, self.column, where))
            for row in run.table(self.windows)
        ]


@dataclass(frozen=True, slots=True)
class PeriodChange:
    """Change of a column per window between the start and the end of a run (ADR-0025).

    The value is the mean of the first ``early_windows`` time windows minus the mean of
    the last ``late_share`` of the windows (at least one), each mean weighted by
    ``weight``: positive when the column declines. Windows before the warm-up are left
    out, so the start is the first window after it. With time windows of one cycle of
    consultations (``recording.window_hours`` equal to their period), the default compares
    the first cycle with the last fifth of the run. A run with too few windows for the two
    periods to be apart has no value.

    The analysis can give the start period as a length instead (``start_ticks``, from the
    setting ``decline_start_hours``, ADR-0026): the windows that start within that many
    ticks after the warm-up. That length must end where a time window starts, so that no
    window is cut in two. The end period is not changed: the last ``late_share`` of the
    windows after the warm-up.

    Parameters
    ----------
    name, description : str
        Name and description of the metric.
    column : str
        Column of the summary per window.
    weight : str or None
        Column weighting each window; ``None`` for plain means.
    early_windows : int
        Number of windows at the start (1 by default).
    late_share : float
        Share of the windows at the end, between 0 and 1 (0.2 by default: the last fifth).
    windows : str
        Name of the summary per window.
    start_ticks : int or None
        Length of the start period in ticks, after the warm-up; when given, it replaces
        ``early_windows``. Set by the analysis for each run (ADR-0026).
    """

    name: str
    description: str
    column: str
    weight: str | None
    early_windows: int = 1
    late_share: float = 0.2
    windows: str = "windows"
    start_ticks: int | None = None
    proportion: bool = field(default=False, init=False)
    per_window: bool = field(default=True, init=False)

    def __post_init__(self) -> None:
        """Check the periods."""
        if self.early_windows < 1:
            raise ValueError(f"{self.name}: early_windows must be at least 1")
        if not 0 < self.late_share < 1:
            raise ValueError(f"{self.name}: late_share must be between 0 and 1")
        if self.start_ticks is not None and self.start_ticks < 1:
            raise ValueError(f"{self.name}: start_ticks must be at least 1")

    @property
    def summaries(self) -> tuple[str, ...]:
        """Summaries read by the metric."""
        return (self.windows,)

    def values(self, run: RunTables, warmup_ticks: int) -> dict[str, float | None]:
        """Return the change of the run: start minus end, after the warm-up."""
        where = f"summary {self.windows!r}"
        rows = run.table(self.windows)
        if self.weight is not None and rows and self.weight not in rows[0]:
            raise MetricError(
                f"{where}: no column {self.weight!r}; these summaries were recorded by an "
                "earlier version of gasp-sim: run the experiment again"
            )
        starts = tuple(_start(row, where) for row in rows)
        if warmup_ticks and warmup_ticks not in starts:
            raise WarmupError(
                f"the warm-up ({warmup_ticks} ticks) does not end where a time window of "
                f"{where} starts (ticks {', '.join(map(str, starts[:5]))}"
                f"{', ...' if len(starts) > 5 else ''})",
                starts,
            )
        kept = [row for row in rows if _start(row, where) >= warmup_ticks]
        early = self._early_windows(kept, warmup_ticks, where)
        late = max(1, math.ceil(self.late_share * len(kept)))
        if early + late > len(kept):
            return {SINGLE: None}
        early_mean = self._mean(kept[:early], where)
        late_mean = self._mean(kept[-late:], where)
        if early_mean is None or late_mean is None:
            return {SINGLE: None}
        return {SINGLE: early_mean - late_mean}

    def _early_windows(
        self, kept: Sequence[Mapping[str, Value]], warmup_ticks: int, where: str
    ) -> int:
        """Return the number of windows of the start period, after the warm-up."""
        if self.start_ticks is None:
            return self.early_windows
        starts = tuple(_start(row, where) for row in kept)
        end = warmup_ticks + self.start_ticks
        if end not in starts:
            raise PeriodBoundaryError(
                f"the start period ({self.start_ticks} ticks after the warm-up) does not end "
                f"where a time window of {where} starts",
                starts,
            )
        return starts.index(end)

    def _mean(self, rows: Sequence[Mapping[str, Value]], where: str) -> float | None:
        total = weights = 0.0
        for row in rows:
            value = _number(row, self.column, where)
            weight = 1.0 if self.weight is None else _number(row, self.weight, where)
            if value is None or not weight:
                continue
            total += value * weight
            weights += weight
        return total / weights if weights else None


def _integer(row: Mapping[str, Value], column: str, where: str) -> int:
    value = _number(row, column, where)
    if value is None:
        raise MetricError(f"{where}: column {column!r} is empty")
    return int(value)


def _start(row: Mapping[str, Value], where: str) -> int:
    return _integer(row, "start_tick", where)


@dataclass(frozen=True, slots=True)
class RunValue:
    """A column of a summary of the whole run that has one row per run."""

    name: str
    description: str
    summary: str
    column: str
    proportion: bool = False
    per_window: bool = field(default=False, init=False)

    @property
    def summaries(self) -> tuple[str, ...]:
        """Summaries read by the metric."""
        return (self.summary,)

    def values(self, run: RunTables, warmup_ticks: int) -> dict[str, float | None]:
        """Return the value of the run (the warm-up cannot be excluded)."""
        rows = run.table(self.summary)
        if len(rows) != 1:
            raise MetricError(f"summary {self.summary!r}: {len(rows)} rows, expected 1")
        return {SINGLE: _number(rows[0], self.column, f"summary {self.summary!r}")}


@dataclass(frozen=True, slots=True)
class Ratio:
    """Sum of columns divided by a sum of columns, over the rows of a summary.

    With ``group``, one value per group (a column such as ``message_type``); without, one
    value for the run. A group whose denominator is 0 has no value. An empty cell counts as
    0, unless ``empty`` is ``"no_value"``: the group then has no value (for columns that are
    empty when what they count does not exist, such as the alerts of a proxy in a
    condition without proxy).

    Parameters
    ----------
    name, description : str
        Name and description of the metric.
    summary : str
        Summary of the whole run read.
    numerator, denominator : tuple of str
        Columns added up above and below.
    group : str or None
        Column naming the group of each row.
    proportion : bool
        Whether the ratio is a share of events between 0 and 1 (true by default).
    position : str or None
        Column giving the position of each group on an axis in figures (for example
        ``social_risk``).
    empty : {"zero", "no_value"}
        How an empty cell counts: as 0 (by default), or the group has no value.
    optional : tuple of str
        Columns that results recorded by an earlier version may not have; they then count
        as 0 (a status of intentions that did not exist yet, ADR-0033).
    """

    name: str
    description: str
    summary: str
    numerator: tuple[str, ...]
    denominator: tuple[str, ...]
    group: str | None = None
    proportion: bool = True
    position: str | None = None
    empty: Literal["zero", "no_value"] = "zero"
    optional: tuple[str, ...] = ()
    per_window: bool = field(default=False, init=False)

    @property
    def summaries(self) -> tuple[str, ...]:
        """Summaries read by the metric."""
        return (self.summary,)

    def values(self, run: RunTables, warmup_ticks: int) -> dict[str, float | None]:
        """Return the ratio of the run, per group (the warm-up cannot be excluded)."""
        where = f"summary {self.summary!r}"
        sums: dict[str, list[float]] = {}
        undefined: set[str] = set()
        for row in run.table(self.summary):
            key = SINGLE if self.group is None else _label(row, self.group, where)
            pair = sums.setdefault(key, [0.0, 0.0])
            above = [self._cell(row, column, where) for column in self.numerator]
            below = [self._cell(row, column, where) for column in self.denominator]
            if self.empty == "no_value" and None in (*above, *below):
                undefined.add(key)
            pair[0] += sum(value or 0.0 for value in above)
            pair[1] += sum(value or 0.0 for value in below)
        return {
            key: (above / below if below and key not in undefined else None)
            for key, (above, below) in sums.items()
        }

    def _cell(self, row: Mapping[str, Value], column: str, where: str) -> float | None:
        """Read a number; 0 for an optional column that the summary does not have."""
        if column in self.optional and column not in row:
            return 0.0
        return _number(row, column, where)

    def positions(self, run: RunTables) -> dict[str, float]:
        """Return the position of each group seen in the run (none without ``position``)."""
        if self.position is None or self.group is None:
            return {}
        where = f"summary {self.summary!r}"
        found: dict[str, float] = {}
        for row in run.table(self.summary):
            value = _number(row, self.position, where)
            if value is not None:
                found[_label(row, self.group, where)] = value
        return found


def _label(row: Mapping[str, Value], column: str, where: str) -> str:
    if column not in row:
        raise MetricError(f"{where}: no column {column!r}")
    value = row[column]
    return "" if value is None else str(value)


@dataclass(frozen=True, slots=True)
class RowMean:
    """Mean of a column over the rows of a summary of the run, for example per member.

    Empty cells are left out; no value without a row.
    """

    name: str
    description: str
    summary: str
    column: str
    proportion: bool = False
    per_window: bool = field(default=False, init=False)

    @property
    def summaries(self) -> tuple[str, ...]:
        """Summaries read by the metric."""
        return (self.summary,)

    def values(self, run: RunTables, warmup_ticks: int) -> dict[str, float | None]:
        """Return the mean of the run (the warm-up cannot be excluded)."""
        where = f"summary {self.summary!r}"
        found = [_number(row, self.column, where) for row in run.table(self.summary)]
        kept = [value for value in found if value is not None]
        return {SINGLE: math.fsum(kept) / len(kept) if kept else None}


@dataclass(frozen=True, slots=True)
class WeightedMean:
    """Mean of a column weighted by another, over the rows of a summary of the run."""

    name: str
    description: str
    summary: str
    value: str
    weight: str
    proportion: bool = False
    per_window: bool = field(default=False, init=False)

    @property
    def summaries(self) -> tuple[str, ...]:
        """Summaries read by the metric."""
        return (self.summary,)

    def values(self, run: RunTables, warmup_ticks: int) -> dict[str, float | None]:
        """Return the weighted mean of the run; ``None`` if the weights add up to 0."""
        where = f"summary {self.summary!r}"
        total = weights = 0.0
        for row in run.table(self.summary):
            value = _number(row, self.value, where)
            weight = _number(row, self.weight, where)
            if value is None or not weight:
                continue
            total += value * weight
            weights += weight
        return {SINGLE: total / weights if weights else None}


@dataclass(frozen=True, slots=True)
class Gini:
    """Gini coefficient of a column over the rows of a summary of the run.

    Empty cells are left out; the coefficient has no value if the mean is not positive
    (nobody spoke). See :func:`~gasp_sim.analysis.stats.gini`.
    """

    name: str
    description: str
    summary: str
    column: str
    proportion: bool = field(default=False, init=False)
    per_window: bool = field(default=False, init=False)

    @property
    def summaries(self) -> tuple[str, ...]:
        """Summaries read by the metric."""
        return (self.summary,)

    def values(self, run: RunTables, warmup_ticks: int) -> dict[str, float | None]:
        """Return the Gini coefficient of the run."""
        where = f"summary {self.summary!r}"
        found = [_number(row, self.column, where) for row in run.table(self.summary)]
        return {SINGLE: gini([value for value in found if value is not None])}
