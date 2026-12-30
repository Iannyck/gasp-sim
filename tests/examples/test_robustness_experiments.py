"""The experiment files of the robustness study are valid and keep their plan.

They are checked, not run. The checks cover what the plan relies on: every file of a
variant is plan A1 or A2 of the study of compositions with exactly one setting changed, in
both conditions and every cell; the two files of values change only the profiles the plan
names; every file uses the seeds of the study of compositions, so that its runs pair with
those of frame P.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from gasp_sim.experiment.batch import Experiment, check_experiment, load_experiment
from gasp_sim.experiment.gasp import GASP

FOLDER = Path("examples/experiments/robustness")
COMPOSITIONS = Path("examples/experiments/compositions")
FILES = sorted(FOLDER.glob("*.yaml"))
SOURCES = {
    "a1": COMPOSITIONS / "a1_anxious_member.yaml",
    "a2": COMPOSITIONS / "a2_introverts_colleagues.yaml",
}
#: Settings changed by every variant: path in the resolved configuration, value of frame P,
#: value of the variant.
VARIANTS: dict[str, dict[str, tuple[Any, Any]]] = {
    "shared_climate": {
        "perception.type": ("individual_memory", "shared"),
        # The shared climate has no impressions of its own to draw.
        "perception.initial_mean": (0.5, None),
        "perception.initial_sd": (0.1, None),
        "perception.inertia_hours": (None, None),
    },
    "inertia_4h": {"climate_rule.inertia_hours": (16.0, 4.0)},
    "climate_weight_1": {"expression.climate_weight": (2.0, 1.0)},
    "climate_weight_4": {"expression.climate_weight": (2.0, 4.0)},
    "courage_0_2": {"reactions.courage.weight": (0.4, 0.2)},
    "courage_0_8": {"reactions.courage.weight": (0.4, 0.8)},
}
CONDITIONS = ("control", "gasp")
ABSENT = object()


def resolved_cell(experiment: Experiment, cell: int, condition: str) -> dict[str, Any]:
    """Resolved configuration of a cell in a condition, for the first seed."""
    loaded = GASP.parse(
        experiment.base_text,
        origin=str(experiment.base_path),
        base_dir=experiment.base_path.parent,
        overrides=experiment.overrides(cell, condition, experiment.seeds[0]),
    )
    return loaded.resolved()


def flat(settings: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    """Settings by dotted path; lists are kept whole."""
    out: dict[str, Any] = {}
    for key, value in settings.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            out.update(flat(value, path))
        else:
            out[path] = value
    return out


def differences(first: dict[str, Any], second: dict[str, Any]) -> dict[str, tuple[Any, Any]]:
    """Settings that differ between two resolved configurations."""
    a, b = flat(first), flat(second)
    return {
        path: (a.get(path, ABSENT), b.get(path, ABSENT))
        for path in sorted(set(a) | set(b))
        if a.get(path, ABSENT) != b.get(path, ABSENT)
    }


def profiles(experiment: Experiment, cell: int) -> list[dict[str, float]]:
    """Profiles of the members of a cell."""
    personality = resolved_cell(experiment, cell, "control")["personality"]
    assert personality["type"] == "listed"
    return [dict(profile) for profile in personality["profiles"]]


def test_the_folder_holds_14_experiments_of_84000_runs() -> None:
    experiments = [load_experiment(path) for path in FILES]
    assert len(experiments) == 14
    assert sum(len(experiment.runs()) for experiment in experiments) == 84_000


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.stem)
def test_each_experiment_is_valid_and_pairs_with_frame_p(path: Path) -> None:
    experiment = load_experiment(path)
    assert check_experiment(GASP, experiment) == ()
    assert experiment.settings.name == f"robustness_{path.stem}"
    assert experiment.base_path.resolve() == (COMPOSITIONS / "frames/frame_p.yaml").resolve()
    assert experiment.seeds == tuple(range(10001, 11001))
    assert tuple(experiment.settings.conditions) == CONDITIONS
    assert experiment.settings.recording == {"window_hours": 0.5}
    source = load_experiment(SOURCES[path.stem[:2]])
    assert experiment.settings.analysis == source.settings.analysis
    assert tuple(experiment.settings.grid) == tuple(source.settings.grid)
    if path.stem != "a1_dose":  # the dose names its cells by the fear of the anxious member
        assert [experiment.cell_labels(c) for c in range(len(experiment.cells))] == [
            source.cell_labels(c) for c in range(len(source.cells))
        ]


@pytest.mark.parametrize(
    ("plan", "variant"),
    [(plan, variant) for plan in SOURCES for variant in VARIANTS],
    ids=lambda value: str(value),
)
def test_a_variant_changes_one_setting_of_frame_p(plan: str, variant: str) -> None:
    source = load_experiment(SOURCES[plan])
    experiment = load_experiment(FOLDER / f"{plan}_{variant}.yaml")
    expected = {
        path: (before, ABSENT if after is None and variant == "shared_climate" else after)
        for path, (before, after) in VARIANTS[variant].items()
    }
    for cell in range(len(source.cells)):
        for condition in CONDITIONS:
            found = differences(
                resolved_cell(source, cell, condition), resolved_cell(experiment, cell, condition)
            )
            assert found == expected, (cell, condition)


def test_the_dose_changes_only_the_anxious_member() -> None:
    a1 = load_experiment(SOURCES["a1"])
    dose = load_experiment(FOLDER / "a1_dose.yaml")
    for condition in CONDITIONS:
        assert differences(resolved_cell(a1, 0, condition), resolved_cell(dose, 0, condition)) == {}
    neutral = profiles(a1, 0)
    for cell, neuroticism in ((1, 0.7), (2, 0.8)):
        members = profiles(dose, cell)
        assert members[0] == {**neutral[0], "neuroticism": neuroticism}
        assert members[1:] == neutral[1:]


def test_the_milder_compositions_keep_the_introverts_in_every_cell() -> None:
    mild = load_experiment(FOLDER / "a2_mild.yaml")
    for cell, extraversion in ((0, 0.35), (1, 0.5), (2, 0.65)):
        members = profiles(mild, cell)
        assert [member["extraversion"] for member in members] == [0.35] * 4 + [extraversion] * 4
        assert all(member["agreeableness"] == 0.5 for member in members)
        assert all(member["neuroticism"] == 0.5 for member in members)
