"""The gain of each team related to its composition (ADR-0028)."""

import math

import numpy as np
import pytest
from scipy.special import ndtri, stdtrit

from gasp_sim.analysis.composition import (
    compose,
    correlation,
    describe_teams,
    descriptor_names,
    fit,
)
from gasp_sim.analysis.core import AnalysisError, Design, RunInfo, analyze
from gasp_sim.analysis.groups import member_data
from gasp_sim.analysis.members import MemberSummaries
from gasp_sim.analysis.metrics import RunTables, RunValue
from gasp_sim.analysis.settings import CompositionSettings, descriptor_parts

MEMBERS = MemberSummaries(traits="traits", results=())


def test_descriptors_are_named_by_column_then_statistic() -> None:
    assert descriptor_names(["a", "b_c"])[:7] == (
        "a_mean",
        "a_sd",
        "a_min",
        "a_max",
        "a_above_mean",
        "a_below_mean",
        "b_c_mean",
    )
    traits = ("psychological_safety", "neuroticism")
    assert descriptor_parts("psychological_safety_above_mean", traits) == (
        "psychological_safety",
        "above_mean",
    )
    assert descriptor_parts("neuroticism_mean", traits) == ("neuroticism", "mean")
    assert descriptor_parts("extraversion_mean", traits) is None
    assert descriptor_parts("neuroticism_median", traits) is None


# ---------------------------------------------------------------------- least squares


def data(n: int = 60, seed: int = 3) -> tuple[np.ndarray, np.ndarray]:
    generator = np.random.default_rng(seed)
    x = generator.normal(size=(n, 2)) * [1.0, 3.0] + [0.5, -1.0]
    # Unequal variances, so that HC3 differs from the usual standard errors.
    y = 0.2 + 1.5 * x[:, 0] - 0.4 * x[:, 1] + generator.normal(size=n) * (1 + np.abs(x[:, 0]))
    return x, y


def test_coefficients_are_those_of_least_squares() -> None:
    x, y = data()
    fitted = fit(x, y, ["a", "b"])
    design = np.column_stack([np.ones(len(y)), x])
    expected, *_ = np.linalg.lstsq(design, y, rcond=None)
    assert fitted.status == "ok"
    assert fitted.coefficients == pytest.approx(expected, rel=1e-12)
    assert fitted.degrees_of_freedom == len(y) - 3
    residuals = y - design @ expected
    assert fitted.r_squared == pytest.approx(
        1 - np.sum(residuals**2) / np.sum((y - y.mean()) ** 2), rel=1e-12
    )


def test_standard_errors_are_hc3() -> None:
    x, y = data()
    fitted = fit(x, y, ["a", "b"])
    # HC3 written another way: the sum, team by team, of outer products.
    design = np.column_stack([np.ones(len(y)), x])
    inverse = np.linalg.inv(design.T @ design)
    beta = inverse @ design.T @ y
    meat = np.zeros((3, 3))
    for row, value in zip(design, y, strict=True):
        leverage = row @ inverse @ row
        meat += np.outer(row, row) * ((value - row @ beta) / (1 - leverage)) ** 2
    expected = np.sqrt(np.diag(inverse @ meat @ inverse))
    assert fitted.standard_errors == pytest.approx(expected, rel=1e-10)
    # They are not the usual standard errors, which assume equal variances.
    usual = np.sqrt(np.diag(inverse) * np.sum((y - design @ beta) ** 2) / (len(y) - 3))
    assert not np.allclose(expected, usual, rtol=0.05)


def test_terms_give_intervals_and_coefficients_per_standard_deviation() -> None:
    x, y = data()
    fitted = fit(x, y, ["a", "b"])
    terms = dict(fitted.terms())
    quantile = float(stdtrit(len(y) - 3, 0.975))
    coefficient, error, low, high, per_sd, per_sd_low, per_sd_high, vif = terms["b"]
    assert coefficient is not None and error is not None
    assert (low, high) == (
        pytest.approx(coefficient - quantile * error),
        pytest.approx(coefficient + quantile * error),
    )
    sd = float(np.std(x[:, 1], ddof=1))
    assert (per_sd, per_sd_low, per_sd_high) == (
        pytest.approx(coefficient * sd),
        pytest.approx((coefficient - quantile * error) * sd),
        pytest.approx((coefficient + quantile * error) * sd),
    )
    assert vif == pytest.approx(1 / (1 - np.corrcoef(x[:, 0], x[:, 1])[0, 1] ** 2))
    intercept = terms["intercept"]
    assert intercept[4:] == (None, None, None, None)
    assert list(terms) == ["intercept", "a", "b"]


