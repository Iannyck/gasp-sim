"""The gain related to the composition of the teams, and why rows have no pair (ADR-0028)."""

import csv
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest

from gasp_sim.analysis.composition import descriptor_names
from gasp_sim.analysis.core import AnalysisError
from gasp_sim.experiment.analyze import analyze_experiment
from gasp_sim.experiment.batch import load_experiment, run_experiment
from gasp_sim.experiment.gasp import GASP

MOMENT = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
TRAITS = ["extraversion", "agreeableness", "neuroticism", "psychological_safety"]


def clock() -> datetime:
    return MOMENT


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.fixture(scope="module")
def experiment(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Teams of four members drawn at random, on a grid of two cells."""
    folder = tmp_path_factory.mktemp("composition")
    (folder / "base.yaml").write_text(
        "preset: article\nseed: 42\nhours: 3\nteam_size: 4\npersonality: big_five\n",
        encoding="utf-8",
    )
    (folder / "experiment.yaml").write_text(
        "name: composition\nbase: base.yaml\nseeds: {first: 1, count: 12}\n"
        "conditions: {control: {proxy: none}, gasp: {}}\n"
        "grid: {reactions.courage.weight: [0.2, 0.4]}\n"
        "recording: {window_hours: 0.5}\n"
        "analysis: {reference_cell: {reactions.courage.weight: 0.2}}\n",
        encoding="utf-8",
    )
    loaded = load_experiment(folder / "experiment.yaml")
    return run_experiment(GASP, loaded, folder / "out", jobs=1, clock=clock).path


SETTINGS = (
    "composition:\n"
    "  traits: [extraversion, agreeableness, neuroticism, psychological_safety]\n"
    "  responses: [participation, speech_gini]\n"
    "  models:\n"
    "    means: [agreeableness_mean, extraversion_mean, psychological_safety_mean]\n"
    "    spread: [agreeableness_sd]\n"
)


def analyse(experiment: Path, tmp_path: Path, text: str = SETTINGS):  # type: ignore[no-untyped-def]
    file = tmp_path / "settings.yaml"
    file.write_text(text, encoding="utf-8")
    return analyze_experiment(GASP, experiment, settings_file=file, figures=False, clock=clock)


def test_teams_are_described_in_every_cell(experiment: Path, tmp_path: Path) -> None:
    analysis = analyse(experiment, tmp_path)
    teams = rows(analysis.tables["team_descriptors"])
    assert len(teams) == 2 * 12
    assert list(teams[0])[:6] == [
        "cell",
        "reactions.courage.weight",
        "repetition",
        "seed",
        "same_traits",
        "extraversion_mean",
    ]
    assert list(teams[0])[-4:] == [
        "participation_control",
        "speech_gini_control",
        "participation_gain_gasp",
        "speech_gini_gain_gasp",
    ]
    assert set(descriptor_names(TRAITS)) <= set(teams[0])
    # The same teams in both cells: the grid changes courage, not the members.
    first = [row for row in teams if row["cell"] == "0"]
    second = [row for row in teams if row["cell"] == "1"]
    assert [row["agreeableness_mean"] for row in first] == [
        row["agreeableness_mean"] for row in second
    ]
    assert {row["same_traits"] for row in teams} == {"true"}
    # The mean gain is the paired difference of the analysis.
    paired = next(
        row
        for row in analysis.result.paired
        if row.cell == 1 and row.metric == "participation" and row.group == ""
    )
    gains = [float(row["participation_gain_gasp"]) for row in second]
    assert sum(gains) / len(gains) == pytest.approx(paired.difference.mean)


def test_correlations_and_models(experiment: Path, tmp_path: Path) -> None:
    analysis = analyse(experiment, tmp_path)
    correlations = rows(analysis.tables["composition_correlations"])
    # Two cells, two responses, a level and a gain, 24 descriptors.
    assert len(correlations) == 2 * 2 * 2 * 24
    assert {row["teams"] for row in correlations} == {"12"}
    effects = rows(analysis.tables["composition_effects"])
    assert len(effects) == 2 * 2 * 2 * (4 + 2)
    means = [
        row
        for row in effects
        if (row["cell"], row["model"], row["response"], row["comparison"])
        == ("1", "means", "participation", "gain")
    ]
    assert [row["term"] for row in means] == [
        "intercept",
        "agreeableness_mean",
        "extraversion_mean",
        "psychological_safety_mean",
    ]
    assert {(row["teams"], row["excluded_teams"], row["status"]) for row in means} == {
        ("12", "0", "ok")
    }
    assert means[0]["coefficient_per_sd"] == "" and means[0]["vif"] == ""
    assert float(means[1]["ci_low"]) < float(means[1]["coefficient"]) < float(means[1]["ci_high"])
    manifest = json.loads((analysis.path / "manifest.json").read_text(encoding="utf-8"))
    report = manifest["members"]["composition"]
    assert report["responses"] == ["participation", "speech_gini"]
    assert report["teams"] == 24
    for name in ("team_descriptors", "composition_correlations", "composition_effects"):
        assert set(manifest["tables"][name]["columns"]) == set(rows(analysis.tables[name])[0])
    assert analysis.changed == ("figures", "composition")


def test_the_primary_metric_is_the_response_by_default(experiment: Path, tmp_path: Path) -> None:
    analysis = analyse(experiment, tmp_path, "composition: {traits: [agreeableness]}\n")
    assert "composition_effects" not in analysis.tables
    assert {row["response"] for row in rows(analysis.tables["composition_correlations"])} == {
        "participation"
    }


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            "composition: {traits: [courage]}\n",
            r"traits: 'courage' is not a column of the summary of the members \(columns: ",
        ),
        (
            "composition: {traits: [agreeableness], responses: [expression_rate]}\n",
            "responses: 'expression_rate' is not a metric of model 'GASP' with one value",
        ),
    ],
)
def test_compositions_that_are_refused_create_no_analysis(
    experiment: Path, tmp_path: Path, text: str, message: str
) -> None:
    before = sorted(experiment.glob("analysis-*"))
    with pytest.raises(AnalysisError, match=message):
        analyse(experiment, tmp_path, text)
    assert sorted(experiment.glob("analysis-*")) == before


def test_groups_that_are_refused_create_no_analysis(experiment: Path, tmp_path: Path) -> None:
    before = sorted(experiment.glob("analysis-*"))
    with pytest.raises(AnalysisError, match="names members that are in no run: 9"):
        analyse(experiment, tmp_path, "member_groups: {a: [9]}\n")
    assert sorted(experiment.glob("analysis-*")) == before


def test_composition_needs_the_traits_of_the_members(experiment: Path, tmp_path: Path) -> None:
    copy = Path(shutil.copytree(experiment, tmp_path / "old"))
    (copy / "summary" / "agents.csv").unlink()
    with pytest.raises(AnalysisError, match="composition: the experiment has no summary 'agents'"):
        analyse(copy, tmp_path, "composition: {traits: [agreeableness]}\n")


def test_rows_without_pair_say_why(experiment: Path, tmp_path: Path) -> None:
    analysis = analyse(
        experiment,
        tmp_path,
        "cell_metrics: [participation, alert_exposure]\n"
        "member_groups: {first: [0]}\nmember_contrasts: []\n",
    )
    reasons = {
        (row["metric"], row["condition"], row["comparison"]): row["reason"]
        for row in rows(analysis.tables["cell_differences"])
    }
    assert reasons["alert_exposure", "control", "level"] == "no value in control"
    assert reasons["alert_exposure", "gasp", "gain"] == "no value in control"
    assert reasons["alert_exposure", "gasp", "level"] == ""
    assert reasons["participation", "control", "level"] == ""
    assert {row["reason"] for row in rows(analysis.tables["member_cell_differences"])} <= {
        "",
        "no member with a value in every run",
    }


def test_a_failed_run_is_a_reason(experiment: Path, tmp_path: Path) -> None:
    copy = Path(shutil.copytree(experiment, tmp_path / "failed"))
    runs = rows(copy / "runs.csv")
    for run in runs:
        if run["condition"] == "control" and run["cell"] == "1":
            manifest = copy / "runs" / run["run_id"] / "manifest.json"
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["status"] = "failed"
            manifest.write_text(json.dumps(data), encoding="utf-8")
    text = (copy / "runs.csv").read_text(encoding="utf-8")
    lines = text.splitlines()
    header = lines[0].split(",")
    status = header.index("status")
    fixed = [lines[0]]
    for line in lines[1:]:
        cells = line.split(",")
        if cells[header.index("condition")] == "control" and cells[header.index("cell")] == "1":
            cells[status] = "failed"
        fixed.append(",".join(cells))
    (copy / "runs.csv").write_text("\n".join(fixed) + "\n", encoding="utf-8")
    analysis = analyze_experiment(GASP, copy, figures=False, clock=clock)
    reasons = {
        (row["metric"], row["condition"], row["comparison"]): row["reason"]
        for row in rows(analysis.tables["cell_differences"])
    }
    assert reasons["participation", "control", "level"] == "no completed run of control"
