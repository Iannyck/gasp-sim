"""The experiment files of the study of size, threshold and safety keep their plan.

They are checked, not run. The checks cover what the plan relies on: the cases shared with
the study of compositions have the same configuration (criterion K1), the threshold means a
whole number of members at every size, the members compared are the same people in every
cell, every distribution of safety keeps the rank of the members, the robustness files
change one setting, and the settings of the analyses, written before the runs, are valid for
their experiments.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from gasp_sim.analysis.cells import find_reference_cell
from gasp_sim.analysis.settings import AnalysisSettings
from gasp_sim.config.loader import read_yaml
from gasp_sim.experiment.batch import Experiment, check_experiment, load_experiment
from gasp_sim.experiment.gasp import GASP

FOLDER = Path("examples/experiments/size_threshold_safety")
COMPOSITIONS = Path("examples/experiments/compositions")
FILES = sorted(FOLDER.glob("*.yaml"))
SETTINGS = sorted((FOLDER / "analysis").glob("*.yaml"))
RUNS = {
    "r_reinforcement": 16_000,
    "s_safety_laws": 10_000,
    "t_climate_weight_1": 12_000,
    "t_climate_weight_4": 12_000,
    "t_size_threshold": 24_000,
}
SIZES = (4, 8, 12)
THRESHOLDS = {"gasp_t25": 0.25, "gasp_t50": 0.5, "gasp_t75": 0.75}


def experiment(stem: str) -> Experiment:
    """An experiment of the study."""
    return load_experiment(FOLDER / f"{stem}.yaml")


def cell_named(found: Experiment, label: str) -> int:
    """Number of the cell with this label, in a grid of one axis."""
    labels = [tuple(found.cell_labels(cell).values()) for cell in range(len(found.cells))]
    return labels.index((label,))


def resolved(found: Experiment, cell: int, condition: str) -> dict[str, Any]:
    """Resolved configuration of a cell in a condition, for one seed common to all files."""
    loaded = GASP.parse(
        found.base_text,
        origin=str(found.base_path),
        base_dir=found.base_path.parent,
        overrides=found.overrides(cell, condition, 1),
    )
    return loaded.resolved()


def profiles(found: Experiment, cell: int) -> list[dict[str, float]]:
    """Profiles of the members of a cell written member by member."""
    personality = resolved(found, cell, "control")["personality"]
    assert personality["type"] == "listed"
    return [dict(profile) for profile in personality["profiles"]]


def test_the_folder_holds_5_experiments_of_74000_runs() -> None:
    assert {path.stem: len(load_experiment(path).runs()) for path in FILES} == RUNS
    assert sum(RUNS.values()) == 74_000


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.stem)
def test_each_experiment_is_valid_in_frame_p_with_new_seeds(path: Path) -> None:
    found = load_experiment(path)
    assert check_experiment(GASP, found) == ()
    assert found.settings.name == f"size_threshold_safety_{path.stem}"
    assert found.base_path.resolve() == (COMPOSITIONS / "frames/frame_p.yaml").resolve()
    assert found.seeds == tuple(range(20001, 21001))
    assert found.settings.recording == {"window_hours": 0.5}
    analysis = found.settings.analysis
    assert analysis.baseline == "control"
    assert analysis.warmup_hours == 0
    assert analysis.decline_start_hours == 2
    assert analysis.reference_cell is not None


@pytest.mark.parametrize(
    ("stem", "label", "condition", "source", "source_label", "source_condition"),
    [
        ("t_size_threshold", "8 neutral", "control", "a1_anxious_member", "neutral", "control"),
        ("t_size_threshold", "8 neutral", "gasp_t50", "a1_anxious_member", "neutral", "gasp"),
        *(
            ("t_size_threshold", "8 one anxious", new, "a1_anxious_member", "one anxious", old)
            for new, old in (("control", "control"), ("gasp_t50", "gasp"))
        ),
        *(
            ("r_reinforcement", kind, both, "a2_introverts_colleagues", f"{kind} colleagues", both)
            for kind in ("introverted", "neutral", "extraverted")
            for both in ("control", "gasp")
        ),
        ("s_safety_laws", "article", "control", "c_random_teams", None, "control"),
        ("s_safety_laws", "article", "gasp", "c_random_teams", None, "gasp"),
    ],
)
def test_the_cases_shared_with_the_study_of_compositions_are_the_same(
    stem: str,
    label: str,
    condition: str,
    source: str,
    source_label: str | None,
    source_condition: str,
) -> None:
    # Criterion K1 of the plan: same configuration, hence the same runs for the same seeds.
    new, old = experiment(stem), load_experiment(COMPOSITIONS / f"{source}.yaml")
    old_cell = 0 if source_label is None else cell_named(old, source_label)
    assert resolved(new, cell_named(new, label), condition) == resolved(
        old, old_cell, source_condition
    )


def test_plan_t_changes_the_size_and_member_0_only() -> None:
    found = experiment("t_size_threshold")
    neutral = dict.fromkeys(
        ("extraversion", "agreeableness", "neuroticism", "conscientiousness"), 0.5
    )
    for size in SIZES:
        assert profiles(found, cell_named(found, f"{size} neutral")) == [neutral] * size
        anxious = profiles(found, cell_named(found, f"{size} one anxious"))
        assert anxious == [{**neutral, "neuroticism": 0.9}, *[neutral] * (size - 1)]
        for kind in ("neutral", "one anxious"):
            cell = cell_named(found, f"{size} {kind}")
            assert resolved(found, cell, "control")["team_size"] == size


def test_every_threshold_is_a_whole_number_of_members_at_every_size() -> None:
    found = experiment("t_size_threshold")
    assert tuple(found.settings.conditions) == ("control", *THRESHOLDS)
    for condition, threshold in THRESHOLDS.items():
        trigger = resolved(found, 0, condition)["proxy"]["trigger"]
        assert trigger["type"] == "participation"
        assert trigger["threshold"] == threshold
        assert all((threshold * size).is_integer() for size in SIZES)


@pytest.mark.parametrize("weight", [1, 4])
def test_the_robustness_files_change_the_weight_of_the_climate_only(weight: int) -> None:
    plan = experiment("t_size_threshold")
    variant = experiment(f"t_climate_weight_{weight}")
    assert variant.cells == plan.cells
    assert variant.settings.analysis == plan.settings.analysis
    assert tuple(variant.settings.conditions) == ("control", "gasp_t50")
    for cell in range(len(plan.cells)):
        for condition in ("control", "gasp_t50"):
            expected = resolved(plan, cell, condition)
            assert expected["expression"]["climate_weight"] == 2
            expected["expression"]["climate_weight"] = weight
            assert resolved(variant, cell, condition) == expected


def test_plan_s_scales_or_moves_one_uniform_distribution() -> None:
    found = experiment("s_safety_laws")
    laws = {}
    for cell in range(len(found.cells)):
        (label,) = found.cell_labels(cell).values()
        settings = resolved(found, cell, "gasp")
        laws[label] = settings.pop("psychological_safety")
        reference = resolved(found, 0, "gasp")
        reference.pop("psychological_safety")
        assert settings == reference
    assert all(law["type"] == "uniform" for law in laws.values())
    bounds = {label: (law["low"], law["high"]) for label, law in laws.items()}
    mean = {label: (low + high) / 2 for label, (low, high) in bounds.items()}
    width = {label: high - low for label, (low, high) in bounds.items()}
    assert mean == pytest.approx(
        {"same": 0.5, "moderate": 0.5, "article": 0.5, "low mean": 0.3, "high mean": 0.7}
    )
    assert width == pytest.approx(
        {"same": 0, "moderate": 0.5, "article": 1, "low mean": 0.5, "high mean": 0.5}
    )


def test_plan_r_cuts_only_the_link_to_the_reward_in_its_last_cell() -> None:
    found = experiment("r_reinforcement")
    weights = [
        resolved(found, 0, condition)["reactions"]["reinforcement"]["weight"]
        for condition in ("gasp", "gasp_r05", "gasp_r20")
    ]
    assert weights == [0, 0.05, 0.2]
    linked = resolved(found, cell_named(found, "extraverted"), "gasp_r05")
    cut = resolved(found, cell_named(found, "extraverted, equal reward sensitivity"), "gasp_r05")
    assert linked["personality"]["reward_sensitivity"] == {"low": 0, "high": 1}
    assert cut["personality"].pop("reward_sensitivity") == {"low": 0.5, "high": 0.5}
    linked["personality"].pop("reward_sensitivity")
    assert cut == linked


@pytest.mark.parametrize("path", SETTINGS, ids=lambda path: path.stem)
def test_each_file_of_settings_is_valid_for_its_experiments(path: Path) -> None:
    raw = read_yaml(path.read_text(encoding="utf-8"), str(path))
    stems = [stem for stem in RUNS if stem[0] == path.stem[0]]
    assert stems
    for stem in stems:
        found = experiment(stem)
        declared = found.settings.analysis.model_dump()
        settings = AnalysisSettings.model_validate({**declared, **raw})
        assert settings.baseline in found.settings.conditions
        assert settings.cell_metrics is not None
        assert set(settings.cell_metrics) <= set(GASP.single_value_metrics())
        assert settings.reference_cell is not None
        labels = [tuple(found.cell_labels(cell).values()) for cell in range(len(found.cells))]
        reference = find_reference_cell(tuple(found.settings.grid), labels, settings.reference_cell)
        if stem.startswith("t_"):
            groups = settings.member_groups
            assert groups is not None
            assert groups["anxious"] == (0,)
            assert groups["shared"] == (1, 2, 3)
            size = len(profiles(found, reference))
            assert labels[reference] == (f"{size} neutral",)
            assert path.stem == f"t_from_{size}_neutral"
            assert groups["unchanged"] == tuple(range(1, size))


def test_the_settings_give_the_reference_cells_of_the_main_contrasts() -> None:
    assert [path.stem for path in SETTINGS] == [
        "r_against_control",
        "r_against_gasp",
        "s_from_low_mean",
        "s_from_moderate",
        "s_from_same",
        "t_from_12_neutral",
        "t_from_4_neutral",
        "t_from_8_neutral",
    ]
