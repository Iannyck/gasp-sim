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
