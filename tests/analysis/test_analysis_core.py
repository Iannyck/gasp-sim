"""Paired comparison of the conditions of an experiment (ADR-0024)."""

import math

import pytest

from gasp_sim.analysis.core import AnalysisError, Design, RunInfo, analyze
from gasp_sim.analysis.metrics import PeriodMean, Ratio, RunTables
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
