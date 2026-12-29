"""Comparisons of groups of members between cells and between groups (ADR-0027)."""

import math

import pytest

from gasp_sim.analysis.core import AnalysisError, Design, RunInfo
from gasp_sim.analysis.groups import (
    check_groups,
    group_cell_differences,
    group_contrasts,
    member_data,
)
from gasp_sim.analysis.members import MemberSummaries
from gasp_sim.analysis.metrics import RunTables

MEMBERS = MemberSummaries(
    traits="traits",
    results=("speech",),
    compared=("rate", "spoke"),
    proportions=("rate",),
)


def info(cell: int, condition: str, repetition: int, completed: bool = True) -> RunInfo:
    return RunInfo(
        f"{condition}-c{cell}-r{repetition}", cell, condition, repetition, 10 + repetition,
        completed, 5 if completed else None,
    )  # fmt: skip


def run(bold: list[float], rate: list[float]) -> RunTables:
    return RunTables(
        {
            "traits": [
                {"run_id": "x", "agent": agent, "bold": value} for agent, value in enumerate(bold)
            ],
            "speech": [
                {"run_id": "x", "agent": agent, "rate": value, "spoke": round(value * 10)}
                for agent, value in enumerate(rate)
            ],
        }
    )


RUNS = (
    info(0, "control", 0),
    info(0, "gasp", 0),
    info(0, "control", 1),
    info(0, "gasp", 1),
    info(1, "control", 0),
    info(1, "gasp", 0),
    info(1, "control", 1),
    info(1, "gasp", 1, completed=False),
)
DESIGN = Design(("control", "gasp"), ("team",), (("same",), ("changed",)), RUNS)
TABLES = {
    # Cell 0, the reference cell.
    "control-c0-r0": run([0.1, 0.5, 0.9], [0.2, 0.4, 0.6]),
    "gasp-c0-r0": run([0.1, 0.5, 0.9], [0.3, 0.5, 0.7]),
    "control-c0-r1": run([0.2, 0.5, 0.9], [0.1, 0.1, 0.1]),
    "gasp-c0-r1": run([0.2, 0.5, 0.9], [0.2, 0.2, 0.2]),
    # Cell 1: member 0 is another person; members 1 and 2 are the same people.
    "control-c1-r0": run([0.8, 0.5, 0.9], [0.5, 0.5, 0.5]),
    "gasp-c1-r0": run([0.8, 0.5, 0.9], [0.6, 0.7, 0.8]),
    "control-c1-r1": run([0.7, 0.5, 0.9], [0.3, 0.3, 0.0]),
}
DATA = member_data(DESIGN, TABLES, MEMBERS)
GROUPS = {"everyone": (0, 1, 2)}


def logodds(value: float) -> float:
    return math.log(value / (1 - value))


def find(rows, **wanted):  # type: ignore[no-untyped-def]
    found = [
        row for row in rows if all(getattr(row, key) == value for key, value in wanted.items())
    ]
    assert len(found) == 1
    return found[0]


def test_only_unchanged_members_are_compared_between_cells() -> None:
    rows = group_cell_differences(DESIGN, DATA, MEMBERS, GROUPS, "control", 0)
    level = find(rows, condition="control", measure="rate", scale="absolute", comparison="level")
    # Member 0 differs in both repetitions; members 1 and 2: 0.5 - 0.5, then 0.15 - 0.1.
    assert level.difference.count == 2
    assert level.difference.mean == pytest.approx(0.025)
    assert (level.reference_mean, level.cell_mean) == (pytest.approx(0.3), pytest.approx(0.325))
    assert (level.members, level.excluded_members, level.excluded) == (2.0, 2, 0)
    assert (level.group, level.cell, level.reference_cell, level.baseline) == (
        "everyone",
        1,
        0,
        None,
    )


def test_a_failed_run_leaves_its_repetition_out() -> None:
    rows = group_cell_differences(DESIGN, DATA, MEMBERS, GROUPS, "control", 0)
    level = find(rows, condition="gasp", measure="rate", scale="absolute", comparison="level")
    assert level.difference.count == 1
    assert level.difference.mean == pytest.approx(0.75 - 0.6)
    # Only the repetition whose runs completed counts its members left out.
    assert (level.excluded, level.excluded_members) == (1, 1)


