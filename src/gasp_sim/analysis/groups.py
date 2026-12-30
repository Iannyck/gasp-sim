"""Comparisons of groups of members between cells and between groups (ADR-0027).

Groups of members are declared by number (``member_groups: {unchanged: [2, 3, 4, 5, 6,
7]}``). Two comparisons use them, on the columns that a model compares member by member
(:attr:`~gasp_sim.analysis.members.MemberSummaries.compared`):

- **between a cell and the reference cell** (``member_cell_differences.csv``): the members
  of a group in a cell against the same members in the reference cell, repetition by
  repetition. The difference of level, in every condition, and the difference of the
  gains of every condition over the baseline (an interaction);
- **between two groups of the same cell** (``member_group_differences.csv``): the first
  group against the second, in the same runs. The difference of level, in every
  condition, and the difference of their gains over the baseline.

**Only unchanged members are compared.** A member is kept in a repetition only when its
row of the summary of traits is the same in every run compared (same seed, same profile):
it is then the same person, and a difference of its results comes from the cell or the
condition, through the team. A member whose traits differ, who is absent from a run, or
who has no value is left out of that repetition, and counted.

**The mean of a group is taken in every run first**, then the Student interval is computed
over the repetitions, because the members of the same run are not independent. On the
log-odds scale (columns that are shares), every member's value is turned into log-odds
first; a member at 0 or 1 is left out, and counted. These summaries cover the whole run:
they cannot exclude a warm-up.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from statistics import fmean
from typing import Literal

from gasp_sim.analysis.core import AnalysisError, Design, RunInfo
from gasp_sim.analysis.members import MemberSummaries
from gasp_sim.analysis.metrics import RunTables, Value
from gasp_sim.analysis.stats import MeanSummary, logit, summarize

__all__ = [
    "GroupCellRow",
    "GroupContrastRow",
    "MemberData",
    "check_groups",
    "group_cell_differences",
    "group_contrasts",
    "member_data",
]

type Scale = Literal["absolute", "logodds"]
type Comparison = Literal["level", "gain"]

#: Traits and results of every member of one run, by member.
type _Rows = tuple[dict[Value, dict[str, Value]], dict[Value, dict[str, Value]]]


@dataclass(frozen=True, slots=True)
class MemberData:
    """Traits and results of the members of every completed run, read once.

    Attributes
    ----------
    runs : mapping
        By run identifier: the row of the summary of traits of every member (without
        ``run_id``), then its results (the columns of every summary of results).
    """

    runs: Mapping[str, _Rows]

    def members(self) -> set[Value]:
        """Every member present in at least one run."""
        return {member for traits, _ in self.runs.values() for member in traits}


def member_data(
    design: Design, tables: Mapping[str, RunTables], members: MemberSummaries
) -> MemberData:
    """Read the traits and results of the members of every completed run."""
    runs: dict[str, _Rows] = {}
    for run in design.runs:
        if not run.completed:
            continue
        found = tables[run.run_id]
        traits = {
            row[members.column]: {key: value for key, value in row.items() if key != "run_id"}
            for row in found.table(members.traits)
        }
        results: dict[Value, dict[str, Value]] = {}
        for summary in members.results:
            for row in found.table(summary):
                results.setdefault(row[members.column], {}).update(row)
        runs[run.run_id] = (traits, results)
    return MemberData(runs)


def check_groups(data: MemberData, groups: Mapping[str, Sequence[int]]) -> None:
    """Check that every member of every group is in at least one run.

    Raises
    ------
    AnalysisError
        If a member of a group is in no completed run.
    """
    present = data.members()
    for name, numbers in groups.items():
        absent = [number for number in numbers if number not in present]
        if absent:
            found = sorted(member for member in present if isinstance(member, int))
            raise AnalysisError(
                f"member_groups: group {name!r} names members that are in no run: "
                f"{', '.join(map(str, absent))} (members: {_span(found)})"
            )


@dataclass(frozen=True, slots=True)
class GroupCellRow:
    """A group of members in a cell against the same members in the reference cell.

    Attributes
    ----------
    group : str
        The group.
    cell, reference_cell : int
        The cell compared and the reference cell.
    condition : str
        The condition.
    measure : str
        The column of the results of the members compared.
    scale : {"absolute", "logodds"}
        ``absolute``: the scale of the column; ``logodds``: the members' log-odds.
    comparison : {"level", "gain"}
        ``level``: the mean of the group in the cell minus its mean in the reference cell,
        in this condition. ``gain``: the gain of the group (condition minus baseline) in
        the cell minus its gain in the reference cell (an interaction).
    baseline : str or None
        For ``gain``, the condition the gains are measured from; ``None`` for ``level``.
    excluded : int
        Repetitions left out: a run failed, or no member of the group could be compared.
    members : float or None
        Mean number of members compared per repetition kept.
    excluded_members : int
        Members of the group left out, added up over the repetitions whose runs completed:
        traits that differ between the runs, absent from a run, or without a value (on
        the log-odds scale, also at 0 or 1).
    reference_mean, cell_mean : float or None
        Means over the repetitions kept: of the mean of the group (``level``) or of its
        gain (``gain``), in the reference cell and in the cell.
    difference : MeanSummary
        Differences ``cell - reference cell``, repetition by repetition.
    reason : str
        Empty when repetitions were compared; otherwise why none could be (ADR-0028).
    """

    group: str
    cell: int
    reference_cell: int
    condition: str
    measure: str
    scale: Scale
    comparison: Comparison
    baseline: str | None
    excluded: int
    members: float | None
    excluded_members: int
    reference_mean: float | None
    cell_mean: float | None
    difference: MeanSummary
    reason: str = ""


@dataclass(frozen=True, slots=True)
class GroupContrastRow:
    """Two groups of members of the same cell compared, in the same runs.

    Attributes
    ----------
    first, second : str
        The groups; differences are ``first - second``.
    cell : int
        The cell.
    condition : str
        The condition.
    measure, scale, comparison, baseline
        As in :class:`GroupCellRow`; ``level`` compares the means of the two groups in the
        runs of this condition, ``gain`` their gains over the baseline.
    excluded : int
        Repetitions left out: a run failed, or a group has no member compared.
    first_members, second_members : float or None
        Mean number of members of each group compared per repetition kept.
    excluded_members : int
        Members of either group left out, added up over the repetitions whose runs
        completed.
    first_mean, second_mean : float or None
        Means over the repetitions kept, of the mean (``level``) or of the gain (``gain``)
        of each group.
    difference : MeanSummary
        Differences ``first - second``, repetition by repetition.
    reason : str
        Empty when repetitions were compared; otherwise why none could be (ADR-0028).
    """

    first: str
    second: str
    cell: int
    condition: str
    measure: str
    scale: Scale
    comparison: Comparison
    baseline: str | None
    excluded: int
    first_members: float | None
    second_members: float | None
    excluded_members: int
    first_mean: float | None
    second_mean: float | None
    difference: MeanSummary
    reason: str = ""


def group_cell_differences(
    design: Design,
    data: MemberData,
    members: MemberSummaries,
    groups: Mapping[str, Sequence[int]],
    baseline: str,
    reference: int,
) -> tuple[GroupCellRow, ...]:
    """Compare every group between every cell and the reference cell (ADR-0027).

    Parameters
    ----------
    design : Design
        The plan of the experiment.
    data : MemberData
        Traits and results of the members of every completed run.
    members : MemberSummaries
        The summaries of the members; their compared columns are the measures.
    groups : mapping
        Members of every group, by number.
    baseline : str
        Condition the gains are measured from.
    reference : int
        The reference cell.
    """
    cases = _by_case(design)
    rows = []
    for name, group in groups.items():
        for cell in range(len(design.cells)):
            if cell == reference:
                continue
            for measure, scale in _measures(members):
                for condition in design.conditions:
                    runs = [cases.get((reference, condition), {}), cases.get((cell, condition), {})]
                    outcome = _compare(runs, data, group, measure, scale, _level)
                    rows.append(
                        _cell_row(name, cell, reference, condition, measure, scale, None, outcome)
                    )
                for condition in design.conditions:
                    if condition == baseline:
                        continue
                    runs = [
                        cases.get((reference, baseline), {}),
                        cases.get((reference, condition), {}),
                        cases.get((cell, baseline), {}),
                        cases.get((cell, condition), {}),
                    ]
                    outcome = _compare(runs, data, group, measure, scale, _gains)
                    rows.append(
                        _cell_row(
                            name, cell, reference, condition, measure, scale, baseline, outcome
                        )
                    )
    return tuple(rows)


def group_contrasts(
    design: Design,
    data: MemberData,
    members: MemberSummaries,
    groups: Mapping[str, Sequence[int]],
    contrasts: Sequence[tuple[str, str]],
    baseline: str,
) -> tuple[GroupContrastRow, ...]:
    """Compare two groups of members in every cell, in the same runs (ADR-0027).

    Parameters are those of :func:`group_cell_differences`, with ``contrasts``, the pairs
    of groups compared (``first - second``), and without a reference cell.
    """
    cases = _by_case(design)
    rows = []
    for first, second in contrasts:
        for cell in range(len(design.cells)):
            for measure, scale in _measures(members):
                for condition in design.conditions:
                    runs = [cases.get((cell, condition), {})]
                    outcome = _contrast(
                        runs, data, groups[first], groups[second], measure, scale, _single
                    )
                    rows.append(
                        _contrast_row(first, second, cell, condition, measure, scale, None, outcome)
                    )
                for condition in design.conditions:
                    if condition == baseline:
                        continue
                    runs = [cases.get((cell, baseline), {}), cases.get((cell, condition), {})]
                    outcome = _contrast(
                        runs, data, groups[first], groups[second], measure, scale, _gain
                    )
                    rows.append(
                        _contrast_row(
                            first, second, cell, condition, measure, scale, baseline, outcome
                        )
                    )
    return tuple(rows)


# ------------------------------------------------------------------------------ helpers


@dataclass(frozen=True, slots=True)
class _Outcome:
    """Pairs of values kept, repetition by repetition, with what was left out."""

    pairs: tuple[tuple[float, float], ...]
    counts: tuple[tuple[int, ...], ...]
    repetitions: int
    excluded_members: int
    completed: int = 0
    without_value: int = 0

    def reason(self) -> str:
        """Why no repetition could be compared; empty if some were (ADR-0028)."""
        if self.pairs:
            return ""
        if not self.completed:
            return "no completed runs"
        if not self.without_value:
            return "members not the same people (or absent) in any repetition"
        return "no member with a value in every run"


def _by_case(design: Design) -> dict[tuple[int, str], dict[int, RunInfo]]:
    cases: dict[tuple[int, str], dict[int, RunInfo]] = {}
    for run in design.runs:
        cases.setdefault((run.cell, run.condition), {})[run.repetition] = run
    return cases


def _measures(members: MemberSummaries) -> list[tuple[str, Scale]]:
    found: list[tuple[str, Scale]] = []
    for name in members.compared:
        found.append((name, "absolute"))
        if name in members.proportions:
            found.append((name, "logodds"))
    return found


def _runs_of(
    runs: Sequence[Mapping[int, RunInfo]], repetition: int, data: MemberData
) -> list[_Rows] | None:
    """Return the members of the runs of a repetition; ``None`` if one is missing or failed."""
    found = []
    for case in runs:
        run = case.get(repetition)
        if run is None or not run.completed or run.run_id not in data.runs:
            return None
        found.append(data.runs[run.run_id])
    return found


def _kept(
    rows: Sequence[_Rows], group: Sequence[int], measure: str, scale: Scale
) -> tuple[list[list[float]], int, int]:
    """Return the values of the members of a group comparable in these runs, run by run.

    A member is kept when it has the same row of traits in every run and a value in every
    run (on the log-odds scale, strictly between 0 and 1).
    """
    kept: list[list[float]] = []
    other_people = without_value = 0
    for member in group:
        traits = [run[0].get(member) for run in rows]
        if traits[0] is None or any(found != traits[0] for found in traits[1:]):
            other_people += 1
            continue
        values = [_value(run[1].get(member, {}).get(measure), scale) for run in rows]
        if any(value is None for value in values):
            without_value += 1
            continue
        kept.append([value for value in values if value is not None])
    return kept, other_people, without_value


def _value(value: Value, scale: Scale) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float) or math.isnan(value):
        return None
    if scale == "logodds":
        return logit(float(value))
    return float(value)


# How the values of a member, run by run, give the value compared: two runs give
# (first, second); four runs (reference baseline, reference condition, cell baseline,
# cell condition) give the two gains. ``_single`` and ``_gain`` give one value per member.
def _level(values: Sequence[float]) -> tuple[float, float]:
    return values[0], values[1]


def _gains(values: Sequence[float]) -> tuple[float, float]:
    return values[1] - values[0], values[3] - values[2]


def _single(values: Sequence[float]) -> float:
    return values[0]


def _gain(values: Sequence[float]) -> float:
    return values[1] - values[0]


def _compare(
    runs: Sequence[Mapping[int, RunInfo]],
    data: MemberData,
    group: Sequence[int],
    measure: str,
    scale: Scale,
    pair: Callable[[Sequence[float]], tuple[float, float]],
) -> _Outcome:
    """Compare a group in sets of runs, repetition by repetition: mean of each member's pair."""
    repetitions = sorted(set().union(*(case.keys() for case in runs)))
    pairs: list[tuple[float, float]] = []
    counts: list[tuple[int, ...]] = []
    left = completed = without_value = 0
    for repetition in repetitions:
        rows = _runs_of(runs, repetition, data)
        if rows is None:
            continue
        completed += 1
        kept, other_people, missing = _kept(rows, group, measure, scale)
        left += other_people + missing
        without_value += missing
        if not kept:
            continue
        found = [pair(values) for values in kept]
        pairs.append((fmean(first for first, _ in found), fmean(second for _, second in found)))
        counts.append((len(kept),))
    return _Outcome(tuple(pairs), tuple(counts), len(repetitions), left, completed, without_value)


