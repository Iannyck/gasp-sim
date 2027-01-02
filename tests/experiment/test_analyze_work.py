"""Work compared between conditions, and summaries an experiment does not have (ADR-0033)."""

import csv
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest

from gasp_sim.analysis.core import AnalysisError
from gasp_sim.experiment.analyze import ExperimentAnalysis, analyze_experiment
from gasp_sim.experiment.batch import load_experiment, run_experiment
from gasp_sim.experiment.gasp import GASP

WORK_METRICS = [
    "tasks_completed_per_member",
    "task_failure_share",
    "blocked_time_share",
    "help_request_share",
    "hours_to_help_request",
    "distracted_time_share",
]
CONDITIONS = (
    "conditions:\n  control: {proxy: none}\n"
    "  mute: {proxy: none, expression.intercept: -100.0}\n  gasp: {}\n"
)


def clock() -> datetime:
    return datetime(2027, 1, 1, 12, 0, tzinfo=UTC)


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def run(folder: Path, base: str, conditions: str = CONDITIONS) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "base.yaml").write_text(base, encoding="utf-8")
    (folder / "experiment.yaml").write_text(
        f"name: small\nbase: base.yaml\nseeds: {{first: 1, count: 3}}\n{conditions}"
        "analysis: {baseline: control}\n",
        encoding="utf-8",
    )
    loaded = load_experiment(folder / "experiment.yaml")
    return run_experiment(GASP, loaded, folder / "out", jobs=1, clock=clock).path


