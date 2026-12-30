"""The experiment files of the study of compositions are valid and keep their plan.

They are checked, not run (the runs were made with version 0.1.0). The checks cover what
the plan of the study relies on: the frames are the configurations they claim to be, the
teams written by hand change only the members the plan names, the populations change one
trait at a time, the files of option O1 differ from plans A1 and A2 by their frame only,
and the settings of the analysis given after the runs (ADR-0027) are valid and name groups
of members that are unchanged where the plan says so.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from gasp_sim.analysis.settings import AnalysisSettings
from gasp_sim.config.loader import read_yaml
from gasp_sim.experiment.batch import Experiment, check_experiment, load_experiment
from gasp_sim.experiment.gasp import GASP

FOLDER = Path("examples/experiments/compositions")
FILES = sorted(FOLDER.glob("*.yaml"))
SETTINGS = sorted((FOLDER / "analysis").glob("*.yaml"))
TRAITS = ("extraversion", "agreeableness", "neuroticism")


def resolved_file(path: Path) -> dict[str, Any]:
    """Resolved configuration of a configuration file, without the preset list."""
    loaded = GASP.parse(path.read_text(encoding="utf-8"), origin=str(path), base_dir=path.parent)
    settings = loaded.resolved()
    settings.pop("preset")
    return settings


def resolved_cell(experiment: Experiment, cell: int, condition: str = "control") -> dict[str, Any]:
    """Resolved configuration of a cell in a condition, for the first seed."""
    loaded = GASP.parse(
        experiment.base_text,
        origin=str(experiment.base_path),
        base_dir=experiment.base_path.parent,
        overrides=experiment.overrides(cell, condition, experiment.seeds[0]),
    )
    settings = loaded.resolved()
    settings.pop("preset")
    return settings


def profiles(experiment: Experiment, cell: int) -> list[dict[str, float]]:
    """Profiles of the members of a cell written member by member."""
    personality = resolved_cell(experiment, cell)["personality"]
    assert personality["type"] == "listed"
    return [dict(profile) for profile in personality["profiles"]]


def laws(experiment: Experiment, cell: int) -> dict[str, dict[str, Any]]:
    """Distribution of every trait in a cell of drawn teams."""
    personality = resolved_cell(experiment, cell)["personality"]
    assert personality["type"] == "big_five"
    return {trait: dict(personality["traits"][trait]) for trait in TRAITS}


def test_the_folder_holds_8_experiments_of_76000_runs() -> None:
    experiments = [load_experiment(path) for path in FILES]
    assert len(experiments) == 8
    assert sum(len(experiment.runs()) for experiment in experiments) == 76_000


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.stem)
def test_each_experiment_is_valid_and_declares_its_analysis(path: Path) -> None:
    experiment = load_experiment(path)
    assert check_experiment(GASP, experiment) == ()
    count = 2000 if path.stem == "c_random_teams" else 1000
    assert experiment.seeds == tuple(range(10001, 10001 + count))
    assert experiment.settings.name == f"compositions_{path.stem}"
    assert experiment.settings.conditions["control"] == {"proxy": "none"}
    assert experiment.settings.conditions["gasp"] == {}
    assert experiment.settings.recording == {"window_hours": 0.5}
    analysis = experiment.settings.analysis
    assert analysis.baseline == "control"
    assert analysis.warmup_hours == 0
    if path.stem.startswith("o1_"):
        assert experiment.base_path.name == "frame_ai.yaml"
        assert analysis.decline_start_hours is None
    else:
        assert experiment.base_path.name == "frame_p.yaml"
        assert analysis.decline_start_hours == 2
    assert (analysis.reference_cell is None) == (path.stem == "c_random_teams")


def test_frame_p_is_the_defaults_with_a_stationary_start_and_the_participation_trigger() -> None:
    framed = resolved_file(FOLDER / "frames" / "frame_p.yaml")
    plain = resolved_file(Path("examples/configs/default.yaml"))
    assert framed.pop("initial_intentions") == "stationary"
    assert plain.pop("initial_intentions") == "empty"
    assert framed["proxy"].pop("trigger") == {
        "type": "participation",
        "threshold": 0.5,
        "window_hours": 0.5,
        "resume_margin": 0.0,
    }
    assert plain["proxy"].pop("trigger")["type"] == "silence"
    # The example file records every table; experiments set their own recording.
    framed.pop("recording")
    plain.pop("recording")
    assert framed == plain


def test_frame_ai_is_frame_ai_of_the_sensitivity_analyses_with_personalities() -> None:
    framed = resolved_file(FOLDER / "frames" / "frame_ai.yaml")
    plain = resolved_file(
        Path("examples/experiments/sensitivity/frames/article_intentions_stationary.yaml")
    )
    assert framed.pop("personality")["type"] == "big_five"
    assert plain.pop("personality")["type"] == "fixed"
    assert framed["reactions"].pop("courage") == {"type": "climate", "weight": 0.4}
    assert plain["reactions"].pop("courage") == {"type": "climate", "weight": 0.2}
    assert framed == plain


def test_the_frames_of_plans_b_and_c_are_the_default_personality() -> None:
    framed = resolved_file(FOLDER / "frames" / "frame_p.yaml")["personality"]
    plain = resolved_file(Path("examples/configs/default.yaml"))["personality"]
    assert framed == plain


@pytest.mark.parametrize("stem", ["a1_anxious_member", "a2_introverts_colleagues"])
def test_the_condition_gasp_fear_uses_the_courage_fear(stem: str) -> None:
    experiment = load_experiment(FOLDER / f"{stem}.yaml")
    assert tuple(experiment.settings.conditions) == ("control", "gasp", "gasp_fear")
    courage = resolved_cell(experiment, 0, "gasp_fear")["reactions"]["courage"]
    assert courage == {"type": "fear", "weight": 0.8}
    assert resolved_cell(experiment, 0, "gasp")["reactions"]["courage"]["type"] == "climate"


def test_plan_a1_changes_only_the_neuroticism_of_members_0_and_1() -> None:
    experiment = load_experiment(FOLDER / "a1_anxious_member.yaml")
    teams = [profiles(experiment, cell) for cell in range(3)]
    neuroticism = [[member["neuroticism"] for member in team[:2]] for team in teams]
    assert neuroticism == [[0.5, 0.5], [0.9, 0.5], [0.9, 0.9]]
    for team in teams:
        assert len(team) == 8
        assert team[2:] == teams[0][2:]
        assert all(member["extraversion"] == member["agreeableness"] == 0.5 for member in team)


def test_plan_a2_keeps_members_0_to_3_and_changes_their_colleagues() -> None:
    experiment = load_experiment(FOLDER / "a2_introverts_colleagues.yaml")
    teams = [profiles(experiment, cell) for cell in range(3)]
    for team, colleagues in zip(teams, (0.2, 0.5, 0.8), strict=True):
        assert len(team) == 8
        assert [member["extraversion"] for member in team[:4]] == [0.2] * 4
        assert [member["extraversion"] for member in team[4:]] == [colleagues] * 4
        assert all(member["agreeableness"] == member["neuroticism"] == 0.5 for member in team)


def test_plan_a3_splits_one_trait_at_an_equal_mean() -> None:
    experiment = load_experiment(FOLDER / "a3_spread_hand_made.yaml")
    neutral = profiles(experiment, 0)
    assert all(member[trait] == 0.5 for member in neutral for trait in TRAITS)
    # Cells in the order of their labels: split E, split N, split A.
    for cell, split in enumerate(("extraversion", "neuroticism", "agreeableness"), start=1):
        team = profiles(experiment, cell)
        assert [member[split] for member in team] == [0.2] * 4 + [0.8] * 4
        assert sum(member[split] for member in team) / 8 == pytest.approx(0.5)
        others = [trait for trait in TRAITS if trait != split]
        assert all(member[trait] == 0.5 for member in team for trait in others)


@pytest.mark.parametrize("stem", ["b1_spread", "b2_means"])
def test_plan_b_changes_one_trait_per_cell_against_the_reference(stem: str) -> None:
    experiment = load_experiment(FOLDER / f"{stem}.yaml")
    reference = laws(experiment, 0)
    assert reference == {trait: {"type": "beta", "mean": 0.5, "sd": 0.15} for trait in TRAITS}
    changed = []
    for cell in range(1, len(experiment.cells)):
        cell_laws = laws(experiment, cell)
        different = [trait for trait in TRAITS if cell_laws[trait] != reference[trait]]
        assert len(different) == 1
        changed.append(different[0])
        if stem == "b1_spread":
            law = cell_laws[different[0]]
            assert law.get("mean", law.get("value")) == 0.5
    assert sorted(changed) == sorted(TRAITS * 2)


@pytest.mark.parametrize("stem", ["b1_spread", "b2_means"])
def test_the_reference_cell_of_plan_b_is_plan_c(stem: str) -> None:
    # Criterion K2 of the plan: same configuration, same seeds, hence the same runs.
    plan_b = load_experiment(FOLDER / f"{stem}.yaml")
    plan_c = load_experiment(FOLDER / "c_random_teams.yaml")
    assert plan_b.seeds == plan_c.seeds[:1000]
    for condition in ("control", "gasp"):
        assert resolved_cell(plan_b, 0, condition) == resolved_cell(plan_c, 0, condition)


@pytest.mark.parametrize("stem", ["a1_anxious_member", "a2_introverts_colleagues"])
def test_option_o1_differs_from_plan_a_by_its_frame_only(stem: str) -> None:
    plan_a = load_experiment(FOLDER / f"{stem}.yaml")
    option = load_experiment(FOLDER / f"o1_{stem}_ai.yaml")
    assert option.seeds == plan_a.seeds
    assert option.settings.conditions == plan_a.settings.conditions
    assert option.cells == plan_a.cells
    assert option.settings.analysis.reference_cell == plan_a.settings.analysis.reference_cell
    assert option.base_path.name == "frame_ai.yaml"


def settings_of(stem: str) -> AnalysisSettings:
    """Settings of the analysis given after the runs for an experiment of the study."""
    path = FOLDER / "analysis" / f"{stem}.yaml"
    return AnalysisSettings.model_validate(read_yaml(path.read_text(encoding="utf-8"), str(path)))


def test_the_settings_after_the_runs_cover_the_experiments_of_the_plan() -> None:
    assert [path.stem for path in SETTINGS] == [
        "a1_anxious_member",
        "a2_introverts_colleagues",
        "a3_spread_hand_made",
        "b1_spread",
        "c_random_teams",
        "o1_a1_anxious_member_ai",
        "o1_a2_introverts_colleagues_ai",
    ]


@pytest.mark.parametrize(
    "path", [path for path in SETTINGS if path.stem != "c_random_teams"], ids=lambda p: p.stem
)
def test_each_file_of_settings_is_valid_for_its_experiment(path: Path) -> None:
    assert (FOLDER / path.name).is_file()
    settings = settings_of(path.stem)
    assert settings.cell_metrics is not None
    assert settings.cell_metrics[:2] == ("participation", "participation_decline")
    assert set(settings.cell_metrics) <= set(GASP.single_value_metrics())
    assert "speech_gini_per_consultation" in settings.cell_metrics
    assert {"alert_exposure", "waiting_share"} <= set(settings.cell_metrics)
    # Every team of the study has eight members (checked for plan A above).
    for members in (settings.member_groups or {}).values():
        assert all(0 <= member < 8 for member in members)
    # The settings of the analysis declared before the runs are not changed by the file.
    assert settings.reference_cell is None
    assert settings.baseline is None


@pytest.mark.parametrize(
    ("stem", "group", "members"),
    [
        ("a1_anxious_member", "unchanged", (2, 3, 4, 5, 6, 7)),
        ("a2_introverts_colleagues", "introverts", (0, 1, 2, 3)),
    ],
)
def test_the_unchanged_groups_are_the_same_people_in_every_cell(
    stem: str, group: str, members: tuple[int, ...]
) -> None:
    groups = settings_of(stem).member_groups
    assert groups is not None
    assert groups[group] == members
    experiment = load_experiment(FOLDER / f"{stem}.yaml")
    teams = [profiles(experiment, cell) for cell in range(len(experiment.cells))]
    for member in members:
        assert all(team[member] == teams[0][member] for team in teams)


@pytest.mark.parametrize("stem", ["a1_anxious_member", "a2_introverts_colleagues"])
def test_option_o1_is_analysed_with_the_settings_of_plan_a(stem: str) -> None:
    assert settings_of(f"o1_{stem}_ai") == settings_of(stem)


def test_the_settings_of_plan_c_declare_the_models_of_the_plan() -> None:
    assert (FOLDER / "c_random_teams.yaml").is_file()
    composition = settings_of("c_random_teams").composition
    assert composition is not None
    traits = ("extraversion", "agreeableness", "neuroticism", "psychological_safety")
    assert composition.traits == traits
    assert composition.responses == ("participation",)
    means = tuple(f"{trait}_mean" for trait in traits)
    assert composition.models == {
        "m1": means + tuple(f"{trait}_sd" for trait in traits),
        "m2": (*means, "neuroticism_above_mean", "extraversion_below_mean"),
    }
    # No standard deviation beside the distance of the most extreme member (r about 0.75).
    assert not any(term.endswith("_sd") for term in composition.models["m2"])