def _contrast(
    runs: Sequence[Mapping[int, RunInfo]],
    data: MemberData,
    first: Sequence[int],
    second: Sequence[int],
    measure: str,
    scale: Scale,
    value: Callable[[Sequence[float]], float],
) -> _Outcome:
    """Compare two groups in the same runs, repetition by repetition: mean of each group."""
    repetitions = sorted(set().union(*(case.keys() for case in runs)))
    pairs: list[tuple[float, float]] = []
    counts: list[tuple[int, ...]] = []
    left = completed = without_value = 0
    for repetition in repetitions:
        rows = _runs_of(runs, repetition, data)
        if rows is None:
            continue
        completed += 1
        kept_first, people_first, missing_first = _kept(rows, first, measure, scale)
        kept_second, people_second, missing_second = _kept(rows, second, measure, scale)
        left += people_first + missing_first + people_second + missing_second
        without_value += missing_first + missing_second
        if not kept_first or not kept_second:
            continue
        pairs.append(
            (
                fmean(value(values) for values in kept_first),
                fmean(value(values) for values in kept_second),
            )
        )
        counts.append((len(kept_first), len(kept_second)))
    return _Outcome(tuple(pairs), tuple(counts), len(repetitions), left, completed, without_value)


def _mean_count(counts: Sequence[tuple[int, ...]], index: int) -> float | None:
    return fmean(count[index] for count in counts) if counts else None


