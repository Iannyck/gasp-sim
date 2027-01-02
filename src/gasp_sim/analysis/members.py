"""Results of every member of every run, and their differences between conditions (ADR-0026).

A model that describes its members in summaries of the whole run, one row per member,
declares them with :class:`MemberSummaries`. The analysis then writes two tables:

- ``members.csv``: one row per member of every completed run, with the condition, the
  cell, the repetition and the seed of the run, then the columns of the summary that
  describes the members (their traits, fixed for the run), then the columns of the
  summaries of their results;
- ``member_differences.csv``: for every condition other than the baseline, every cell and
  every repetition, one row per member: the results compared, in the baseline and in the
  condition, and their difference. The two runs of a repetition share their seed, so that
  a member is the same person in both, *unless a condition changes how members are
  drawn*: the difference is computed only when the member has exactly the same row in the
  summary of traits in both runs; otherwise it is left empty and counted.

These summaries cover the whole run: their columns cannot exclude a warm-up.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace

from gasp_sim.analysis.core import Design, RunInfo
from gasp_sim.analysis.metrics import RunTables, Value

__all__ = [
    "MemberDifferences",
    "MemberSummaries",
    "MemberTable",
    "member_differences",
    "member_table",
]

#: Columns that locate a row of ``members.csv``, before the grid and after it.
_MEMBER_START = ("run_id", "condition", "cell")
_MEMBER_END = ("repetition", "seed")


@dataclass(frozen=True, slots=True)
class MemberSummaries:
    """Summaries of a model that give one row per member of a run (ADR-0026).

    Parameters
    ----------
    traits : str
        Summary of the whole run that describes every member at the start (traits and the
        parameters derived from them), the same however the run goes.
    results : tuple of str
        Summaries of the whole run that give the results of every member.
    compared : tuple of str
        Numeric columns of ``results`` compared member by member between every condition
        and the baseline (``member_differences.csv``), and between groups of members
        (ADR-0027).
    column : str
        Column that names the member in every one of these summaries.
    proportions : tuple of str
        Columns of ``compared`` that are shares between 0 and 1: the comparisons of groups
        of members also give them on the log-odds scale (ADR-0027).

    Raises
    ------
    ValueError
        If a column of ``proportions`` is not one of ``compared``.
    """

    traits: str
    results: tuple[str, ...] = ()
    compared: tuple[str, ...] = ()
    column: str = "agent"
    proportions: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Check that the proportions are columns compared."""
        unknown = [name for name in self.proportions if name not in self.compared]
        if unknown:
            raise ValueError(
                f"Proportions {', '.join(map(repr, unknown))} of the members are not "
                "columns compared."
            )

    @property
    def summaries(self) -> tuple[str, ...]:
        """Every summary read: the traits, then the results."""
        return (self.traits, *self.results)

    def without(
        self, absent: Collection[str], columns: Mapping[str, Sequence[str]]
    ) -> MemberSummaries:
        """Return the same summaries without the results ``absent`` and what they compare.

        Used when the members of an experiment have no such results, such as their work in
        a team without tasks (ADR-0033). ``columns`` gives the columns of every summary.
        """
        lost = {name for summary in self.results if summary in absent for name in columns[summary]}
        return replace(
            self,
            results=tuple(name for name in self.results if name not in absent),
            compared=tuple(name for name in self.compared if name not in lost),
            proportions=tuple(name for name in self.proportions if name not in lost),
        )


@dataclass(frozen=True, slots=True)
class MemberTable:
    """Columns and rows of ``members.csv``.

    Attributes
    ----------
    header : tuple of str
        Columns, in order.
    rows : tuple of tuple
        One row per member of every completed run, in the order of the plan.
    missing : tuple of str
        Summaries absent from the experiment (recorded by an earlier version): their
        columns are empty.
    """

    header: tuple[str, ...]
    rows: tuple[tuple[Value, ...], ...]
    missing: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MemberDifferences:
    """Columns and rows of ``member_differences.csv``, with what was left out.

    Attributes
    ----------
    header : tuple of str
        Columns, in order.
    rows : tuple of tuple
        One row per member, condition other than the baseline, cell and repetition whose
        two runs completed.
    pairs : int
        Pairs of runs compared.
    excluded_pairs : int
        Pairs left out: a run failed.
    different : int
        Members whose traits differ between the two runs (or who are in one run only):
        their differences are empty.
    """

    header: tuple[str, ...]
    rows: tuple[tuple[Value, ...], ...]
    pairs: int
    excluded_pairs: int
    different: int = field(default=0)