def test_inflation_factors_and_related_descriptors() -> None:
    generator = np.random.default_rng(1)
    first = generator.normal(size=200)
    second = first + generator.normal(size=200) * 0.3
    third = generator.normal(size=200)
    x = np.column_stack([first, second, third])
    y = first + third + generator.normal(size=200)
    fitted = fit(x, y, ["first", "second", "third"])
    # Inflation of a column: 1 / (1 - R²) of it on the others.
    design = np.column_stack([np.ones(200), second, third])
    beta, *_ = np.linalg.lstsq(design, first, rcond=None)
    r2 = 1 - np.sum((first - design @ beta) ** 2) / np.sum((first - first.mean()) ** 2)
    assert fitted.vifs[0] == pytest.approx(1 / (1 - r2))
    assert fitted.vifs[0] > 5 and fitted.vifs[2] < 1.1
    assert [(a, b) for a, b, _ in fitted.related] == [("first", "second")]
    assert fitted.related[0][2] == pytest.approx(np.corrcoef(first, second)[0, 1])
    # One descriptor alone has no inflation.
    assert fit(x[:, :1], y, ["first"]).vifs == (1.0,)


@pytest.mark.parametrize(
    ("x", "status"),
    [
        (np.array([[1.0], [2.0]]), "too few teams"),
        (np.array([[1.0, 2.0], [1.0, 3.0], [1.0, 1.0], [1.0, 5.0]]), "constant descriptor: a"),
        (
            np.array([[1.0, 2.0], [2.0, 4.0], [3.0, 6.0], [4.0, 8.0], [5.0, 10.0]]),
            "descriptors depend linearly on each other",
        ),
        (np.array([[0.0], [0.0], [0.0], [1.0]]), "a team has a leverage of 1 (HC3 undefined)"),
    ],
)
def test_models_that_cannot_be_fitted_say_why(x: np.ndarray, status: str) -> None:
    y = np.arange(len(x), dtype=float) ** 2
    fitted = fit(x, y, ["a", "b"][: x.shape[1]])
    assert fitted.status == status
    assert {value for _, values in fitted.terms() for value in values} == {None}
    assert fitted.r_squared is None


# ------------------------------------------------------------------------ correlations


def test_correlations_have_an_interval_from_fishers_transformation() -> None:
    x, y = data(n=50)
    r, low, high, status = correlation(x[:, 0], y)
    expected = float(np.corrcoef(x[:, 0], y)[0, 1])
    half = float(ndtri(0.975)) / math.sqrt(50 - 3)
    assert status == "ok"
    assert r == pytest.approx(expected)
    assert (low, high) == (
        pytest.approx(math.tanh(math.atanh(expected) - half)),
        pytest.approx(math.tanh(math.atanh(expected) + half)),
    )


def test_correlations_without_value() -> None:
    line = np.array([1.0, 2.0, 3.0, 4.0])
    assert correlation(line[:3], line[:3])[3] == "too few teams"
    assert correlation(np.ones(4), line)[3] == "constant descriptor"
    assert correlation(line, np.ones(4))[3] == "constant response"
    assert correlation(line, 2 * line) == (1.0, 1.0, 1.0, "ok")


# ------------------------------------------------------------------------------- teams


def info(condition: str, repetition: int, completed: bool = True, cell: int = 0) -> RunInfo:
    return RunInfo(
        f"{condition}-c{cell}-r{repetition}", cell, condition, repetition, 100 + repetition,
        completed, 5 if completed else None,
    )  # fmt: skip


def team(values: list[float], spoke: float, safety: list[float] | None = None) -> RunTables:
    safety = safety or [0.5] * len(values)
    return RunTables(
        {
            "traits": [
                {"run_id": "x", "agent": agent, "bold": value, "safety": safety[agent]}
                for agent, value in enumerate(values)
            ],
            "run": [{"run_id": "x", "spoke": spoke}],
        }
    )


RUNS = (
    info("control", 0),
    info("gasp", 0),
    info("control", 1),
    info("gasp", 1),
    info("control", 2),
    info("gasp", 2, completed=False),
    info("control", 3, completed=False),
    info("gasp", 3),
    info("control", 4),
    info("gasp", 4),
)
DESIGN = Design(("control", "gasp"), (), ((),), RUNS)
TABLES = {
    "control-c0-r0": team([0.2, 0.4, 0.9], 0.30),
    "gasp-c0-r0": team([0.2, 0.4, 0.9], 0.40),
    "control-c0-r1": team([0.6, 0.6, 0.6], 0.20),
    "gasp-c0-r1": team([0.6, 0.6, 0.6], 0.35),
    "control-c0-r2": team([0.1, 0.3, 0.8], 0.25),
    "gasp-c0-r3": team([0.6, 0.6, 0.6], 0.50),
    # Repetition 4: the members are drawn otherwise in gasp.
    "control-c0-r4": team([0.3, 0.3, 0.3], 0.10),
    "gasp-c0-r4": team([0.3, 0.3, 0.9], 0.60),
}
METRIC = RunValue("spoke", "", summary="run", column="spoke", proportion=True)