def test_the_gain_of_a_group_is_compared_between_cells() -> None:
    rows = group_cell_differences(DESIGN, DATA, MEMBERS, GROUPS, "control", 0)
    gain = find(rows, condition="gasp", measure="rate", scale="absolute", comparison="gain")
    assert gain.baseline == "control"
    # Members 1 and 2 gain 0.1 each in the reference cell, 0.2 and 0.3 in the cell.
    assert (gain.reference_mean, gain.cell_mean) == (pytest.approx(0.1), pytest.approx(0.25))
    assert gain.difference.mean == pytest.approx(0.15)
    assert gain.difference.count == 1
    assert not [row for row in rows if row.comparison == "gain" and row.condition == "control"]


def test_log_odds_are_taken_member_by_member_and_leave_out_0_and_1() -> None:
    rows = group_cell_differences(DESIGN, DATA, MEMBERS, GROUPS, "control", 0)
    level = find(rows, condition="control", measure="rate", scale="logodds", comparison="level")
    # Repetition 0: members 1 and 2 (log-odds of 0.4 and 0.6 average to 0, so do 0.5's).
    # Repetition 1: member 2 is at 0 in the cell, left out; member 1 goes from 0.1 to 0.3.
    assert level.difference.count == 2
    assert level.difference.mean == pytest.approx((0 + logodds(0.3) - logodds(0.1)) / 2)
    assert (level.members, level.excluded_members) == (1.5, 3)
    # Columns that are not shares are not compared in log-odds.
    assert {row.scale for row in rows if row.measure == "spoke"} == {"absolute"}


def test_rows_come_by_group_cell_measure_and_scale() -> None:
    rows = group_cell_differences(DESIGN, DATA, MEMBERS, {"a": (1,), "b": (2,)}, "control", 0)
    assert [(row.group, row.measure, row.scale, row.condition, row.comparison) for row in rows][
        :4
    ] == [
        ("a", "rate", "absolute", "control", "level"),
        ("a", "rate", "absolute", "gasp", "level"),
        ("a", "rate", "absolute", "gasp", "gain"),
        ("a", "rate", "logodds", "control", "level"),
    ]
    assert len(rows) == 2 * 3 * 3
    assert {row.cell for row in rows} == {1}


def test_a_group_whose_members_all_change_has_empty_rows() -> None:
    rows = group_cell_differences(DESIGN, DATA, MEMBERS, {"first": (0,)}, "control", 0)
    assert {row.difference.count for row in rows} == {0}
    assert {row.difference.mean for row in rows} == {None}
    level = find(rows, condition="control", measure="rate", scale="absolute", comparison="level")
    assert (level.excluded, level.excluded_members, level.members) == (2, 2, None)
    assert level.reason == "members not the same people (or absent) in any repetition"
    # Rows with pairs give no reason (ADR-0028).
    others = group_cell_differences(DESIGN, DATA, MEMBERS, {"two": (1, 2)}, "control", 0)
    assert {row.reason for row in others} == {""}


def test_rows_without_pair_say_why() -> None:
    tables = dict(TABLES)
    for name in ("control-c1-r0", "control-c1-r1"):
        found = run([0.8, 0.5, 0.9], [0.5, 0.5, 0.5])
        found.table("speech")[1]["rate"] = None
        tables[name] = found
    data = member_data(DESIGN, tables, MEMBERS)
    rows = group_cell_differences(DESIGN, data, MEMBERS, {"one": (1,)}, "control", 0)
    level = find(rows, condition="control", measure="rate", scale="absolute", comparison="level")
    assert level.reason == "no member with a value in every run"
    # In cell 1, the run of gasp of repetition 1 failed; repetition 0 is left alone.
    failed = Design(
        DESIGN.conditions,
        DESIGN.grid,
        DESIGN.cells,
        (*RUNS[:5], info(1, "gasp", 0, completed=False), *RUNS[6:]),
    )
    rows = group_cell_differences(failed, DATA, MEMBERS, {"one": (1,)}, "control", 0)
    gain = find(rows, condition="gasp", measure="rate", scale="absolute", comparison="gain")
    assert gain.reason == "no completed runs"
    contrasts = group_contrasts(
        failed, DATA, MEMBERS, {"a": (0,), "b": (1,)}, [("a", "b")], "control"
    )
    gain = find(
        contrasts, cell=1, condition="gasp", measure="rate", scale="absolute", comparison="gain"
    )
    assert gain.reason == "no completed runs"


