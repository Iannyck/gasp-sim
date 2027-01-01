"""Paired comparison of the conditions of an experiment (ADR-0024)."""

import math

import pytest

from gasp_sim.analysis.core import AnalysisError, Design, RunInfo, analyze
from gasp_sim.analysis.metrics import PeriodChange, PeriodMean, Ratio, RunTables
from gasp_sim.analysis.stats import logit, summarize

PART = PeriodMean("part", "Participation.", column="part", weight="updates", proportion=True)
RATE = Ratio("rate", "Rate.", "types", ("said",), ("decisions",), group="type", position="risk")


def info(cell: int, condition: str, repetition: int, completed: bool = True) -> RunInfo:
    return RunInfo(
        f"{condition}-c{cell}-r{repetition}",
        cell,
        condition,
        repetition,
        repetition + 1,
        completed,
        5 if completed else None,
    )


def tables(first: float, second: float, types: dict[str, tuple[int, int]]) -> RunTables:
    """Two windows of 6 ticks (30 minutes), one update each; types: said, decisions."""
    return RunTables(
        {
            "windows": [
                {"window": 0, "start_tick": 0, "part": first, "updates": 1},
                {"window": 1, "start_tick": 6, "part": second, "updates": 1},
            ],
            "run": [{"part": (first + second) / 2}],
            "types": [
                {"type": name, "said": said, "decisions": decisions, "risk": float(len(name))}
                for name, (said, decisions) in types.items()
            ],
        }
    )


RUNS = (
    info(0, "control", 0),
    info(0, "gasp", 0),
    info(0, "control", 1),
    info(0, "gasp", 1),
    info(0, "control", 2),
    info(0, "gasp", 2, completed=False),
    info(1, "control", 0),
    info(1, "gasp", 0),
)
DESIGN = Design(("control", "gasp"), ("x",), (("1",), ("2",)), RUNS)
TABLES = {
    "control-c0-r0": tables(0.2, 0.4, {"a": (1, 4)}),
    "gasp-c0-r0": tables(0.4, 0.6, {"a": (2, 4)}),
    "control-c0-r1": tables(0.1, 0.3, {"a": (0, 4)}),
    "gasp-c0-r1": tables(0.3, 0.7, {"a": (4, 4)}),
    "control-c0-r2": tables(0.5, 0.5, {"a": (1, 2)}),
    "control-c1-r0": tables(0.0, 0.0, {"a": (1, 2), "bb": (0, 0)}),
    "gasp-c1-r0": tables(0.2, 0.2, {"a": (1, 2), "bb": (1, 1)}),
}


def test_values_means_and_paired_differences() -> None:
    result = analyze(DESIGN, TABLES, [PART, RATE])
    assert result.baseline == "control"
    assert result.warmup_hours == 0
    assert [(item.name, item.proportion, item.warmup_excluded) for item in result.metrics] == [
        ("part", True, False),
        ("rate", True, False),
    ]
    assert (result.metrics[1].group, result.metrics[1].position) == ("type", "risk")
    # Failed runs have no values.
    assert {row.run.run_id for row in result.run_values} == set(TABLES)
    control = next(
        row
        for row in result.means
        if (row.cell, row.condition, row.metric) == (0, "control", "part")
    )
    assert (control.values.count, control.missing) == (3, 0)
    assert control.values.mean == pytest.approx((0.3 + 0.2 + 0.5) / 3)
    gasp = next(
        row for row in result.means if (row.cell, row.condition, row.metric) == (0, "gasp", "part")
    )
    assert (gasp.values.count, gasp.missing) == (2, 1)
    paired = next(row for row in result.paired if (row.cell, row.metric) == (0, "part"))
    assert (paired.condition, paired.baseline, paired.excluded) == ("gasp", "control", 1)
    expected = summarize([0.5 - 0.3, 0.5 - 0.2])
    assert paired.difference.count == 2
    assert paired.difference.mean == pytest.approx(expected.mean)
    assert paired.difference.low == pytest.approx(expected.low)
    assert paired.baseline_mean == pytest.approx(0.25)
    assert paired.condition_mean == pytest.approx(0.5)
    assert paired.logodds is not None
    assert paired.logodds.mean == pytest.approx(
        ((logit(0.5) or 0) - (logit(0.3) or 0) + (logit(0.5) or 0) - (logit(0.2) or 0)) / 2
    )
    assert paired.logodds_excluded == 0


