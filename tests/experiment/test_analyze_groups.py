"""Settings given after the runs, groups of members, metrics across cells (ADR-0027)."""

import csv
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest

from examples.toy_chatter.config import ToyConfig, build, default_registry
from examples.toy_chatter.outputs import SUMMARIES, TABLES
from gasp_sim.analysis.core import AnalysisError
from gasp_sim.api import ModelDefinition
from gasp_sim.experiment.analyze import SETTINGS_COPY, analyze_experiment
from gasp_sim.experiment.batch import load_experiment, run_experiment
from gasp_sim.experiment.gasp import GASP

MOMENT = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)


def clock() -> datetime:
    return MOMENT


def run(folder: Path, definition: ModelDefinition, experiment: str, base: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "base.yaml").write_text(base, encoding="utf-8")
    (folder / "experiment.yaml").write_text(experiment, encoding="utf-8")
    loaded = load_experiment(folder / "experiment.yaml")
    return run_experiment(definition, loaded, folder / "out", jobs=1, clock=clock).path


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.fixture(scope="module")
def experiment(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A GASP experiment of four members on a grid of two cells, with a reference cell.

    The grid changes the weight of courage, not the members: every member is the same
    person in both cells.
    """
    return run(
        tmp_path_factory.mktemp("groups"),
        GASP,
        "name: groups\nbase: base.yaml\nseeds: [1, 2, 3]\n"
        "conditions: {control: {proxy: none}, gasp: {}}\n"
        "grid: {reactions.courage.weight: [0.2, 0.4]}\n"
        "recording: {window_hours: 0.5}\n"
        "analysis: {reference_cell: {reactions.courage.weight: 0.2}}\n",
        "preset: article\nseed: 42\nhours: 3\nteam_size: 4\npersonality: big_five\n",
    )


def settings_file(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "settings.yaml"
    path.write_text(text, encoding="utf-8")
    return path


GROUPS = (
    "# groups of the study\n"
    "member_groups: {first: [0, 1], last: [2, 3]}\n"
    "member_contrasts: [[first, last]]\n"
)


def test_a_file_of_settings_gives_groups_after_the_runs(experiment: Path, tmp_path: Path) -> None:
    file = settings_file(tmp_path, GROUPS)
    analysis = analyze_experiment(GASP, experiment, settings_file=file, figures=False, clock=clock)
    assert analysis.changed == ("figures", "member_groups", "member_contrasts")
    assert analysis.settings_file == file
    assert analysis.settings.member_groups == {"first": (0, 1), "last": (2, 3)}
    # The file is copied as it was written, comments included.
    assert (analysis.path / SETTINGS_COPY).read_text(encoding="utf-8") == GROUPS
    manifest = json.loads((analysis.path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["settings_file"] == {"source": str(file), "copy": SETTINGS_COPY}
    assert manifest["changed_after_runs"] == ["figures", "member_groups", "member_contrasts"]
    assert manifest["declared"]["member_groups"] is None
    assert manifest["settings"]["member_groups"] == {"first": [0, 1], "last": [2, 3]}
    assert manifest["members"]["groups"]["member_contrasts"] == [["first", "last"]]
    for name in ("member_cell_differences", "member_group_differences"):
        assert manifest["tables"][name]["file"] == f"{name}.csv"
        assert set(manifest["tables"][name]["columns"]) == set(rows(analysis.tables[name])[0])


def test_groups_are_compared_between_cells(experiment: Path, tmp_path: Path) -> None:
    file = settings_file(tmp_path, GROUPS)
    analysis = analyze_experiment(GASP, experiment, settings_file=file, figures=False, clock=clock)
    table = rows(analysis.tables["member_cell_differences"])
    assert list(table[0])[:10] == [
        "group",
        "cell",
        "reactions.courage.weight",
        "reference_cell",
        "condition",
        "measure",
        "scale",
        "comparison",
        "baseline",
        "pairs",
    ]
    # Two groups, one cell compared, speech per consultation on two scales and messages:
    # three levels and one gain each.
    assert len(table) == 2 * 3 * 3
    assert {row["as_declared"] for row in table} == {"false"}
    level = next(
        row
        for row in table
        if (row["group"], row["condition"], row["measure"], row["scale"], row["comparison"])
        == ("first", "control", "speech_per_consultation", "absolute", "level")
    )
    # Without proxy, the weight of courage changes nothing: the same runs in both cells.
    assert (level["pairs"], level["difference"], level["members"]) == ("3", "0.0", "2.0")
    assert level["excluded_members"] == "0"
    # Every member is the same person in both cells and in both conditions.
    assert {row["excluded_members"] for row in table if row["scale"] == "absolute"} == {"0"}


def test_two_groups_are_compared_in_every_cell(experiment: Path, tmp_path: Path) -> None:
    file = settings_file(tmp_path, GROUPS)
    analysis = analyze_experiment(GASP, experiment, settings_file=file, figures=False, clock=clock)
    table = rows(analysis.tables["member_group_differences"])
    assert list(table[0])[:3] == ["first_group", "second_group", "cell"]
    assert {row["cell"] for row in table} == {"0", "1"}
    gains = [row for row in table if row["comparison"] == "gain"]
    assert {(row["condition"], row["baseline"]) for row in gains} == {("gasp", "control")}
    members = next(row for row in rows(analysis.tables["member_differences"]))
    assert members["same_traits"] == "true"


def test_options_replace_the_file_which_replaces_the_declared_settings(
    experiment: Path, tmp_path: Path
) -> None:
    file = settings_file(
        tmp_path, "reference_cell: {reactions.courage.weight: 0.4}\nwarmup_hours: 0.5\n"
    )
    analysis = analyze_experiment(
        GASP, experiment, settings_file=file, warmup_hours=1.0, figures=False, clock=clock
    )
    assert analysis.result.reference_cell == 1
    assert analysis.settings.warmup_hours == 1.0
    assert analysis.changed == ("warmup_hours", "figures", "reference_cell")
    # Without groups, no table of groups.
    assert "member_cell_differences" not in analysis.tables


def test_groups_without_reference_cell_give_only_the_contrasts(
    experiment: Path, tmp_path: Path
) -> None:
    file = settings_file(tmp_path, GROUPS)
    copy = Path(shutil.copytree(experiment, tmp_path / "copy"))
    text = (copy / "experiment.yaml").read_text(encoding="utf-8")
    (copy / "experiment.yaml").write_text(
        text.replace("analysis: {reference_cell: {reactions.courage.weight: 0.2}}\n", ""),
        encoding="utf-8",
    )
    analysis = analyze_experiment(GASP, copy, settings_file=file, figures=False, clock=clock)
    assert "member_cell_differences" not in analysis.tables
    assert "member_group_differences" in analysis.tables
    assert any("member_cell_differences.csv not written" in note for note in analysis.notes)


def test_metrics_across_cells_are_chosen(experiment: Path, tmp_path: Path) -> None:
    file = settings_file(
        tmp_path, "cell_metrics: [speech_gini_per_consultation, alert_exposure, waiting_share]\n"
    )
    analysis = analyze_experiment(GASP, experiment, settings_file=file, clock=clock)
    assert analysis.result.across_cells == (
        "speech_gini_per_consultation",
        "alert_exposure",
        "waiting_share",
    )
    assert "alert_exposure_baseline" in rows(analysis.tables["cells"])[0]
    table = rows(analysis.tables["cell_differences"])
    assert {row["metric"] for row in table} == set(analysis.result.across_cells)
    # The exposure to the proxy has no value without proxy, and is compared in GASP.
    exposure = {
        (row["condition"], row["comparison"]): row
        for row in table
        if row["metric"] == "alert_exposure"
    }
    assert exposure["control", "level"]["pairs"] == "0"
    assert exposure["gasp", "level"]["pairs"] == "3"
    names = {figure.name for figure in analysis.figures}
    assert {"across_alert_exposure.png", "across_waiting_share.png"} <= names
    assert "across_participation.png" not in names


def test_the_exposure_to_the_proxy_is_not_drawn_against_the_control(experiment: Path) -> None:
    from gasp_sim.viz.figures import _single

    analysis = analyze_experiment(GASP, experiment, figures=False, clock=clock)
    assert not _single(analysis.result, 0, "alert_exposure")
    assert _single(analysis.result, 0, "participation")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("analysis: {member_groups: {a: [0]}}\n", "without analysis: above them"),
        ("member_groups: {a: [0]}\nmember_groups: {b: [1]}\n", "member_groups"),
        ("member_groups: {a: [-1]}\n", "members are numbered from 0"),
        ("colour: blue\n", "colour: Extra inputs are not permitted"),
        ("[1, 2]\n", "must be a group of settings"),
        ("member_groups: {a: [9]}\n", "'a' names members that are in no run: 9"),
        (
            "cell_metrics: [expression_rate]\n",
            r"cell_metrics: 'expression_rate' is not a metric of model 'GASP' with one value",
        ),
    ],
)
def test_files_of_settings_that_are_refused(
    experiment: Path, tmp_path: Path, text: str, message: str
) -> None:
    with pytest.raises(AnalysisError, match=message):
        analyze_experiment(GASP, experiment, settings_file=settings_file(tmp_path, text))


def test_a_file_of_settings_that_cannot_be_read(experiment: Path, tmp_path: Path) -> None:
    with pytest.raises(AnalysisError, match="cannot read"):
        analyze_experiment(GASP, experiment, settings_file=tmp_path / "missing.yaml")


def test_groups_need_the_traits_of_the_members(experiment: Path, tmp_path: Path) -> None:
    copy = Path(shutil.copytree(experiment, tmp_path / "old"))
    (copy / "summary" / "agents.csv").unlink()
    with pytest.raises(AnalysisError, match="no summary 'agents' of the traits"):
        analyze_experiment(GASP, copy, settings_file=settings_file(tmp_path, GROUPS), figures=False)


def test_groups_need_a_model_that_describes_its_members(tmp_path: Path) -> None:
    toy = ModelDefinition(
        name="toy chatter",
        schema=ToyConfig,
        registry=default_registry,
        build=lambda loaded: build(loaded).simulation,
        tables=TABLES,
        summaries=SUMMARIES,
        headline=(("run", "consultations"),),
    )
    folder = run(
        tmp_path,
        toy,
        "name: toy\nbase: base.yaml\nseeds: [1]\n"
        "conditions: {low: {}, high: {speaking_rule: {type: constant, probability: 0.9}}}\n",
        "seed: 42\nhours: 1\nn_agents: 3\n",
    )
    with pytest.raises(AnalysisError, match="model 'toy chatter' does not describe its members"):
        analyze_experiment(
            toy, folder, settings_file=settings_file(tmp_path, "member_groups: {a: [0]}\n")
        )


def test_a_group_whose_members_change_between_cells_is_noted(tmp_path: Path) -> None:
    profile = "{extraversion: 0.5, agreeableness: 0.5, neuroticism: 0.5}"
    other = "{extraversion: 0.9, agreeableness: 0.5, neuroticism: 0.5}"
    folder = run(
        tmp_path,
        GASP,
        "name: teams\nbase: base.yaml\nseeds: [1, 2]\n"
        "conditions: {control: {proxy: none}, gasp: {}}\n"
        "grid:\n  team:\n    labels: [neutral, extraverted]\n    set:\n"
        f"      - personality: {{type: listed, profiles: [{profile}, {profile}, {profile}]}}\n"
        f"      - personality: {{type: listed, profiles: [{other}, {profile}, {profile}]}}\n"
        "recording: {window_hours: 0.5}\n"
        "analysis: {reference_cell: {team: neutral}}\n",
        "preset: article\nseed: 42\nhours: 2\nteam_size: 3\n",
    )
    file = settings_file(tmp_path, "member_groups: {changed: [0], same: [1, 2]}\n")
    analysis = analyze_experiment(GASP, folder, settings_file=file, figures=False, clock=clock)
    table = rows(analysis.tables["member_cell_differences"])
    assert {row["pairs"] for row in table if row["group"] == "changed"} == {"0"}
    same = [row for row in table if row["group"] == "same" and row["scale"] == "absolute"]
    assert {row["pairs"] for row in same} == {"2"}
    assert any("no member of 'changed' is the same person" in note for note in analysis.notes)
