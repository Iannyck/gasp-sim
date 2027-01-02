"""Simulated work in whole runs: it changes nothing else, and its outputs (ADR-0031)."""

import csv
from pathlib import Path
from typing import Any

import pytest

from gasp_sim.api import GASP, run_single

#: Files that describe work, or that have a column about it.
OF_WORK = {"tables/tasks.csv", "summary/work.csv", "tables/agents.csv", "summary/agents.csv"}


def run(text: str, directory: Path, name: str, **overrides: Any) -> Path:
    loaded = GASP.parse(text, overrides=[overrides] if overrides else ())
    return run_single(GASP, loaded, directory, run_id=name).path


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def outputs(path: Path) -> dict[str, bytes]:
    return {
        file.relative_to(path).as_posix(): file.read_bytes() for file in sorted(path.rglob("*.csv"))
    }


@pytest.mark.parametrize("assignment", ["in_order", "by_competence", "individual"])
@pytest.mark.parametrize(
    "setting",
    [
        "seed: 5\ndays: 3\n",
        "seed: 5\ndays: 3\ninitial_intentions: stationary\nproxy: {type: gasp, trigger: "
        "participation}\n",
        "preset: [article, two_stage]\nseed: 5\n",
        "seed: 5\ndays: 3\nproxy: none\n",
    ],
)
def test_work_changes_nothing_that_members_say(
    setting: str, assignment: str, tmp_path: Path
) -> None:
    without = outputs(run(setting, tmp_path / "without", "x"))
    tasks = {"type": "competence_gap", "assignment": assignment}
    with_tasks = outputs(run(setting, tmp_path / "with", "x", tasks=tasks))
    assert with_tasks.keys() == without.keys()
    changed = {name for name in without if without[name] != with_tasks[name]}
    assert changed == OF_WORK
    # The members are the same people; only their competence is new.
    for file in ("tables/agents.csv", "summary/agents.csv"):
        before = rows(tmp_path / "without" / "x" / file)
        after = rows(tmp_path / "with" / "x" / file)
        assert [row.pop("competence") for row in before] == [""] * len(before)
        assert all(0 <= float(row.pop("competence")) <= 1 for row in after)
        assert after == before


def test_without_tasks_the_tables_of_work_are_empty(tmp_path: Path) -> None:
    path = run("seed: 1\ndays: 1\n", tmp_path, "x")
    assert rows(path / "tables" / "tasks.csv") == []
    assert rows(path / "summary" / "work.csv") == []


def test_the_summary_of_work_adds_up_the_tasks(tmp_path: Path) -> None:
    path = run("seed: 3\ndays: 10\ntasks: competence_gap\n", tmp_path, "x")
    tasks = rows(path / "tables" / "tasks.csv")
    summary = rows(path / "summary" / "work.csv")
    assert [row["agent"] for row in summary] == [str(agent) for agent in range(8)]
    for row in summary:
        mine = [task for task in tasks if task["agent"] == row["agent"]]
        for status in ("completed", "failed", "ongoing"):
            assert int(row[status]) == sum(task["status"] == status for task in mine)
        assert int(row["blockages"]) == sum(task["blocked_tick"] != "" for task in mine)
        kinds = ("worked_hours", "blocked_hours", "distracted_hours")
        assert sum(float(row[kind]) for kind in kinds) == pytest.approx(80.0)
        assert float(row["mean_gap"]) == pytest.approx(
            sum(float(task["gap"]) for task in mine) / len(mine)
        )


def test_work_goes_on_from_one_day_to_the_next(tmp_path: Path) -> None:
    path = run("seed: 3\ndays: 4\ntasks: competence_gap\n", tmp_path, "x")
    tasks = rows(path / "tables" / "tasks.csv")
    assert any(int(task["started_tick"]) // 96 < int(task["tick"]) // 96 for task in tasks)


def test_without_distraction_the_proxy_changes_work_through_speech_only(tmp_path: Path) -> None:
    # These tasks are not linked to speech: nothing is left that could change them.
    text = "seed: 3\ndays: 5\ntasks: competence_gap\n"
    control = run(text, tmp_path / "control", "x", proxy="none")
    shares = {"type": "share", "alert_share": 0.0, "reward_share": 0.0}
    gasp = run(text, tmp_path / "gasp", "x", reactions={"distraction": shares})
    for file in ("tables/tasks.csv", "summary/work.csv"):
        assert (control / file).read_bytes() == (gasp / file).read_bytes()