def test_log_odds_leave_out_values_of_0_and_1() -> None:
    result = analyze(DESIGN, TABLES, [RATE])
    # Cell 0, type a: control 1/4 and 0/4, GASP 2/4 and 4/4: both pairs have a 0 or a 1
    # in the second repetition.
    row = next(row for row in result.paired if (row.cell, row.group) == (0, "a"))
    assert row.difference.count == 2
    assert row.logodds is not None
    assert (row.logodds.count, row.logodds_excluded) == (1, 1)
    assert row.logodds.mean == pytest.approx(logit(0.5) - logit(0.25))


def test_groups_are_those_seen_in_each_cell() -> None:
    result = analyze(DESIGN, TABLES, [RATE])
    groups = {(row.cell, row.group) for row in result.paired}
    assert groups == {(0, "a"), (1, "a"), (1, "bb")}
    # bb has no decision in the control run: no value, no pair.
    row = next(row for row in result.paired if (row.cell, row.group) == (1, "bb"))
    assert (row.difference.count, row.excluded) == (0, 1)
    assert row.baseline_mean is None
    assert result.positions == {"rate": {"a": 1.0, "bb": 2.0}}


def test_a_metric_that_is_not_a_proportion_has_no_log_odds() -> None:
    metric = PeriodMean("part", "", column="part", weight="updates")
    result = analyze(DESIGN, TABLES, [metric])
    assert all(row.logodds is None for row in result.paired)


def test_the_baseline_can_be_chosen() -> None:
    result = analyze(DESIGN, TABLES, [PART], baseline="gasp")
    assert {row.condition for row in result.paired} == {"control"}
    row = next(row for row in result.paired if row.cell == 0)
    assert row.difference.mean == pytest.approx(-0.25)


def test_a_warmup_is_excluded_by_metrics_per_window() -> None:
    result = analyze(DESIGN, TABLES, [PART, RATE], warmup_hours=0.5)
    assert [item.warmup_excluded for item in result.metrics] == [True, False]
    control = next(
        row
        for row in result.means
        if (row.cell, row.condition, row.metric) == (0, "control", "part")
    )
    assert control.values.mean == pytest.approx((0.4 + 0.3 + 0.5) / 3)
    starts = {(row.window, row.start_hours, row.in_warmup) for row in result.curves}
    assert starts == {(0, 0.0, True), (1, 0.5, False)}


def test_curves_and_their_differences() -> None:
    result = analyze(DESIGN, TABLES, [PART, RATE])
    assert {row.metric for row in result.curves} == {"part"}
    baseline = [row for row in result.curves if (row.cell, row.condition) == (0, "control")]
    assert [row.values.mean for row in baseline] == pytest.approx([0.8 / 3, 1.2 / 3])
    assert all(row.difference is None for row in baseline)
    gasp = [row for row in result.curves if (row.cell, row.condition) == (0, "gasp")]
    assert [row.values.count for row in gasp] == [2, 2]
    first = gasp[0].difference
    assert first is not None
    assert first.mean == pytest.approx(0.2)


def test_a_window_missing_in_a_run_is_left_out() -> None:
    runs = (info(0, "control", 0), info(0, "gasp", 0))
    found = {
        "control-c0-r0": tables(0.2, 0.4, {}),
        "gasp-c0-r0": RunTables(
            {
                "windows": [{"window": 0, "start_tick": 0, "part": 0.4, "updates": 1}],
                "run": [{"part": 0.4}],
            }
        ),
    }
    result = analyze(Design(("control", "gasp"), (), ((),), runs), found, [PART])
    gasp = [row for row in result.curves if row.condition == "gasp"]
    assert [row.window for row in gasp] == [0]
    control = [row for row in result.curves if row.condition == "control"]
    assert [row.window for row in control] == [0, 1]


@pytest.mark.parametrize(
    ("design", "settings", "message"),
    [
        (DESIGN, {"baseline": "other"}, "the baseline 'other' is not a condition"),
        (Design((), (), ((),), ()), {}, "the experiment has no condition"),
        (DESIGN, {"warmup_hours": -1.0}, "at least 0 hours, got -1"),
        (DESIGN, {"warmup_hours": 0.1}, r"not a whole number of ticks of 5 minutes"),
        (DESIGN, {"decline_start_hours": 0.0}, "longer than 0 hours, got 0"),
        (DESIGN, {"reference_cell": 2}, "the reference cell 2 is not a cell of the grid"),
        (
            DESIGN,
            {"warmup_hours": 0.25},
            r"the warm-up \(0.25 h\) does not end where a time window starts: the time "
            r"windows of run control-c0-r0 start at 0, 0.5 h \(recording.window_hours",
        ),
    ],
)
def test_settings_that_cannot_be_used(design: Design, settings: dict, message: str) -> None:
    with pytest.raises(AnalysisError, match=message):
        analyze(design, TABLES, [PART], **settings)


