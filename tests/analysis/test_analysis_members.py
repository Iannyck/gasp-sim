"""Results of every member, and their differences between conditions (ADR-0026)."""

import pytest

from gasp_sim.analysis.core import Design, RunInfo
from gasp_sim.analysis.members import MemberSummaries, member_differences, member_table
from gasp_sim.analysis.metrics import RunTables

MEMBERS = MemberSummaries(traits="traits", results=("speech",), compared=("spoke", "rate"))
COLUMNS = {"traits": ("agent", "bold"), "speech": ("agent", "spoke", "rate", "note")}


def info(cell: int, condition: str, repetition: int, completed: bool = True) -> RunInfo:
    return RunInfo(
        f"{condition}-c{cell}-r{repetition}", cell, condition, repetition, 10 + repetition,
        completed, 5 if completed else None,
    )  # fmt: skip


def run(bold: list[float], spoke: list[int]) -> RunTables:
    return RunTables(
        {
            "traits": [
                {"run_id": "x", "agent": agent, "bold": value} for agent, value in enumerate(bold)
            ],
            "speech": [
                {"run_id": "x", "agent": agent, "spoke": value, "rate": value / 10, "note": "n"}
                for agent, value in enumerate(spoke)
            ],
        }
    )


RUNS = (
    info(0, "control", 0),
    info(0, "gasp", 0),
    info(0, "control", 1),
    info(0, "gasp", 1, completed=False),
    info(1, "control", 0),
    info(1, "gasp", 0),
)
DESIGN = Design(("control", "gasp"), ("x",), (("1",), ("2",)), RUNS)
TABLES = {
    "control-c0-r0": run([0.1, 0.9], [2, 4]),
    "gasp-c0-r0": run([0.1, 0.9], [3, 8]),
    "control-c0-r1": run([0.5, 0.5], [1, 1]),
    "control-c1-r0": run([0.1, 0.9], [0, 0]),
    # A condition that draws its members otherwise: member 1 differs, member 2 is new.
    "gasp-c1-r0": run([0.1, 0.2, 0.3], [1, 1, 1]),
}


def test_the_members_of_every_completed_run() -> None:
    table = member_table(DESIGN, TABLES, MEMBERS, COLUMNS)
    assert table.header == (
        "run_id", "condition", "cell", "x", "repetition", "seed", "agent",
        "bold", "spoke", "rate", "note",
    )  # fmt: skip
    assert table.missing == ()
    # The failed run has no row.
    assert [row[0] for row in table.rows].count("gasp-c0-r1") == 0
    assert len(table.rows) == 2 + 2 + 2 + 2 + 3
    assert table.rows[0] == ("control-c0-r0", "control", 0, "1", 0, 10, 0, 0.1, 2, 0.2, "n")
    assert table.rows[-1][:7] == ("gasp-c1-r0", "gasp", 1, "2", 0, 10, 2)


def test_a_missing_summary_leaves_its_columns_empty() -> None:
    tables = {name: RunTables({"speech": found.table("speech")}) for name, found in TABLES.items()}
    table = member_table(DESIGN, tables, MEMBERS, COLUMNS, missing=("traits",))
    assert table.missing == ("traits",)
    assert table.rows[0] == ("control-c0-r0", "control", 0, "1", 0, 10, 0, None, 2, 0.2, "n")


def test_members_are_compared_when_their_traits_are_the_same() -> None:
    found = member_differences(DESIGN, TABLES, MEMBERS, "control")
    assert found.header == (
        "cell", "x", "condition", "baseline", "repetition", "seed", "agent",
        "baseline_run_id", "condition_run_id", "same_traits",
        "spoke_baseline", "spoke_condition", "spoke_difference",
        "rate_baseline", "rate_condition", "rate_difference",
    )  # fmt: skip
    # Pairs: cell 0 repetition 0 and cell 1 repetition 0; cell 0 repetition 1 failed.
    assert (found.pairs, found.excluded_pairs) == (2, 1)
    rows = {(row[0], row[6]): row for row in found.rows}
    assert list(rows) == [(0, 0), (0, 1), (1, 0), (1, 1), (1, 2)]
    first = rows[0, 1]
    assert first[:10] == (0, "1", "gasp", "control", 0, 10, 1, "control-c0-r0", "gasp-c0-r0", True)
    assert first[10:13] == (4, 8, 4)
    assert first[13:] == pytest.approx((0.4, 0.8, 0.4))
    # Member 0 has the same traits in cell 1; member 1 does not, and member 2 is new.
    assert rows[1, 0][9:13] == (True, 0, 1, 1)
    assert rows[1, 1][9:13] == (False, 0, 1, None)
    assert rows[1, 2][9:13] == (False, None, 1, None)
    assert found.different == 2


def test_only_the_runs_of_both_conditions_are_paired() -> None:
    runs = (info(0, "control", 0), info(0, "gasp", 1))
    design = Design(("control", "gasp"), (), ((),), runs)
    tables = {"control-c0-r0": TABLES["control-c0-r0"], "gasp-c0-r1": TABLES["gasp-c0-r0"]}
    found = member_differences(design, tables, MEMBERS, "control")
    assert (found.pairs, found.excluded_pairs, found.rows) == (0, 2, ())


def test_values_that_are_not_numbers_are_not_compared() -> None:
    tables = dict(TABLES)
    broken = run([0.1, 0.9], [3, 8]).table("speech")
    tables["gasp-c0-r0"] = RunTables(
        {
            "traits": TABLES["gasp-c0-r0"].table("traits"),
            "speech": [{**broken[0], "spoke": None}, {**broken[1], "spoke": True}],
        }
    )
    found = member_differences(DESIGN, tables, MEMBERS, "control")
    assert [row[10:13] for row in found.rows[:2]] == [(2, None, None), (4, None, None)]
