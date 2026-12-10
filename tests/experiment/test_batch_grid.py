"""Tests of the grid of an experiment: linked values and replaced components (ADR-0025)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from gasp_sim.experiment.batch import (
    Experiment,
    ExperimentError,
    check_experiment,
    load_experiment,
    run_experiment,
)
from gasp_sim.experiment.gasp import GASP

GASP_BASE = "preset: article\nseed: 42\nhours: 2\nteam_size: 3\n"
HEAD = "name: x\nbase: base.yaml\nseeds: [1, 2]\n"
LINKED = (
    "grid:\n"
    "  reactions.courage.weight: [0.2, 0.4]\n"
    "  period:\n"
    "    labels: [30 min, 1 h]\n"
    "    set:\n"
    "      - {rhythm.period_hours: 0.5, participation_window_hours: 0.5}\n"
    "      - {rhythm.period_hours: 1.0, participation_window_hours: 1.0}\n"
)


def load(tmp_path: Path, experiment: str, base: str = GASP_BASE) -> Experiment:
    (tmp_path / "base.yaml").write_text(base, encoding="utf-8")
    (tmp_path / "experiment.yaml").write_text(experiment, encoding="utf-8")
    return load_experiment(tmp_path / "experiment.yaml")


def clock() -> datetime:
    return datetime(2026, 12, 10, 9, 0, tzinfo=UTC)


# --------------------------------------------------------------------------- linked values


def test_linked_values_form_one_axis(tmp_path: Path) -> None:
    experiment = load(tmp_path, HEAD + LINKED)
    assert len(experiment.cells) == 4
    assert experiment.cell_settings(1) == {
        "reactions.courage.weight": 0.2,
        "rhythm.period_hours": 1.0,
        "participation_window_hours": 1.0,
    }
    assert experiment.cell_labels(1) == {"reactions.courage.weight": "0.2", "period": "1 h"}
    assert experiment.describe_case(1, "base") == (
        "condition 'base', cell 1 (reactions.courage.weight=0.2, period=1 h)"
    )
    assert experiment.overrides(3, "base", 7)[0] == {
        "reactions.courage.weight": 0.4,
        "rhythm.period_hours": 1.0,
        "participation_window_hours": 1.0,
    }


def test_linked_values_without_labels_are_written_in_full(tmp_path: Path) -> None:
    experiment = load(tmp_path, HEAD + LINKED.replace("    labels: [30 min, 1 h]\n", ""))
    assert experiment.cell_labels(0)["period"] == (
        "{rhythm.period_hours: 0.5, participation_window_hours: 0.5}"
    )


def test_an_experiment_with_linked_values_records_them(tmp_path: Path) -> None:
    text = HEAD.replace("[1, 2]", "[1]") + LINKED
    result = run_experiment(GASP, load(tmp_path, text), tmp_path / "out", jobs=1, clock=clock)
    header, first, second = (result.path / "runs.csv").read_text(encoding="utf-8").splitlines()[:3]
    assert header.startswith("run_id,cell,reactions.courage.weight,period,condition,")
    assert first.startswith("base-c00-r000-seed1,0,0.2,30 min,base,")
    assert second.startswith("base-c01-r000-seed1,1,0.2,1 h,base,")
    manifest = json.loads((result.path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["plan"]["grid"]["period"]["labels"] == ["30 min", "1 h"]
    assert manifest["plan"]["grid"]["period"]["set"][1] == {
        "rhythm.period_hours": 1.0,
        "participation_window_hours": 1.0,
    }
    config = (result.path / "runs" / "base-c01-r000-seed1" / "config.yaml").read_text("utf-8")
    assert "period_hours: 1.0" in config and "participation_window_hours: 1.0" in config


def _axis(body: str) -> str:
    return HEAD + "grid:\n" + body


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (_axis("  Period: {set: [{a: 1}]}\n"), "'Period': the name of an axis of linked values"),
        (_axis("  seed: {set: [{a: 1}]}\n"), "'seed': this name is taken by a column of runs.csv"),
        (_axis("  p: {set: []}\n"), "'p' has no values"),
        (_axis("  p: {set: [{}]}\n"), "'p': value 1 sets nothing"),
        (_axis("  p: {set: [{'a..b': 1}]}\n"), "'p': 'a..b' is not a setting"),
        (_axis("  p: {set: [{recording.level: full}]}\n"), "vary recording"),
        (
            _axis("  p: {set: [{a: 1, b: 2}, {a: 2}]}\n"),
            "'p': every value must set the same settings; value 2 sets a, value 1 sets a, b",
        ),
        (_axis("  p: {set: [{a: 1, a.b: 2}]}\n"), "'p': 'a' and 'a.b' are the same setting"),
        (_axis("  p: {set: [{a: 1}, {a: 1}]}\n"), "'p': values are repeated"),
        (_axis("  p: {labels: [one], set: [{a: 1}, {a: 2}]}\n"), "give one label per value (2)"),
        (_axis("  p: {labels: [' '], set: [{a: 1}]}\n"), "'p': a label is empty"),
        (_axis("  p: {labels: [x, x], set: [{a: 1}, {a: 2}]}\n"), "'p.labels': values are"),
        (_axis("  p: {set: [{a: 1}]}\n  a.b: [1]\n"), "'a' and 'a.b' vary the same setting"),
        (_axis("  a: {set: [{a: 1}]}\n"), "the axis 'a' has the name of a setting of the grid"),
        (
            HEAD + "conditions: {c: {a: 3}}\n" + "grid:\n  p: {set: [{a: 1}]}\n",
            "condition 'c' sets 'a', which the grid varies ('a')",
        ),
    ],
)
def test_invalid_linked_values_are_reported(tmp_path: Path, text: str, message: str) -> None:
    with pytest.raises(ExperimentError, match="Invalid experiment") as error:
        load(tmp_path, text)
    assert message in str(error.value)


# --------------------------------------------------------------------------- replaced components

THRESHOLD = "grid: {proxy.trigger.threshold: [0.25, 0.75]}\n"


def _check(tmp_path: Path, conditions: str, grid: str = THRESHOLD) -> tuple[str, ...]:
    return check_experiment(GASP, load(tmp_path, HEAD + conditions + grid))


def test_a_control_condition_replaces_the_proxy_with_a_warning(tmp_path: Path) -> None:
    warnings = _check(tmp_path, "conditions: {control: {proxy: none}, gasp: {}}\n")
    assert warnings == (
        "in condition 'control', proxy gasp is replaced by none: the grid setting "
        "proxy.trigger.threshold has no effect there (2 of 4 cases)",
    )


def test_a_replaced_component_drops_the_values_of_the_grid(tmp_path: Path) -> None:
    text = HEAD.replace("[1, 2]", "[1]") + "conditions: {control: {proxy: none}}\n" + THRESHOLD
    result = run_experiment(GASP, load(tmp_path, text), tmp_path / "out", jobs=1, clock=clock)
    first, second = (
        (result.path / "runs" / f"control-c0{cell}-r000-seed1" / "summary" / "run.csv").read_text(
            "utf-8"
        )
        for cell in (0, 1)
    )
    assert first.splitlines()[1].split(",")[1:] == second.splitlines()[1].split(",")[1:]
    manifest = json.loads((result.path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["warnings"] == [
        "in condition 'control', proxy gasp is replaced by none: the grid setting "
        "proxy.trigger.threshold has no effect there"
    ]


@pytest.mark.parametrize(
    "condition",
    ["{proxy: {trigger: silence}}", "{proxy: {trigger: {type: silence, silence_hours: 1.0}}}"],
)
def test_a_nested_component_can_be_replaced(tmp_path: Path, condition: str) -> None:
    warnings = _check(tmp_path, f"conditions: {{quiet: {condition}}}\n")
    assert warnings == (
        "in condition 'quiet', proxy.trigger participation is replaced by silence: the grid "
        "setting proxy.trigger.threshold has no effect there",
    )


def test_settings_of_a_component_of_the_same_type_are_merged(tmp_path: Path) -> None:
    condition = "{proxy: {trigger: {type: participation, window_hours: 1.0}}}"
    assert _check(tmp_path, f"conditions: {{slow: {condition}}}\n") == ()


def test_the_same_component_written_again_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ExperimentError) as error:
        _check(tmp_path, "conditions: {again: {proxy: gasp}}\n")
    assert (
        "condition 'again' sets proxy: gasp, and the grid varies proxy.trigger.threshold "
        "inside it: set it in one place only"
    ) in str(error.value)


def test_a_replacement_needs_a_valid_cell(tmp_path: Path) -> None:
    grid = "grid: {proxy.trigger.threshold: [1.5]}\n"
    with pytest.raises(ExperimentError) as error:
        _check(tmp_path, "conditions: {control: {proxy: none}, gasp: {}}\n", grid)
    report = str(error.value)
    assert "cannot tell whether the condition replaces proxy" in report
    assert "[condition 'gasp', cell 0 (proxy.trigger.threshold=1.5)]" in report


def test_a_short_form_above_a_setting_that_is_not_a_component(tmp_path: Path) -> None:
    with pytest.raises(ExperimentError) as error:
        _check(
            tmp_path,
            "conditions: {c: {reactions: none}}\n",
            "grid: {reactions.courage.weight: [0.1]}\n",
        )
    assert (
        "condition 'c' sets reactions: none, and the grid varies reactions.courage.weight"
        in str(error.value)
    )


# --------------------------------------------------------------------------- message types


def test_the_grid_changes_one_message_type(tmp_path: Path) -> None:
    text = HEAD.replace("[1, 2]", "[1]") + (
        "grid:\n  preset: [[article, intentions]]\n"
        "  message_types.help_request.social_risk: [0.5, 1.0]\n"
    )
    experiment = load(tmp_path, text)
    assert check_experiment(GASP, experiment) == ()
    result = run_experiment(GASP, experiment, tmp_path / "out", jobs=1, clock=clock)
    table = (result.path / "summary" / "types.csv").read_text("utf-8").splitlines()
    header = table[0].split(",")
    risks = {
        (row[header.index("run_id")], row[header.index("message_type")]): row[
            header.index("social_risk")
        ]
        for row in (line.split(",") for line in table[1:])
    }
    assert risks[("base-c00-r000-seed1", "help_request")] == "0.5"
    assert risks[("base-c01-r000-seed1", "help_request")] == "1.0"
    assert risks[("base-c00-r000-seed1", "disagreement")] == "1.0"
    assert len({key[1] for key in risks}) == 6


def test_a_condition_can_change_one_message_type_by_its_path(tmp_path: Path) -> None:
    text = HEAD + (
        "conditions:\n  low: {message_types.question.social_risk: 0.2}\n  usual: {}\n"
        "grid: {preset: [[article, intentions]]}\n"
    )
    assert check_experiment(GASP, load(tmp_path, text)) == ()


def test_only_an_existing_message_type_can_be_changed(tmp_path: Path) -> None:
    text = HEAD + "grid: {message_types.help_request.social_risk: [0.5]}\n"
    with pytest.raises(ExperimentError) as error:
        check_experiment(GASP, load(tmp_path, text))
    assert (
        "message_types → help_request: there is no 'help_request' to change in "
        "message_types (available: generic)"
    ) in str(error.value)