def test_the_summaries_of_every_completed_run_are_needed() -> None:
    found = dict(TABLES)
    del found["gasp-c1-r0"]
    with pytest.raises(AnalysisError, match="the summaries of run gasp-c1-r0 are missing"):
        analyze(DESIGN, found, [PART])


def test_the_runs_can_be_read_one_at_a_time() -> None:
    # An iterator over the runs, in another order and with a run that is not in the plan,
    # gives the same analysis as a mapping that holds them all (ADR-0029).
    metrics = [PART, RATE]
    settings: dict = {"across_cells": ["part"], "reference_cell": 0}
    expected = analyze(DESIGN, TABLES, metrics, **settings)
    pairs = [("other", tables(1.0, 1.0, {"z": (1, 1)})), *reversed(TABLES.items())]
    assert analyze(DESIGN, iter(pairs), metrics, **settings) == expected
    with pytest.raises(AnalysisError, match="the summaries of run control-c0-r0 are missing"):
        analyze(DESIGN, iter(pairs[:-1]), metrics)


def test_a_window_without_value_stays_empty_in_a_curve() -> None:
    runs = (info(0, "control", 0), info(0, "control", 1))
    found = {run.run_id: tables(0.2, 0.4, {}) for run in runs}
    found["control-c0-r1"].table("windows")[1]["part"] = None
    design = Design(("control",), (), ((),), runs)
    curves = analyze(design, found, [PART]).curves
    assert [(row.window, row.values.count, row.values.mean) for row in curves] == [
        (0, 2, 0.2),
        (1, 1, 0.4),
    ]


def test_errors_of_curves_name_the_run() -> None:
    found = dict(TABLES)
    broken = TABLES["gasp-c1-r0"].table("windows")[0] | {"start_tick": None}
    found["gasp-c1-r0"] = RunTables({**TABLES["gasp-c1-r0"].rows, "windows": [broken]})
    with pytest.raises(AnalysisError, match=r"metric 'part', run gasp-c1-r0: .*is empty"):
        analyze(DESIGN, found, [PART])


def test_nothing_is_infinite() -> None:
    result = analyze(DESIGN, TABLES, [PART, RATE])
    for row in result.paired:
        for value in (row.difference.mean, row.difference.low, row.difference.high):
            assert value is None or math.isfinite(value)


def test_the_starts_of_many_windows_are_shortened() -> None:
    windows = [
        {"window": index, "start_tick": 6 * index, "part": 0.1, "updates": 1} for index in range(7)
    ]
    found = {"control-c0-r0": RunTables({"windows": windows, "run": [{"part": 0.1}]})}
    design = Design(("control",), (), ((),), (info(0, "control", 0),))
    with pytest.raises(AnalysisError, match=r"start at 0, 0.5, 1, 1.5, 2, \.\.\. h"):
        analyze(design, found, [PART], warmup_hours=0.25)


def test_a_run_without_time_window_cannot_exclude_a_warmup() -> None:
    found = {"control-c0-r0": RunTables({"windows": [], "run": [{"part": 0.1}]})}
    design = Design(("control",), (), ((),), (info(0, "control", 0),))
    with pytest.raises(AnalysisError, match="run control-c0-r0 has no time window"):
        analyze(design, found, [PART], warmup_hours=0.5)


def test_errors_of_values_name_the_metric_and_the_run() -> None:
    found = {"control-c0-r0": RunTables({"run": []})}
    design = Design(("control",), (), ((),), (info(0, "control", 0),))
    with pytest.raises(AnalysisError, match=r"metric 'part', run control-c0-r0: .*0 rows"):
        analyze(design, found, [PART])


DECLINE = PeriodChange("decline", "Decline.", column="part", weight="updates")


