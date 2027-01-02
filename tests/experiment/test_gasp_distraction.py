"""Time at work lost to the proxy, in whole runs (ADR-0034)."""

import csv
import math
from pathlib import Path
from typing import Any

import pytest

from gasp_sim.api import GASP, run_single

WORK = "preset: work\nseed: 3\ndays: 10\n"
PARTICIPATION = {"type": "gasp", "trigger": {"type": "participation", "threshold": 0.5}}
TICKS = 960
Rows = list[dict[str, str]]


def run(text: str, directory: Path, name: str = "x", **overrides: Any) -> Path:
    loaded = GASP.parse(text, overrides=[overrides] if overrides else ())
    return run_single(GASP, loaded, directory, run_id=name).path


def rows(path: Path, name: str) -> Rows:
    with (path / f"{name}.csv").open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def shares(alert: float, reward: float) -> dict[str, Any]:
    return {"distraction": {"type": "share", "alert_share": alert, "reward_share": reward}}


def completed(path: Path) -> int:
    return sum(int(row["completed"]) for row in rows(path, "summary/work"))


@pytest.mark.parametrize(("alert", "reward"), [(0.05, 0.05), (0.3, 0.0), (0.0, 0.3)])
def test_the_time_lost_is_that_spent_with_the_dog_awake(
    alert: float, reward: float, tmp_path: Path
) -> None:
    """Worked out again from the consultations: what was seen holds until the next one."""
    path = run(WORK, tmp_path, proxy=PARTICIPATION, reactions=shares(alert, reward))
    members = rows(path, "summary/agents")
    consultations = rows(path, "tables/consultations")
    for member, work in zip(members, rows(path, "summary/work"), strict=True):
        mine = [row for row in consultations if row["agent"] == member["agent"]]
        ticks = [int(row["tick"]) for row in mine]
        # The team works before it consults: what is seen at t counts from t + 1.
        lengths = [end - start for start, end in zip(ticks, [*ticks[1:], TICKS - 1], strict=True)]
        lost = math.fsum(
            length
            * (
                alert * float(member["proxy_sensitivity"]) * (row["alert_seen"] == "true")
                + reward * float(member["reward_sensitivity"]) * (row["reward_seen"] == "true")
            )
            for length, row in zip(lengths, mine, strict=True)
        )
        assert lost > 1
        assert float(work["distracted_hours"]) == pytest.approx(math.floor(lost) / 12)


def test_nothing_is_lost_without_the_dog_or_while_it_sleeps(tmp_path: Path) -> None:
    control = run(WORK, tmp_path, "control", proxy="none")
    never_awake = {"type": "gasp", "trigger": {"type": "silence", "silence_hours": 79}}
    asleep = run(WORK, tmp_path, "asleep", proxy=never_awake)
    for path in (control, asleep):
        assert {float(row["distracted_hours"]) for row in rows(path, "summary/work")} == {0.0}


def test_the_more_distracting_the_dog_the_less_gets_done(tmp_path: Path) -> None:
    done = [
        completed(
            run(WORK, tmp_path, f"{share}", proxy=PARTICIPATION, reactions=shares(share, share))
        )
        for share in (0.0, 0.3, 1.0)
    ]
    assert done[0] > done[1] > done[2]


def test_the_tasks_say_when_the_time_was_lost(tmp_path: Path) -> None:
    path = run(WORK, tmp_path, proxy=PARTICIPATION)
    tasks = rows(path, "tables/tasks")
    for row in rows(path, "summary/work"):
        mine = [float(task["distracted_hours"]) for task in tasks if task["agent"] == row["agent"]]
        assert float(row["distracted_hours"]) == pytest.approx(math.fsum(mine))
    for task in tasks:
        spent = sum(
            float(task[name])
            for name in ("worked_hours", "blocked_hours", "helping_hours", "distracted_hours")
        )
        last = int(task["tick"]) + (task["status"] != "ongoing")
        assert spent == pytest.approx((last - int(task["started_tick"])) / 12)


def test_distraction_changes_nothing_without_tasks(tmp_path: Path) -> None:
    text = "seed: 2\ndays: 3\n"
    plain = run(text, tmp_path / "plain", proxy=PARTICIPATION)
    other = run(text, tmp_path / "other", proxy=PARTICIPATION, reactions=shares(1.0, 1.0))
    for file in sorted(plain.rglob("*.csv")):
        assert (other / file.relative_to(plain)).read_bytes() == file.read_bytes()


def test_an_experiment_can_vary_the_shares_of_the_preset() -> None:
    loaded = GASP.parse(WORK, overrides=[{"reactions.distraction.alert_share": 0.2}])
    assert loaded.resolved()["reactions"]["distraction"] == {
        "type": "share",
        "alert_share": 0.2,
        "reward_share": 0.05,
    }
