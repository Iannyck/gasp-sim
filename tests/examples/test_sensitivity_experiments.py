"""The experiment files of the sensitivity analyses (step 7c2) are valid and keep their plan.

They are checked, not run: the report gives their results. The checks cover what the
report relies on: the frames are the configurations they claim to be, and the intercepts
written as keeping the benchmark of speech do keep it.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pytest
from tests.model.test_speech_baseline import (
    BENCHMARK,
    TOLERANCE,
    pending_at_a_decision,
    probability,
)

from gasp_sim.experiment.batch import Experiment, check_experiment, load_experiment
from gasp_sim.experiment.gasp import GASP

FOLDER = Path("examples/experiments/sensitivity")
FILES = sorted(FOLDER.glob("e*/*.yaml"))


def resolved_file(path: Path) -> dict[str, Any]:
    """Resolved configuration of a configuration file, without the preset list."""
    loaded = GASP.parse(path.read_text(encoding="utf-8"), origin=str(path), base_dir=path.parent)
    settings = loaded.resolved()
    settings.pop("preset")
    return settings


def resolved_cell(experiment: Experiment, cell: int) -> dict[str, Any]:
    """Resolved configuration of a cell in the control condition."""
    loaded = GASP.parse(
        experiment.base_text,
        origin=str(experiment.base_path),
        base_dir=experiment.base_path.parent,
        overrides=experiment.overrides(cell, "control", experiment.seeds[0]),
    )
    return loaded.resolved()


def share_with_speech(config: dict[str, Any]) -> float:
    """Share of consultations at which the average member speaks (independent policy)."""
    assert config["expression_policy"]["type"] == "independent"
    period = config["rhythm"]["period_hours"]
    silent = 1.0
    for item in config["message_types"].values():
        chance = probability(config["expression"], item["social_risk"])
        arrival = -math.expm1(-item["source"]["per_hour"] * period)
        decisions = math.ceil(item["lifetime"]["hours"] / period)
        silent *= 1 - pending_at_a_decision(arrival, chance, decisions) * chance
    return 1 - silent


def test_the_folder_holds_33_experiments_of_49000_runs() -> None:
    experiments = [load_experiment(path) for path in FILES]
    assert len(experiments) == 33
    assert sum(len(experiment.runs()) for experiment in experiments) == 49_000


@pytest.mark.parametrize("path", FILES, ids=lambda path: f"{path.parent.name}/{path.stem}")
def test_each_experiment_is_valid_and_declares_its_analysis(path: Path) -> None:
    experiment = load_experiment(path)
    # The only warnings: settings of the dog varied by the grid, absent in the control
    # condition (ADR-0025).
    for warning in check_experiment(GASP, experiment):
        assert warning.startswith("in condition 'control', proxy gasp is replaced by none")
    assert experiment.seeds == tuple(range(1, 101))
    assert experiment.settings.conditions["control"] == {"proxy": "none"}
    assert experiment.settings.recording == {"window_hours": 0.5}
    assert experiment.settings.analysis.baseline == "control"
    assert experiment.settings.analysis.warmup_hours == 0
    assert experiment.settings.name == f"{path.parent.name}_{path.stem}"


@pytest.mark.parametrize(
    ("frame", "reference"),
    [
        ("default_stationary", "examples/configs/default.yaml"),
        ("article_intentions_stationary", "examples/configs/article_intentions.yaml"),
    ],
)
def test_a_frame_is_its_reference_with_a_stationary_start(frame: str, reference: str) -> None:
    framed = resolved_file(FOLDER / "frames" / f"{frame}.yaml")
    plain = resolved_file(Path(reference))
    assert framed.pop("initial_intentions") == "stationary"
    assert plain.pop("initial_intentions") == "empty"
    assert framed == plain


BENCHMARK_FILES = [
    *sorted(FOLDER.glob("e1/*_benchmark_*.yaml")),
    FOLDER / "e2" / "decline_map_ai.yaml",
    FOLDER / "e2" / "decline_map_d.yaml",
]


@pytest.mark.parametrize("path", BENCHMARK_FILES, ids=lambda path: path.stem)
def test_the_intercepts_of_a_benchmark_file_keep_38_percent(path: Path) -> None:
    experiment = load_experiment(path)
    for cell in range(len(experiment.cells)):
        config = resolved_cell(experiment, cell)
        # The benchmark is that of an average member in a neutral climate, which does not
        # depend on the weight of the climate (the maps of E2 vary it too).
        assert share_with_speech(config) == pytest.approx(BENCHMARK, abs=TOLERANCE)
