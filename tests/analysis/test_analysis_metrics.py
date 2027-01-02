"""Metrics of the analysis: values of one run from its summaries (ADR-0024)."""

from typing import Any

import pytest

from gasp_sim.analysis.metrics import (
    SINGLE,
    CurveMetric,
    Gini,
    MetricError,
    PeriodBoundaryError,
    PeriodChange,
    PeriodMean,
    PositionedMetric,
    Ratio,
    RowMean,
    RunTables,
    RunValue,
    WarmupError,
    WeightedMean,
)


def window(index: int, start: int, value: float | None, updates: int, **extra: Any) -> dict:
    return {"window": index, "start_tick": start, "part": value, "updates": updates, **extra}


RUN = RunTables(
    {
        "windows": [
            window(0, 0, 0.2, 2, messages=1.0),
            window(1, 6, 0.5, 4, messages=2.0),
            window(2, 12, None, 0, messages=0.0),
            window(3, 18, 0.8, 2, messages=None),
        ],
        "run": [{"part": 0.5, "messages": 3.0}],
        "types": [
            {"type": "a", "risk": 1.0, "said": 2, "kept": 6, "lost": 2},
            {"type": "b", "risk": 0.0, "said": 6, "kept": 2, "lost": None},
            {"type": "c", "risk": None, "said": 0, "kept": 0, "lost": 0},
        ],
        "members": [{"spoke": 4}, {"spoke": 0}, {"spoke": None}],
    }
)

PART = PeriodMean("part", "Participation.", column="part", weight="updates", proportion=True)
MESSAGES = PeriodMean("messages", "Messages.", column="messages", weight=None)


def test_a_period_mean_without_warmup_is_the_value_of_the_whole_run() -> None:
    assert PART.values(RUN, 0) == {SINGLE: 0.5}
    assert MESSAGES.values(RUN, 0) == {SINGLE: 3.0}
    assert PART.summaries == ("windows", "run")
    assert PART.per_window and PART.proportion


def test_a_period_mean_with_warmup_weights_the_windows() -> None:
    # Windows from tick 6: (0.5 x 4 + 0.8 x 2) / 6; the empty window has no weight.
    assert PART.values(RUN, 6)[SINGLE] == pytest.approx((0.5 * 4 + 0.8 * 2) / 6)
    # Without weight, windows are added up; an empty cell counts 0.
    assert MESSAGES.values(RUN, 6) == {SINGLE: 2.0}
    # Only the empty window and one with no weight left: no value.
    assert PeriodMean("p", "", column="part", weight="updates").values(
        RunTables({"windows": [window(0, 0, None, 0), window(1, 6, 0.3, 0)]}), 6
    ) == {SINGLE: None}


def test_a_period_mean_without_window_after_the_warmup_has_no_value() -> None:
    tables = RunTables({"windows": [window(0, 0, 0.1, 1, messages=1.0)]})
    with pytest.raises(MetricError, match="does not end where a time window"):
        MESSAGES.values(tables, 3)


def test_a_warmup_must_end_where_a_window_starts() -> None:
    with pytest.raises(
        WarmupError, match=r"\(4 ticks\) does not end .*\(ticks 0, 6, 12, 18\)"
    ) as error:
        PART.values(RUN, 4)
    assert error.value.starts == (0, 6, 12, 18)
    many = RunTables({"windows": [window(index, 6 * index, 0.1, 1) for index in range(7)]})
    with pytest.raises(WarmupError, match=r"\(ticks 0, 6, 12, 18, 24, \.\.\.\)"):
        PART.values(many, 4)


def test_old_summaries_are_reported_before_a_misaligned_warmup() -> None:
    windows = [
        {"window": 0, "start_tick": 0, "part": 0.5},
        {"window": 1, "start_tick": 96, "part": 0.4},
    ]
    with pytest.raises(MetricError, match="earlier version of gasp-sim"):
        PART.values(RunTables({"windows": windows}), 18)


