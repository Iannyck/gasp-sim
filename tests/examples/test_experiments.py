"""The example experiments are valid and keep their plan (ADR-0023)."""

from pathlib import Path

import pytest

from gasp_sim.experiment.batch import check_experiment, load_experiment
from gasp_sim.experiment.gasp import GASP

EXAMPLES = Path("examples/experiments")


@pytest.mark.parametrize(
    ("name", "runs", "cells", "conditions"),
    [
        ("proxy_vs_control", 200, 1, ("control", "gasp")),
        ("speech_models", 1600, 4, ("control", "gasp_climate", "gasp_log_odds", "gasp_fear")),
    ],
)
def test_example_experiments_are_valid(
    name: str, runs: int, cells: int, conditions: tuple[str, ...]
) -> None:
    experiment = load_experiment(EXAMPLES / f"{name}.yaml")
    assert check_experiment(GASP, experiment) == ()
    assert experiment.seeds == tuple(range(1, 101))
    assert len(experiment.cells) == cells
    assert tuple(experiment.settings.conditions) == conditions
    assert len(experiment.runs()) == runs
    assert experiment.base_path.resolve() == Path("examples/configs/article.yaml").resolve()
    # One time window per cycle of consultations, for the curves of the analysis.
    assert experiment.settings.recording == {"window_hours": 0.5}
    assert experiment.settings.analysis.baseline == "control"


def test_the_experiment_on_work_and_silence() -> None:
    experiment = load_experiment(EXAMPLES / "work_and_silence.yaml")
    assert check_experiment(GASP, experiment) == ()
    assert tuple(experiment.settings.conditions) == (
        "control",
        "mute",
        "gasp_silence",
        "gasp_participation",
    )
    assert len(experiment.runs()) == 400
    assert experiment.base_path.resolve() == Path("examples/configs/work.yaml").resolve()
    assert experiment.settings.analysis.baseline == "control"


def test_the_experiment_on_distraction() -> None:
    experiment = load_experiment(EXAMPLES / "distraction.yaml")
    assert check_experiment(GASP, experiment) == ()
    assert tuple(experiment.settings.conditions) == (
        "control",
        "gasp_silence",
        "gasp_participation",
    )
    assert len(experiment.cells) == 5
    assert len(experiment.runs()) == 6000
    for cell, share in enumerate((0.0, 0.01, 0.02, 0.05, 0.1)):
        for condition in experiment.settings.conditions:
            loaded = GASP.load(
                experiment.base_path, overrides=experiment.overrides(cell, condition, 1)
            )
            assert loaded.resolved()["reactions"]["distraction"] == {
                "type": "share",
                "alert_share": share,
                "reward_share": share,
            }
    assert experiment.settings.analysis.baseline == "control"


def test_the_experiment_on_the_pretext() -> None:
    experiment = load_experiment(EXAMPLES / "pretext.yaml")
    (warning,) = check_experiment(GASP, experiment)  # no dog, so no trigger, in the control
    assert "has no effect there" in str(warning)
    assert tuple(experiment.settings.conditions) == ("control", "courage", "pretext", "both")
    assert len(experiment.runs()) == 3200
    expected = {
        "courage": (0.4, "none"),
        "pretext": (0.0, "small_talk"),
        "both": (0.4, "small_talk"),
    }
    for cell, trigger in enumerate(("participation", "silence")):
        for condition, (weight, pretext) in expected.items():
            resolved = GASP.load(
                experiment.base_path, overrides=experiment.overrides(cell, condition, 1)
            ).resolved()
            assert resolved["proxy"]["trigger"]["type"] == trigger
            assert resolved["reactions"]["courage"]["weight"] == weight
            assert resolved["reactions"]["pretext"]["type"] == pretext