def test_cells_are_compared_with_the_reference_cell() -> None:
    result = analyze(DESIGN, TABLES, [PART], across_cells=["part"], reference_cell=0)
    assert result.reference_cell == 0
    rows = {(row.condition, row.comparison): row for row in result.cell_differences}
    assert list(rows) == [("control", "level"), ("gasp", "level"), ("gasp", "gain")]
    assert {(row.cell, row.reference_cell, row.metric) for row in rows.values()} == {(1, 0, "part")}
    # Cell 1 has repetition 0 only; repetition 2 of gasp failed in cell 0.
    control = rows["control", "level"]
    assert (control.baseline, control.excluded, control.difference.count) == (None, 2, 1)
    assert (control.reference_mean, control.cell_mean) == pytest.approx((0.3, 0.0))
    assert control.difference.mean == pytest.approx(-0.3)
    assert rows["gasp", "level"].difference.mean == pytest.approx(0.2 - 0.5)
    gain = rows["gasp", "gain"]
    assert (gain.baseline, gain.excluded) == ("control", 2)
    # Gain of gasp over control: 0.5 - 0.3 in cell 0, 0.2 - 0.0 in cell 1.
    assert (gain.reference_mean, gain.cell_mean) == pytest.approx((0.2, 0.2))
    assert gain.difference.mean == pytest.approx(0.0)
    other = analyze(DESIGN, TABLES, [PART], across_cells=["part"], reference_cell=1)
    assert {row.cell for row in other.cell_differences} == {0}
    assert analyze(DESIGN, TABLES, [PART], across_cells=["part"]).cell_differences == ()


def test_the_gain_of_a_cell_pairs_four_runs_by_repetition() -> None:
    runs = tuple(
        info(cell, condition, repetition)
        for cell in (0, 1)
        for repetition in (0, 1)
        for condition in ("control", "gasp")
    )
    values = {(0, "control"): (0.3, 0.2), (0, "gasp"): (0.4, 0.4), (1, "control"): (0.1, 0.3)}
    values[1, "gasp"] = (0.5, 0.4)
    found = {
        run.run_id: tables(*(values[run.cell, run.condition][run.repetition],) * 2, {})
        for run in runs
    }
    design = Design(("control", "gasp"), ("x",), (("1",), ("2",)), runs)
    result = analyze(design, found, [PART], across_cells=["part"], reference_cell=0)
    gain = next(row for row in result.cell_differences if row.comparison == "gain")
    # Gains: 0.1 and 0.2 in cell 0, 0.4 and 0.1 in cell 1.
    assert gain.difference.count == 2
    assert gain.difference.mean == pytest.approx(((0.4 - 0.1) + (0.1 - 0.2)) / 2)


def test_the_start_period_of_the_decline() -> None:
    default = analyze(DESIGN, TABLES, [DECLINE])
    one_window = analyze(DESIGN, TABLES, [DECLINE], decline_start_hours=0.5)
    assert one_window.decline_start_hours == 0.5
    assert [row.value for row in one_window.run_values] == [row.value for row in default.run_values]
    with pytest.raises(
        AnalysisError,
        match=r"the start period of the decline \(1 h after the warm-up\) does not end where a "
        r"time window starts: after the warm-up, the time windows of run control-c0-r0 start "
        r"at 0.5 h",
    ):
        analyze(DESIGN, TABLES, [DECLINE], decline_start_hours=1.0)
    with pytest.raises(AnalysisError, match=r"start period of the decline \(0.1 h\) is not a"):
        analyze(DESIGN, TABLES, [DECLINE], decline_start_hours=0.1)
    # Other metrics ignore it.
    assert analyze(DESIGN, TABLES, [PART], decline_start_hours=1.0).run_values


def test_the_start_times_of_many_windows_are_shortened() -> None:
    windows = [
        {"window": index, "start_tick": 6 * index, "part": 0.1, "updates": 1} for index in range(9)
    ]
    found = {"control-c0-r0": RunTables({"windows": windows, "run": [{"part": 0.1}]})}
    design = Design(("control",), (), ((),), (info(0, "control", 0),))
    with pytest.raises(AnalysisError, match=r"start at 0.5, 1, 1.5, 2, 2.5, \.\.\. h"):
        analyze(design, found, [DECLINE], decline_start_hours=0.75)


def test_rows_of_cells_without_pair_say_why() -> None:
    # Cell 0 has repetition 1 only, cell 1 repetition 0 only: values, but never together.
    runs = (info(0, "control", 1), info(1, "control", 0))
    found = {run.run_id: tables(0.3, 0.3, {}) for run in runs}
    design = Design(("control",), ("x",), (("1",), ("2",)), runs)
    result = analyze(design, found, [PART], across_cells=["part"], reference_cell=0)
    assert [row.reason for row in result.cell_differences] == ["no repetition with every value"]
    full = analyze(DESIGN, TABLES, [PART], across_cells=["part"], reference_cell=0)
    assert {row.reason for row in full.cell_differences} == {""}
