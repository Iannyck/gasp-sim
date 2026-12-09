"""Statistics of the analysis: Student intervals, log-odds, Gini (ADR-0024)."""

import math

import pytest

from gasp_sim.analysis.stats import MeanSummary, gini, logit, summarize, t_quantile


@pytest.mark.parametrize(
    ("degrees", "expected"),
    # Two-sided 95 % quantiles, as printed in tables of Student's distribution.
    [(1, 12.7062), (3, 3.1824), (9, 2.2622), (99, 1.9842)],
)
def test_student_quantiles_are_those_of_the_tables(degrees: int, expected: float) -> None:
    assert t_quantile(degrees) == pytest.approx(expected, abs=5e-5)


def test_a_wider_confidence_gives_a_larger_quantile() -> None:
    assert t_quantile(9, 0.99) > t_quantile(9)


def test_student_needs_a_degree_of_freedom() -> None:
    with pytest.raises(ValueError, match="at least 1 degree of freedom, got 0"):
        t_quantile(0)


def test_summary_of_a_sample() -> None:
    summary = summarize([1.0, 2.0, 3.0, 4.0])
    sd = math.sqrt(5 / 3)
    half = t_quantile(3) * sd / 2
    assert summary.count == 4
    assert summary.mean == 2.5
    assert summary.sd == pytest.approx(sd)
    assert summary.low == pytest.approx(2.5 - half)
    assert summary.high == pytest.approx(2.5 + half)
    assert summary.positive_share == 1.0


def test_summary_of_small_samples() -> None:
    assert summarize([]) == MeanSummary(0, None, None, None, None, None)
    assert summarize([-0.5]) == MeanSummary(1, -0.5, None, None, None, 0.0)
    # Equal values: no dispersion, an interval reduced to the mean; 0 is not above 0.
    assert summarize([0.0, 0.0]) == MeanSummary(2, 0.0, 0.0, 0.0, 0.0, 0.0)


def test_log_odds() -> None:
    assert logit(0.5) == 0.0
    assert logit(0.25) == pytest.approx(-math.log(3))
    assert logit(0.0) is None
    assert logit(1.0) is None


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([1.0, 1.0, 1.0], 0.0),
        ([1.0, 0.0, 0.0, 0.0], 0.75),  # one member holds everything: (n - 1) / n
        ([1.0, 3.0], 0.25),
        ([0.0, 0.0], None),
        ([], None),
    ],
)
def test_gini(values: list[float], expected: float | None) -> None:
    assert gini(values) == expected