def result():  # type: ignore[no-untyped-def]
    return analyze(DESIGN, TABLES, [METRIC], baseline="control")


def test_teams_are_described_from_the_members_of_the_baseline() -> None:
    teams = describe_teams(
        DESIGN, member_data(DESIGN, TABLES, MEMBERS), result(), ["bold"], ["spoke"]
    )
    assert [found.repetition for found in teams.teams] == [0, 1, 2, 4]
    assert teams.missing == 1  # repetition 3: the run of the baseline failed
    first = teams.teams[0]
    values = np.array([0.2, 0.4, 0.9])
    assert first.descriptors["bold_mean"] == pytest.approx(values.mean())
    # Population standard deviation: the members are the whole team.
    assert first.descriptors["bold_sd"] == pytest.approx(values.std())
    assert (first.descriptors["bold_min"], first.descriptors["bold_max"]) == (0.2, 0.9)
    assert first.descriptors["bold_above_mean"] == pytest.approx(0.9 - values.mean())
    assert first.descriptors["bold_below_mean"] == pytest.approx(values.mean() - 0.2)
    assert first.levels == {"spoke": 0.30}
    assert first.gains["spoke", "gasp"] == pytest.approx(0.10)
    assert (first.seed, first.same_traits) == (100, True)
    # Repetition 2: the run of gasp failed, so there is no gain.
    assert teams.teams[2].gains["spoke", "gasp"] is None
    # Repetition 4: other members in gasp.
    assert not teams.teams[3].same_traits


def test_a_column_that_is_not_a_number_is_refused() -> None:
    tables = dict(TABLES)
    tables["control-c0-r0"] = RunTables(
        {"traits": [{"agent": 0, "bold": "high"}], "run": [{"spoke": 0.3}]}
    )
    with pytest.raises(AnalysisError, match="column 'bold' of member 0 of run control-c0-r0"):
        describe_teams(DESIGN, member_data(DESIGN, tables, MEMBERS), result(), ["bold"], ["spoke"])


def test_compose_leaves_out_teams_and_counts_them() -> None:
    settings = CompositionSettings.model_validate(
        {"traits": ("bold",), "models": {"one": ("bold_mean",)}}
    )
    found = compose(DESIGN, member_data(DESIGN, TABLES, MEMBERS), result(), settings, ["spoke"])
    gains = [row for row in found.effects if row.comparison == "gain"]
    # Teams 0 and 1 have a gain with the same members; team 2 has no gain, team 4 other
    # members: two teams, too few for one descriptor and an intercept.
    assert {(row.teams, row.excluded, row.status) for row in gains} == {(2, 2, "too few teams")}
    levels = [row for row in found.effects if row.comparison == "level"]
    assert {(row.teams, row.excluded, row.status) for row in levels} == {(3, 1, "ok")}
    assert [row.term for row in levels] == ["intercept", "bold_mean"]
    assert (levels[0].condition, levels[0].baseline, gains[0].baseline) == (
        "control",
        None,
        "control",
    )
    correlations = [row for row in found.correlations if row.descriptor == "bold_mean"]
    assert [(row.comparison, row.teams, row.status) for row in correlations] == [
        ("level", 3, "too few teams"),
        ("gain", 2, "too few teams"),
    ]
    assert len(found.correlations) == 2 * 6
    assert found.notes == (
        "composition: 1 team(s) left out because their members differ between conditions "
        "(not the same people)",
        "composition: 1 team(s) left out because the run of the baseline (control) failed",
    )


def test_compose_names_related_descriptors_in_a_note() -> None:
    runs = tuple(info(condition, r) for r in range(8) for condition in ("control", "gasp"))
    design = Design(("control", "gasp"), (), ((),), runs)
    generator = np.random.default_rng(5)
    tables = {}
    for r in range(8):
        # Teams that differ mostly by a shift: their mean and maximum go together.
        values = list(0.1 * r + generator.uniform(0, 0.05, size=3))
        safety = list(generator.uniform(0, 1, size=3))
        for condition, spoke in (("control", 0.2), ("gasp", 0.3)):
            tables[f"{condition}-c0-r{r}"] = team(values, spoke + generator.uniform(0, 0.1), safety)
    settings = CompositionSettings.model_validate(
        {"traits": ("bold", "safety"), "models": {"both": ("bold_mean", "bold_max", "safety_max")}}
    )
    found = compose(
        design,
        member_data(design, tables, MEMBERS),
        analyze(design, tables, [METRIC], baseline="control"),
        settings,
        ["spoke"],
    )
    assert any(
        note.startswith("composition: model 'both', cell 0, spoke (level): bold_mean and bold_max")
        for note in found.notes
    )
    assert {row.status for row in found.effects} == {"ok"}