def _cell_row(
    group: str,
    cell: int,
    reference: int,
    condition: str,
    measure: str,
    scale: Scale,
    baseline: str | None,
    outcome: _Outcome,
) -> GroupCellRow:
    return GroupCellRow(
        group=group,
        cell=cell,
        reference_cell=reference,
        condition=condition,
        measure=measure,
        scale=scale,
        comparison="level" if baseline is None else "gain",
        baseline=baseline,
        excluded=outcome.repetitions - len(outcome.pairs),
        members=_mean_count(outcome.counts, 0),
        excluded_members=outcome.excluded_members,
        reference_mean=summarize([first for first, _ in outcome.pairs]).mean,
        cell_mean=summarize([second for _, second in outcome.pairs]).mean,
        difference=summarize([second - first for first, second in outcome.pairs]),
        reason=outcome.reason(),
    )


def _contrast_row(
    first: str,
    second: str,
    cell: int,
    condition: str,
    measure: str,
    scale: Scale,
    baseline: str | None,
    outcome: _Outcome,
) -> GroupContrastRow:
    return GroupContrastRow(
        first=first,
        second=second,
        cell=cell,
        condition=condition,
        measure=measure,
        scale=scale,
        comparison="level" if baseline is None else "gain",
        baseline=baseline,
        excluded=outcome.repetitions - len(outcome.pairs),
        first_members=_mean_count(outcome.counts, 0),
        second_members=_mean_count(outcome.counts, 1),
        excluded_members=outcome.excluded_members,
        first_mean=summarize([one for one, _ in outcome.pairs]).mean,
        second_mean=summarize([other for _, other in outcome.pairs]).mean,
        difference=summarize([one - other for one, other in outcome.pairs]),
        reason=outcome.reason(),
    )


def _span(numbers: Sequence[int]) -> str:
    if not numbers:
        return "none"
    if numbers == list(range(numbers[0], numbers[-1] + 1)) and len(numbers) > 2:
        return f"{numbers[0]} to {numbers[-1]}"
    return ", ".join(map(str, numbers))