def member_table(
    design: Design,
    tables: Mapping[str, RunTables],
    members: MemberSummaries,
    columns: Mapping[str, Sequence[str]],
    missing: Sequence[str] = (),
) -> MemberTable:
    """Join the summaries of the members of every completed run (``members.csv``).

    Parameters
    ----------
    design : Design
        The plan of the experiment.
    tables : mapping
        Summaries of every completed run, by run identifier.
    members : MemberSummaries
        The summaries to join.
    columns : mapping
        Columns of every summary, by name, without ``run_id``.
    missing : sequence of str
        Summaries absent from the experiment; their columns stay empty.
    """
    kept = _kept_columns(members, columns)
    header = (
        *_MEMBER_START,
        *design.grid,
        *_MEMBER_END,
        members.column,
        *(name for summary in members.summaries for name in kept[summary]),
    )
    rows = []
    for run in design.runs:
        if not run.completed:
            continue
        found = {
            summary: _by_member(tables[run.run_id], summary, members.column)
            for summary in members.summaries
        }
        for member in _members(found, members):
            row: list[Value] = [
                run.run_id,
                run.condition,
                run.cell,
                *design.cells[run.cell],
                run.repetition,
                run.seed,
                member,
            ]
            for summary in members.summaries:
                line = found[summary].get(member, {})
                row += [line.get(name) for name in kept[summary]]
            rows.append(tuple(row))
    return MemberTable(header, tuple(rows), tuple(missing))


def member_differences(
    design: Design,
    tables: Mapping[str, RunTables],
    members: MemberSummaries,
    baseline: str,
) -> MemberDifferences:
    """Compare every member between every condition and the baseline (ADR-0026).

    A member is compared only when its row of the summary of traits is the same in both
    runs; otherwise its differences are empty and it is counted in
    :attr:`MemberDifferences.different`.
    """
    header = (
        "cell",
        *design.grid,
        "condition",
        "baseline",
        "repetition",
        "seed",
        members.column,
        "baseline_run_id",
        "condition_run_id",
        "same_traits",
        *(
            f"{name}_{suffix}"
            for name in members.compared
            for suffix in ("baseline", "condition", "difference")
        ),
    )
    cases: dict[tuple[int, str], dict[int, RunInfo]] = {}
    for run in design.runs:
        cases.setdefault((run.cell, run.condition), {})[run.repetition] = run
    rows = []
    pairs = excluded = different = 0
    for cell in range(len(design.cells)):
        reference = cases.get((cell, baseline), {})
        for condition in design.conditions:
            if condition == baseline:
                continue
            compared = cases.get((cell, condition), {})
            for repetition in sorted(set(reference) | set(compared)):
                first, second = reference.get(repetition), compared.get(repetition)
                if first is None or second is None or not (first.completed and second.completed):
                    excluded += 1
                    continue
                pairs += 1
                before = _member_rows(tables[first.run_id], members)
                after = _member_rows(tables[second.run_id], members)
                for member in dict.fromkeys([*before[0], *after[0]]):
                    same = member in before[0] and before[0].get(member) == after[0].get(member)
                    different += not same
                    row: list[Value] = [
                        cell,
                        *design.cells[cell],
                        condition,
                        baseline,
                        repetition,
                        first.seed,
                        member,
                        first.run_id,
                        second.run_id,
                        same,
                    ]
                    for name in members.compared:
                        old = _number(before[1].get(member, {}).get(name))
                        new = _number(after[1].get(member, {}).get(name))
                        difference = (
                            new - old if same and old is not None and new is not None else None
                        )
                        row += [old, new, difference]
                    rows.append(tuple(row))
    return MemberDifferences(header, tuple(rows), pairs, excluded, different)


def _kept_columns(
    members: MemberSummaries, columns: Mapping[str, Sequence[str]]
) -> dict[str, tuple[str, ...]]:
    """Columns of every summary in ``members.csv``: all but ``run_id`` and the member."""
    return {
        summary: tuple(name for name in columns[summary] if name not in ("run_id", members.column))
        for summary in members.summaries
    }


def _by_member(run: RunTables, summary: str, column: str) -> dict[Value, Mapping[str, Value]]:
    return {row[column]: row for row in run.table(summary)}


def _members(found: Mapping[str, Mapping[Value, object]], members: MemberSummaries) -> list[Value]:
    """Members of a run, in the order of the summary of traits, then of the results."""
    order: dict[Value, None] = {}
    for summary in members.summaries:
        order.update(dict.fromkeys(found[summary]))
    return list(order)


def _member_rows(
    run: RunTables, members: MemberSummaries
) -> tuple[dict[Value, dict[str, Value]], dict[Value, dict[str, Value]]]:
    """Return the traits and the results of every member of a run, without ``run_id``."""
    traits = {
        row[members.column]: {key: value for key, value in row.items() if key != "run_id"}
        for row in run.table(members.traits)
    }
    results: dict[Value, dict[str, Value]] = {}
    for summary in members.results:
        for row in run.table(summary):
            results.setdefault(row[members.column], {}).update(row)
    return traits, results


def _number(value: Value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return value
