"""Settings of the analysis: groups of members and metrics across cells (ADR-0027)."""

import pytest
from pydantic import ValidationError

from gasp_sim.analysis.settings import AnalysisSettings


def settings(**values: object) -> AnalysisSettings:
    return AnalysisSettings.model_validate(values)


def test_groups_contrasts_and_metrics_across_cells() -> None:
    found = settings(
        member_groups={"introverts": (0, 1, 2, 3), "colleagues": (4, 5, 6, 7)},
        member_contrasts=(("introverts", "colleagues"),),
        cell_metrics=("participation", "speech_gini"),
    )
    assert found.member_groups == {"introverts": (0, 1, 2, 3), "colleagues": (4, 5, 6, 7)}
    assert found.member_contrasts == (("introverts", "colleagues"),)
    assert found.cell_metrics == ("participation", "speech_gini")
    default = AnalysisSettings()
    assert (default.member_groups, default.member_contrasts, default.cell_metrics) == (
        None,
        (),
        None,
    )


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"member_groups": {}}, "name at least one group"),
        ({"member_groups": {"Big": (0,)}}, "group 'Big': a name is made of lowercase"),
        ({"member_groups": {"a": ()}}, "group 'a' has no member"),
        ({"member_groups": {"a": (0, -1)}}, "members are numbered from 0, got -1"),
        ({"member_groups": {"a": (0, 1, 0)}}, "group 'a': members given twice: 0"),
        ({"member_groups": {"a": (True,)}}, "Input should be a valid integer"),
        ({"member_contrasts": (("a", "b"),)}, "'a' is not a group of member_groups"),
        (
            {"member_groups": {"a": (0,), "b": (1,)}, "member_contrasts": (("a", "c"),)},
            r"'c' is not a group of member_groups \(groups: a, b\)",
        ),
        (
            {"member_groups": {"a": (0,)}, "member_contrasts": (("a", "a"),)},
            "'a' is compared with itself",
        ),
        (
            {
                "member_groups": {"a": (0,), "b": (1,)},
                "member_contrasts": (("a", "b"), ("b", "a")),
            },
            "'b' and 'a' are compared twice",
        ),
        ({"cell_metrics": ()}, "name at least one metric"),
        ({"cell_metrics": ("a", "b", "a")}, "metrics given twice: a"),
    ],
)
def test_settings_that_are_refused(values: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        settings(**values)


def test_composition() -> None:
    found = settings(
        composition={
            "traits": ("extraversion", "psychological_safety"),
            "models": {"m1": ("extraversion_mean", "psychological_safety_below_mean")},
        }
    )
    assert found.composition is not None
    assert found.composition.responses is None
    assert found.composition.models == {
        "m1": ("extraversion_mean", "psychological_safety_below_mean")
    }
    assert settings(composition={"traits": ("a",)}).composition.models == {}  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({}, "traits"),
        ({"traits": ()}, "name at least one column"),
        ({"traits": ("a", "a")}, "columns given twice: a"),
        ({"traits": ("a",), "responses": ()}, "name at least one metric"),
        ({"traits": ("a",), "responses": ("x", "x")}, "metrics given twice: x"),
        ({"traits": ("a",), "models": {"M": ("a_mean",)}}, "'M': a name is made of lowercase"),
        ({"traits": ("a",), "models": {"m": ()}}, "'m' has no descriptor"),
        ({"traits": ("a",), "models": {"m": ("a_sd", "a_sd")}}, "descriptors given twice: a_sd"),
        (
            {"traits": ("a",), "models": {"m": ("b_mean",)}},
            r"'b_mean' is not a column of traits followed by a statistic \(mean, sd, min, max, "
            r"above_mean, below_mean\), such as a_mean",
        ),
        ({"traits": ("a",), "colour": 1}, "colour"),
    ],
)
def test_compositions_that_are_refused(values: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        settings(composition=values)


def test_responses_can_be_left_empty_explicitly() -> None:
    found = settings(composition={"traits": ("a",), "responses": None})
    assert found.composition is not None and found.composition.responses is None