def test_a_warmup_needs_the_weights_of_the_windows() -> None:
    windows = [
        {"window": 0, "start_tick": 0, "part": 0.5},
        {"window": 1, "start_tick": 6, "part": 0.4},
    ]
    with pytest.raises(MetricError, match=r"no column 'updates'.*earlier version"):
        PART.values(RunTables({"windows": windows}), 6)


def test_the_summary_of_the_run_must_have_one_row() -> None:
    with pytest.raises(MetricError, match="summary 'run': 0 rows, expected 1"):
        PART.values(RunTables({}), 0)


def test_the_curve_gives_every_window() -> None:
    assert isinstance(PART, CurveMetric)
    assert PART.curve(RUN) == [(0, 0, 0.2), (1, 6, 0.5), (2, 12, None), (3, 18, 0.8)]


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ({"start_tick": 0, "part": "x"}, "column 'part' holds 'x', not a number"),
        ({"start_tick": 0, "part": True}, "column 'part' holds True, not a number"),
        ({"part": 0.1}, "no column 'start_tick'"),
        ({"start_tick": None, "part": 0.1, "window": 0}, "column 'start_tick' is empty"),
    ],
)
def test_bad_cells_are_reported(row: dict, message: str) -> None:
    with pytest.raises(MetricError, match=message):
        PART.curve(RunTables({"windows": [{"window": 0, **row}]}))


def test_a_run_value() -> None:
    metric = RunValue("messages", "Messages.", "run", "messages")
    assert metric.values(RUN, 99) == {SINGLE: 3.0}
    assert metric.summaries == ("run",)
    assert not metric.per_window and not metric.proportion
    with pytest.raises(MetricError, match="summary 'run': 2 rows, expected 1"):
        metric.values(RunTables({"run": [{}, {}]}), 0)


def test_a_ratio_per_group() -> None:
    metric = Ratio(
        "rate", "Rate.", "types", ("said",), ("said", "kept"), group="type", position="risk"
    )
    assert metric.values(RUN, 0) == {"a": 0.25, "b": 0.75, "c": None}
    assert metric.summaries == ("types",)
    assert metric.proportion and not metric.per_window
    assert isinstance(metric, PositionedMetric)
    # A group without position (empty cell) is left out.
    assert metric.positions(RUN) == {"a": 1.0, "b": 0.0}


def test_a_ratio_of_the_whole_run() -> None:
    metric = Ratio("silence", "Silence.", "types", ("kept", "lost"), ("said", "kept", "lost"))
    assert metric.values(RUN, 0) == {SINGLE: 10 / 18}
    assert metric.positions(RUN) == {}


def test_a_ratio_needs_its_group_column() -> None:
    metric = Ratio("rate", "Rate.", "types", ("said",), ("kept",), group="missing")
    with pytest.raises(MetricError, match="no column 'missing'"):
        metric.values(RUN, 0)
    with pytest.raises(MetricError, match="no column 'missing'"):
        Ratio("r", "", "types", ("said",), ("kept",), group="missing", position="risk").positions(
            RUN
        )


def test_a_group_with_an_empty_name() -> None:
    metric = Ratio("rate", "Rate.", "t", ("n",), ("d",), group="g")
    assert metric.values(RunTables({"t": [{"g": None, "n": 1, "d": 2}]}), 0) == {"": 0.5}


def test_an_optional_column_counts_as_0_when_it_was_not_recorded() -> None:
    row = {"a": 1, "b": 3}
    metric = Ratio("r", "", "t", ("a", "new"), ("b", "new"), optional=("new",))
    assert metric.values(RunTables({"t": [row]}), 0) == {SINGLE: pytest.approx(1 / 3)}
    assert metric.values(RunTables({"t": [{**row, "new": 1}]}), 0) == {SINGLE: 0.5}
    with pytest.raises(MetricError, match="no column 'new'"):
        Ratio("r", "", "t", ("a", "new"), ("b",)).values(RunTables({"t": [row]}), 0)