def test_two_groups_are_compared_in_the_same_runs() -> None:
    rows = group_contrasts(DESIGN, DATA, MEMBERS, {"a": (0,), "b": (1, 2)}, [("a", "b")], "control")
    level = find(
        rows, cell=0, condition="control", measure="rate", scale="absolute", comparison="level"
    )
    # Repetition 0: 0.2 - 0.5; repetition 1: 0.1 - 0.1.
    assert level.difference.mean == pytest.approx(-0.15)
    assert (level.first_mean, level.second_mean) == (pytest.approx(0.15), pytest.approx(0.3))
    assert (level.first_members, level.second_members) == (1.0, 2.0)
    gain = find(rows, cell=1, condition="gasp", measure="rate", scale="absolute", comparison="gain")
    # Cell 1, repetition 0: member 0 gains 0.1, members 1 and 2 0.2 and 0.3; repetition 1
    # failed.
    assert gain.difference.mean == pytest.approx(0.1 - 0.25)
    assert (gain.difference.count, gain.excluded, gain.baseline) == (1, 1, "control")
    assert (gain.first, gain.second) == ("a", "b")


def test_a_member_drawn_otherwise_by_a_condition_is_left_out_of_a_gain() -> None:
    tables = dict(TABLES)
    tables["gasp-c0-r0"] = run([0.3, 0.5, 0.9], [0.3, 0.5, 0.7])
    data = member_data(DESIGN, tables, MEMBERS)
    rows = group_contrasts(DESIGN, data, MEMBERS, {"a": (0,), "b": (1, 2)}, [("a", "b")], "control")
    gain = find(rows, cell=0, condition="gasp", measure="rate", scale="absolute", comparison="gain")
    # Repetition 0: member 0 differs between control and gasp, so group a is empty.
    assert (gain.difference.count, gain.excluded, gain.excluded_members) == (1, 1, 1)


def test_every_member_of_a_group_must_be_in_a_run() -> None:
    check_groups(DATA, {"everyone": (0, 1, 2)})
    with pytest.raises(AnalysisError, match=r"'late' names members that are in no run: 5, 8 "):
        check_groups(DATA, {"everyone": (0,), "late": (5, 2, 8)})
    with pytest.raises(AnalysisError, match=r"\(members: 0 to 2\)"):
        check_groups(DATA, {"late": (5,)})


def test_proportions_are_columns_compared() -> None:
    with pytest.raises(ValueError, match="'rate' of the members are not columns compared"):
        MemberSummaries(traits="traits", compared=("spoke",), proportions=("rate",))


def test_a_member_without_value_is_left_out() -> None:
    tables = dict(TABLES)
    empty = run([0.1, 0.5, 0.9], [0.2, 0.4, 0.6])
    empty.table("speech")[1]["rate"] = None
    tables["control-c0-r0"] = empty
    data = member_data(DESIGN, tables, MEMBERS)
    rows = group_cell_differences(DESIGN, data, MEMBERS, {"two": (1, 2)}, "control", 0)
    level = find(rows, condition="control", measure="rate", scale="absolute", comparison="level")
    # Repetition 0: member 1 has no value in the reference cell; member 2 only.
    assert level.excluded_members == 1
    assert level.members == 1.5


def test_members_named_in_an_error_without_members_or_with_gaps() -> None:
    gaps = member_data(
        Design(("control",), (), ((),), (info(0, "control", 0),)),
        {"control-c0-r0": RunTables({"traits": [{"agent": 0}, {"agent": 3}], "speech": []})},
        MEMBERS,
    )
    with pytest.raises(AnalysisError, match=r"\(members: 0, 3\)"):
        check_groups(gaps, {"a": (1,)})
    nobody = member_data(
        Design(("control",), (), ((),), (info(0, "control", 0),)),
        {"control-c0-r0": RunTables({"traits": [], "speech": []})},
        MEMBERS,
    )
    with pytest.raises(AnalysisError, match=r"\(members: none\)"):
        check_groups(nobody, {"a": (1,)})