@pytest.fixture(scope="module")
def with_work(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return run(tmp_path_factory.mktemp("work"), "preset: work\nseed: 1\ndays: 5\n")


@pytest.fixture(scope="module")
def without_tasks(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return run(
        tmp_path_factory.mktemp("none"), "preset: intentions\nseed: 1\ndays: 1\nteam_size: 3\n"
    )


@pytest.fixture(scope="module")
def analysed(with_work: Path) -> ExperimentAnalysis:
    return analyze_experiment(GASP, with_work, figures=False, clock=clock)


def manifest(analysis: ExperimentAnalysis) -> dict[str, object]:
    return dict(json.loads((analysis.path / "manifest.json").read_text(encoding="utf-8")))


def copy_as_0_1(folder: Path, target: Path) -> Path:
    """The same experiment as recorded by version 0.1: no work, no status 'resolved'."""
    shutil.copytree(folder, target, ignore=shutil.ignore_patterns("analysis-*"))
    (target / "summary" / "work.csv").unlink()
    file = target / "manifest.json"
    content = json.loads(file.read_text(encoding="utf-8"))
    del content["files"]["summaries"]["work"]
    file.write_text(json.dumps(content), encoding="utf-8")
    types = target / "summary" / "types.csv"
    kept = [{k: v for k, v in row.items() if k != "resolved"} for row in rows(types)]
    with types.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, list(kept[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(kept)
    return target


# --------------------------------------------------------------------------- with work


def test_the_metrics_of_work_are_those_of_the_summary(
    with_work: Path, analysed: ExperimentAnalysis
) -> None:
    work = rows(with_work / "summary" / "work.csv")
    found = {
        (row["run_id"], row["metric"]): row["value"]
        for row in rows(analysed.tables["run_values"])
        if row["metric"] in WORK_METRICS
    }
    for run_id in {row["run_id"] for row in work}:
        mine = [row for row in work if row["run_id"] == run_id]

        def total(*columns: str, mine: list[dict[str, str]] = mine) -> float:
            return sum(float(row[column]) for row in mine for column in columns)

        hours = total("worked_hours", "blocked_hours", "helping_hours", "distracted_hours")
        expected = {
            "tasks_completed_per_member": total("completed") / len(mine),
            "task_failure_share": total("failed") / total("completed", "failed"),
            "blocked_time_share": total("blocked_hours") / hours,
            "distracted_time_share": total("distracted_hours") / hours,
            "help_request_share": total("requests") / total("blockages"),
        }
        for metric, value in expected.items():
            assert float(found[run_id, metric]) == pytest.approx(value)
        delay = found[run_id, "hours_to_help_request"]
        if total("requests"):
            asked = sum(
                float(row["mean_hours_to_request"]) * int(row["requests"])
                for row in mine
                if row["mean_hours_to_request"]
            )
            assert float(delay) == pytest.approx(asked / total("requests"))
        else:
            assert delay == ""
    assert manifest(analysed)["metrics_left_out"] == {}


def test_a_mute_team_never_asks(analysed: ExperimentAnalysis) -> None:
    means = {
        (row["condition"], row["metric"]): row["mean"]
        for row in rows(analysed.tables["condition_means"])
    }
    assert float(means["mute", "help_request_share"]) == 0
    assert means["mute", "hours_to_help_request"] == ""
    assert float(means["mute", "blocked_time_share"]) > float(
        means["control", "blocked_time_share"]
    )


def test_work_recorded_before_the_distraction_is_analysed(
    with_work: Path, analysed: ExperimentAnalysis, tmp_path: Path
) -> None:
    """Without the column, nobody lost any time: it did not exist in the model."""
    old = tmp_path / "old"
    shutil.copytree(with_work, old, ignore=shutil.ignore_patterns("analysis-*"))
    file = old / "summary" / "work.csv"
    kept = [{k: v for k, v in row.items() if k != "distracted_hours"} for row in rows(file)]
    with file.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, list(kept[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(kept)
    analysis = analyze_experiment(GASP, old, figures=False, clock=clock)
    values = rows(analysis.tables["run_values"])
    lost = [row["value"] for row in values if row["metric"] == "distracted_time_share"]
    assert lost and {float(value) for value in lost} == {0.0}


def test_the_silence_share_counts_what_lost_its_point(
    with_work: Path, analysed: ExperimentAnalysis
) -> None:
    summary = {
        (row["run_id"], row["message_type"]): row["silence_share"]
        for row in rows(with_work / "summary" / "types.csv")
    }
    compared = 0
    for row in rows(analysed.tables["run_values"]):
        if row["metric"] == "silence_share" and row["value"]:
            assert float(row["value"]) == pytest.approx(float(summary[row["run_id"], row["group"]]))
            compared += 1
    assert compared > 30


def test_the_work_of_the_members_is_joined_and_compared(analysed: ExperimentAnalysis) -> None:
    members = rows(analysed.tables["members"])
    assert all(row["completed"] != "" and row["competence"] != "" for row in members)
    differences = rows(analysed.tables["member_differences"])
    assert {row["same_traits"] for row in differences} == {"true"}
    for row in differences:
        gap = float(row["completed_condition"]) - float(row["completed_baseline"])
        assert float(row["completed_difference"]) == pytest.approx(gap)
        assert row["blocked_hours_difference"] != ""


def test_work_can_be_compared_across_cells_and_related_to_the_team(
    tmp_path: Path, with_work: Path
) -> None:
    settings = tmp_path / "settings.yaml"
    settings.write_text(
        "member_groups: {first: [0, 1]}\n"
        "composition: {traits: [competence], responses: [tasks_completed_per_member]}\n",
        encoding="utf-8",
    )
    analysis = analyze_experiment(
        GASP, with_work, figures=False, settings_file=settings, clock=clock
    )
    teams = rows(analysis.tables["team_descriptors"])
    assert all(row["tasks_completed_per_member_control"] != "" for row in teams)


# --------------------------------------------------------------------------- without work


def test_without_tasks_nothing_about_work_is_written(without_tasks: Path) -> None:
    analysis = analyze_experiment(GASP, without_tasks, figures=False, clock=clock)
    assert list(manifest(analysis)["metrics_left_out"]) == WORK_METRICS  # type: ignore[call-overload]
    assert analysis.notes == ()  # expected: no need to tell
    for name in ("run_values", "condition_means", "paired_differences"):
        assert not {row["metric"] for row in rows(analysis.tables[name])} & set(WORK_METRICS)
    assert "completed" not in rows(analysis.tables["members"])[0]
    assert "completed_difference" not in rows(analysis.tables["member_differences"])[0]


def test_results_of_version_0_1_are_analysed_and_the_command_tells_what_is_left_out(
    without_tasks: Path, tmp_path: Path
) -> None:
    before = analyze_experiment(GASP, without_tasks, figures=False, clock=clock)
    old = analyze_experiment(
        GASP, copy_as_0_1(without_tasks, tmp_path / "old"), figures=False, clock=clock
    )
    (note,) = old.notes
    assert note.startswith("metrics left out: tasks_completed_per_member, ")
    assert "no summary 'work' (recorded by an earlier version of gasp-sim)" in note
    for name, file in before.tables.items():
        assert old.tables[name].read_bytes() == file.read_bytes(), name


def test_a_summary_that_was_recorded_and_is_gone_is_an_error(
    with_work: Path, tmp_path: Path
) -> None:
    damaged = tmp_path / "damaged"
    shutil.copytree(with_work, damaged, ignore=shutil.ignore_patterns("analysis-*"))
    (damaged / "summary" / "work.csv").unlink()
    with pytest.raises(AnalysisError, match="the summary 'work' is missing"):
        analyze_experiment(GASP, damaged, figures=False, clock=clock)


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        (
            "cell_metrics: [blocked_time_share]\n",
            "cell_metrics: 'blocked_time_share' has no value here: the summary 'work' has no row",
        ),
        (
            "composition: {traits: [extraversion], responses: [help_request_share]}\n",
            "composition: responses: 'help_request_share' has no value here",
        ),
    ],
)
def test_a_metric_of_work_cannot_be_asked_for_without_tasks(
    settings: str, message: str, without_tasks: Path, tmp_path: Path
) -> None:
    file = tmp_path / "settings.yaml"
    file.write_text(settings, encoding="utf-8")
    with pytest.raises(AnalysisError, match=message):
        analyze_experiment(GASP, without_tasks, figures=False, settings_file=file, clock=clock)


def test_tasks_in_one_condition_only(tmp_path: Path) -> None:
    conditions = "conditions:\n  control: {}\n  tasks: {tasks: competence_gap}\n"
    folder = run(tmp_path, "seed: 1\ndays: 2\nteam_size: 3\n", conditions)
    analysis = analyze_experiment(GASP, folder, figures=False, clock=clock)
    found = {
        row["metric"]: row
        for row in rows(analysis.tables["paired_differences"])
        if row["metric"] in WORK_METRICS
    }
    # A value in one condition only: nothing to compare.
    assert list(found) == WORK_METRICS
    assert {row["pairs"] for row in found.values()} == {"0"}