def test_the_mean_of_the_rows() -> None:
    metric = RowMean("mean", "Mean.", "members", "spoke")
    # Values 4 and 0 (the empty cell is left out).
    assert metric.values(RUN, 0) == {SINGLE: 2.0}
    assert metric.values(RunTables({}), 0) == {SINGLE: None}
    assert metric.summaries == ("members",)
    assert not metric.proportion and not metric.per_window


def test_a_weighted_mean() -> None:
    metric = WeightedMean("risk", "Risk.", "types", value="risk", weight="said")
    # (1.0 x 2 + 0.0 x 6) / 8; type c has no value and no weight.
    assert metric.values(RUN, 0) == {SINGLE: 0.25}
    assert metric.summaries == ("types",)
    assert metric.values(RunTables({"types": [{"risk": 1.0, "said": 0}]}), 0) == {SINGLE: None}


def test_a_gini_coefficient() -> None:
    metric = Gini("gini", "Inequality.", "members", "spoke")
    # Values 4 and 0 (the empty cell is left out): 0.5.
    assert metric.values(RUN, 0) == {SINGLE: 0.5}
    assert metric.summaries == ("members",)
    assert not metric.proportion and not metric.per_window


def test_a_missing_summary_has_no_rows() -> None:
    assert RunTables({}).table("anything") == ()


# ------------------------------------------------------------------ period change (ADR-0025)


def ten_windows(values: list[float | None], updates: int = 2) -> RunTables:
    return RunTables(
        {
            "windows": [
                window(index, 6 * index, value, updates) for index, value in enumerate(values)
            ]
        }
    )


DECLINE = PeriodChange("decline", "Decline.", column="part", weight="updates")


def test_a_period_change_compares_the_first_window_with_the_last_fifth() -> None:
    run = ten_windows([0.4, 0.35, 0.3, 0.3, 0.3, 0.3, 0.3, 0.3, 0.2, 0.3])
    # 0.4 minus the mean of the last two windows (a fifth of ten).
    assert DECLINE.values(run, 0)[SINGLE] == pytest.approx(0.4 - 0.25)
    assert DECLINE.summaries == ("windows",)
    assert DECLINE.per_window and not DECLINE.proportion
    assert not isinstance(DECLINE, CurveMetric)


def test_a_period_change_starts_after_the_warmup_and_weights_the_windows() -> None:
    rows = [window(index, 6 * index, 0.1 * index, index + 1) for index in range(6)]
    run = RunTables({"windows": rows})
    # Windows 1 to 5 are kept; the start is window 1 (0.1), the end window 5 (0.5).
    assert DECLINE.values(run, 6)[SINGLE] == pytest.approx(0.1 - 0.5)
    longer = PeriodChange(
        "d", "D.", column="part", weight="updates", early_windows=2, late_share=0.5
    )
    # Start: windows 0 and 1, weights 1 and 2; end: windows 3 to 5, weights 4 to 6.
    early = (0.0 * 1 + 0.1 * 2) / 3
    late = (0.3 * 4 + 0.4 * 5 + 0.5 * 6) / 15
    assert longer.values(run, 0)[SINGLE] == pytest.approx(early - late)
    plain = PeriodChange("p", "P.", column="part", weight=None)
    # Without weights: window 0 against the plain mean of windows 4 and 5.
    assert plain.values(run, 0)[SINGLE] == pytest.approx(0.0 - 0.45)


def test_a_period_change_without_enough_windows_has_no_value() -> None:
    assert DECLINE.values(ten_windows([0.4]), 0) == {SINGLE: None}
    assert DECLINE.values(ten_windows([None, 0.3, 0.2], updates=2), 0) == {SINGLE: None}
    assert DECLINE.values(ten_windows([0.4, 0.3, 0.2], updates=0), 0) == {SINGLE: None}


def test_a_period_change_checks_its_summaries_and_settings() -> None:
    with pytest.raises(WarmupError, match="does not end where a time window"):
        DECLINE.values(ten_windows([0.4, 0.3, 0.2]), 5)
    old = RunTables({"windows": [{"window": 0, "start_tick": 0, "part": 0.3}]})
    with pytest.raises(MetricError, match="no column 'updates'"):
        DECLINE.values(old, 0)
    with pytest.raises(ValueError, match="early_windows must be at least 1"):
        PeriodChange("d", "D.", column="part", weight=None, early_windows=0)
    with pytest.raises(ValueError, match="late_share must be between 0 and 1"):
        PeriodChange("d", "D.", column="part", weight=None, late_share=1.0)


def test_a_period_change_with_a_start_period_given_in_ticks() -> None:
    run = ten_windows([0.4, 0.2, 0.3, 0.3, 0.3, 0.3, 0.3, 0.3, 0.2, 0.3])
    # Two windows of 6 ticks at the start (0.4 and 0.2), against the last fifth.
    longer = PeriodChange("d", "D.", column="part", weight="updates", start_ticks=12)
    assert longer.values(run, 0)[SINGLE] == pytest.approx(0.3 - 0.25)
    # After a warm-up of one window, the start is windows 1 and 2.
    assert longer.values(run, 6)[SINGLE] == pytest.approx(0.25 - 0.25)
    # The start period replaces early_windows.
    same = PeriodChange("d", "D.", column="part", weight="updates", early_windows=5, start_ticks=6)
    assert same.values(run, 0) == DECLINE.values(run, 0)


def test_a_start_period_must_end_where_a_window_starts() -> None:
    longer = PeriodChange("d", "D.", column="part", weight="updates", start_ticks=9)
    with pytest.raises(PeriodBoundaryError, match=r"\(9 ticks after the warm-up\)") as caught:
        longer.values(ten_windows([0.4, 0.3, 0.2]), 6)
    # The windows kept after the warm-up.
    assert caught.value.starts == (6, 12)
    with pytest.raises(PeriodBoundaryError):
        # The start period would cover the whole run.
        PeriodChange("d", "D.", column="part", weight=None, start_ticks=18).values(
            ten_windows([0.4, 0.3, 0.2]), 0
        )
    with pytest.raises(ValueError, match="start_ticks must be at least 1"):
        PeriodChange("d", "D.", column="part", weight=None, start_ticks=0)


def test_a_start_period_too_long_for_the_end_period_gives_no_value() -> None:
    run = ten_windows([0.1 * index for index in range(10)])
    # Eight windows at the start and the last two at the end: they fit.
    fits = PeriodChange("d", "D.", column="part", weight="updates", start_ticks=48)
    assert fits.values(run, 0)[SINGLE] == pytest.approx(0.35 - 0.85)
    # Nine windows at the start leave one for the end, which needs two.
    longer = PeriodChange("d", "D.", column="part", weight="updates", start_ticks=54)
    assert longer.values(run, 0) == {SINGLE: None}


def test_a_ratio_with_an_empty_cell_can_have_no_value() -> None:
    # The alerts of a proxy are empty in a condition without proxy (ADR-0027).
    run = RunTables({"run": [{"alerts": None, "consultations": 10}]})
    assert Ratio("x", "", "run", ("alerts",), ("consultations",)).values(run, 0) == {SINGLE: 0.0}
    metric = Ratio("x", "", "run", ("alerts",), ("consultations",), empty="no_value")
    assert metric.values(run, 0) == {SINGLE: None}
    full = RunTables({"run": [{"alerts": 4, "consultations": 10}]})
    assert metric.values(full, 0) == {SINGLE: 0.4}
    grouped = Ratio("x", "", "t", ("n",), ("d",), group="g", empty="no_value")
    rows = [{"g": "a", "n": None, "d": 2}, {"g": "a", "n": 1, "d": 2}, {"g": "b", "n": 1, "d": 4}]
    assert grouped.values(RunTables({"t": rows}), 0) == {"a": None, "b": 0.25}
