"""Work linked to speech in whole runs: requests, answers, their effects (ADR-0032)."""

import csv
import math
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from gasp_sim.api import GASP, ConfigError, run_single
from gasp_sim.core.context import StepContext
from gasp_sim.experiment.gasp import build_model
from gasp_sim.model.distributions import ConstantDistribution
from gasp_sim.model.intentions import (
    ConsultationLifetime,
    MessageType,
    WorkEventSource,
    problems_with_events,
)
from gasp_sim.model.model import GaspModel
from gasp_sim.model.observations import Consulted

WORK = "preset: work\nseed: 3\ndays: 10\n"
#: Nobody ever writes.
MUTE = {"expression": {"type": "logistic", "intercept": -100.0}}
Rows = list[dict[str, str]]


def run(text: str, directory: Path, name: str = "x", **overrides: Any) -> Path:
    loaded = GASP.parse(text, overrides=[overrides] if overrides else ())
    return run_single(GASP, loaded, directory, run_id=name).path


def rows(path: Path, name: str) -> Rows:
    with (path / f"{name}.csv").open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


@pytest.fixture(scope="module")
def recorded(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return run(WORK, tmp_path_factory.mktemp("work"))


def competences(path: Path) -> dict[str, float]:
    return {row["agent"]: float(row["competence"]) for row in rows(path, "summary/agents")}


def test_every_request_comes_from_a_blocked_member(recorded: Path) -> None:
    messages = rows(recorded, "tables/messages")
    asked = {
        (row["sender"], row["tick"]) for row in messages if row["message_type"] == "help_request"
    }
    tasks = [row for row in rows(recorded, "tables/tasks") if row["asked_tick"]]
    assert asked and asked == {(row["agent"], row["asked_tick"]) for row in tasks}
    for row in tasks:
        assert int(row["blocked_tick"]) <= int(row["asked_tick"])
        delay = (int(row["asked_tick"]) - int(row["blocked_tick"])) / 12
        assert float(row["hours_to_request"]) == pytest.approx(delay)


def test_every_answer_replies_to_an_earlier_request_of_a_less_competent_member(
    recorded: Path,
) -> None:
    messages = {row["message"]: row for row in rows(recorded, "tables/messages")}
    competence = competences(recorded)
    answers = [row for row in messages.values() if row["message_type"] == "help_response"]
    assert answers
    assert all(row["reply_to"] == "" for row in messages.values() if row not in answers)
    for row in answers:
        request = messages[row["reply_to"]]
        assert request["message_type"] == "help_request"
        assert int(request["tick"]) < int(row["tick"])
        assert competence[row["sender"]] > competence[request["sender"]]
    once = Counter((row["sender"], row["reply_to"]) for row in answers)
    assert set(once.values()) == {1}


def test_help_comes_from_an_answer_to_the_request(recorded: Path) -> None:
    messages = rows(recorded, "tables/messages")
    requests = {
        (row["sender"], row["tick"]): row["message"]
        for row in messages
        if row["message_type"] == "help_request"
    }
    helped = [row for row in rows(recorded, "tables/tasks") if row["helped_tick"]]
    assert helped
    for row in helped:
        request = requests[row["agent"], row["asked_tick"]]
        (answer,) = [
            item
            for item in messages
            if item["reply_to"] == request and item["sender"] == row["helper"]
        ]
        # Read at the next consultation of the asker, half an hour later at most.
        assert 0 < int(row["helped_tick"]) - int(answer["tick"]) <= 6
        assert float(row["gap_after_help"]) < float(row["gap"])


def test_every_hour_is_worked_blocked_spent_helping_or_lost(recorded: Path) -> None:
    summary = rows(recorded, "summary/work")
    tasks = rows(recorded, "tables/tasks")
    messages = rows(recorded, "tables/messages")
    for row in summary:
        kinds = ("worked_hours", "blocked_hours", "helping_hours", "distracted_hours")
        hours = sum(float(row[name]) for name in kinds)
        assert hours == pytest.approx(80.0)
        mine = [task for task in tasks if task["agent"] == row["agent"]]
        assert int(row["requests"]) == sum(task["asked_tick"] != "" for task in mine)
        assert int(row["helped"]) == sum(task["helped_tick"] != "" for task in mine)
        answers = [
            item for item in messages if item["sender"] == row["agent"] and item["reply_to"] != ""
        ]
        assert int(row["answers"]) == len(answers)
        # A quarter of an hour each; the last one may be cut by the end of the run.
        assert len(answers) / 4 - 0.25 <= float(row["helping_hours"]) <= len(answers) / 4
    assert sum(int(row["helped"]) for row in summary) > 0


def test_a_blockage_gives_one_intention_and_all_intentions_are_accounted_for(
    recorded: Path,
) -> None:
    intentions = rows(recorded, "tables/intentions")
    blocked = [row for row in rows(recorded, "tables/tasks") if row["blocked_tick"]]
    asking = [row for row in intentions if row["message_type"] == "help_request"]
    # Less than one per blockage: the way out may be found before the next consultation.
    assert len(asking) <= len(blocked)
    assert {row["status"] for row in asking} <= {"expressed", "resolved", "pending"}
    assert "resolved" in {row["status"] for row in asking}
    for row in rows(recorded, "summary/types"):
        mine = [item for item in intentions if item["message_type"] == row["message_type"]]
        assert int(row["resolved"]) == sum(item["status"] == "resolved" for item in mine)
        assert int(row["intentions"]) == len(mine)
        ended = [item for item in mine if item["status"] != "pending"]
        silent = sum(item["status"] != "expressed" for item in ended) / len(ended)
        assert float(row["silence_share"]) == pytest.approx(silent)


def test_finished_tasks_give_the_status_updates(recorded: Path) -> None:
    ended = {
        (row["agent"], int(row["tick"]))
        for row in rows(recorded, "tables/tasks")
        if row["status"] != "ongoing"
    }
    news = [
        row for row in rows(recorded, "tables/intentions") if row["message_type"] == "status_update"
    ]
    assert news
    for row in news:
        created = int(row["created_tick"])
        assert any((row["agent"], created - age) in ended for age in range(6))


def test_a_silent_team_gets_no_help(tmp_path: Path) -> None:
    silent = run(WORK, tmp_path, "silent", proxy="none", **MUTE)
    alone = run(
        WORK.replace("work", "intentions"), tmp_path, "alone", proxy="none", tasks="competence_gap"
    )
    assert rows(silent, "tables/messages") == []
    # Without a word, work goes on exactly as if it were not linked to speech.
    assert (silent / "tables/tasks.csv").read_text(encoding="utf-8").replace("silent", "x") == (
        alone / "tables/tasks.csv"
    ).read_text(encoding="utf-8").replace("alone", "x")


def test_the_same_seed_gives_the_same_run(tmp_path: Path, recorded: Path) -> None:
    again = run(WORK, tmp_path)
    for file in sorted(recorded.rglob("*.csv")):
        assert (again / file.relative_to(recorded)).read_bytes() == file.read_bytes()


def test_the_order_in_which_members_consult_has_no_effect(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """All members of a tick decide from the same frozen state (ADR-0007)."""
    before = [
        run(f"preset: work\nseed: {seed}\ndays: 5\n", tmp_path, f"a{seed}") for seed in range(5)
    ]
    in_order = StepContext.events_of_type

    def reverse(self: StepContext, kind: type[Any]) -> tuple[Any, ...]:
        return tuple(reversed(tuple(in_order(self, kind))))

    monkeypatch.setattr(StepContext, "events_of_type", reverse)
    for seed, path in enumerate(before):
        after = run(f"preset: work\nseed: {seed}\ndays: 5\n", tmp_path, f"b{seed}")
        for file in ("summary/work", "summary/agent_run", "tables/tasks", "tables/climate"):
            left, right = rows(path, file), rows(after, file)
            for row in (*left, *right):
                del row["run_id"]
            assert left == right, (seed, file)


def test_the_members_and_their_tasks_are_the_same_with_and_without_the_proxy(
    tmp_path: Path,
) -> None:
    trigger = {"type": "gasp", "trigger": {"type": "participation", "threshold": 0.5}}
    control = run(WORK, tmp_path, "control", proxy="none")
    gasp = run(WORK, tmp_path, "gasp", proxy=trigger)
    assert competences(control) == competences(gasp)
    difficulty = [
        {row["task"]: row["difficulty"] for row in rows(path, "tables/tasks")}
        for path in (control, gasp)
    ]
    common = difficulty[0].keys() & difficulty[1].keys()
    assert len(common) > 50
    assert all(difficulty[0][task] == difficulty[1][task] for task in common)
    # The proxy changes speech, and through it the work.
    assert rows(control, "summary/work") != rows(gasp, "summary/work")


def test_the_work_preset_combines_with_a_setting_and_a_stationary_start(tmp_path: Path) -> None:
    text = "preset: [article, work]\nseed: 1\ninitial_intentions: stationary\n"
    path = run(text, tmp_path)
    intentions = rows(path, "tables/intentions")
    before = {row["message_type"] for row in intentions if int(row["created_tick"]) < 0}
    # Work has not begun before the start: it cannot have given anything to say.
    assert before and before <= {"disagreement", "question", "socio_emotional"}


@pytest.mark.parametrize(
    "setting",
    [
        "reading: {type: last_messages, messages: 50, max_hours: 8}\n",
        "reading: unread\n",
        "expression_policy: gate_then_choose\n",
        "tasks: {type: competence_gap, assignment: individual, help: {type: more_competent, "
        "helping_hours: 0}}\n",
    ],
)
def test_work_runs_with_other_components(setting: str, tmp_path: Path) -> None:
    path = run(WORK + setting, tmp_path)
    assert sum(int(row["helped"]) for row in rows(path, "summary/work")) > 0


# --------------------------------------------------------------------------- baseline of speech


def test_the_average_member_speaks_at_about_38_percent_of_their_consultations() -> None:
    """The benchmark of the speech models (ADR-0022), measured on simulated runs.

    Safety, propensity, fear and climate at their average; how often work gives something to
    say depends on the whole team, so there is no exact value as for the other presets.
    """
    average = {
        "proxy": "none",
        "psychological_safety": {"type": "constant", "value": 0.5},
        "personality": "fixed",
        "expression": {"climate_weight": 0.0},
    }
    spoke: list[bool] = []
    for seed in range(1, 61):
        loaded = GASP.parse(f"preset: work\nseed: {seed}\ndays: 10\n", overrides=[average])
        simulation = build_model(loaded).simulation
        simulation.bus.subscribe(Consulted, lambda item: spoke.append(item.spoke))
        simulation.run(960)
    assert len(spoke) == 60 * 8 * 160
    assert sum(spoke) / len(spoke) == pytest.approx(1 / (1 + math.exp(0.5)), abs=0.005)


# --------------------------------------------------------------------------- configuration errors


def types(text: str) -> str:
    return f"seed: 1\ndays: 1\ntasks: competence_gap\nmessage_types: {{{text}}}\n"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            "preset: work\nseed: 1\ndays: 1\ntasks: none\n",
            "message_types → help_request → source: the source 'blocked' needs tasks",
        ),
        (
            types("a: {domain: task, source: {type: rate, per_hour: 1}, lifetime: until_resolved}"),
            "message_types → a → lifetime: nothing ever settles an intention of the source 'rate'",
        ),
        (
            types("a: {domain: task, source: task_finished, lifetime: until_resolved}"),
            "message_types → a → lifetime: nothing ever settles",
        ),
        (
            types("a: {domain: task, source: blocked}, b: {domain: task, source: blocked}"),
            "message_types → b → source: the source 'blocked' is already that of 'a'",
        ),
    ],
)
def test_sources_of_work_that_make_no_sense_are_refused(text: str, message: str) -> None:
    with pytest.raises(ConfigError) as caught:
        GASP.parse(text)
    assert message in str(caught.value)


def test_answers_without_requests_are_warned_about() -> None:
    loaded = GASP.parse(types("a: {domain: task, source: request_read}"))
    (warning,) = loaded.warnings
    assert warning.path == ("message_types", "a", "source")
    assert "no type of message asks for help" in warning.message


# --------------------------------------------------------------------------- without a file


def test_the_model_itself_refuses_sources_of_work_without_tasks() -> None:
    config = {"domain": "task", "source": "task_finished", "lifetime": "consultation"}
    loaded = GASP.parse(WORK, overrides=[{"message_types": {"news": config}}])
    model = build_model(loaded)
    with pytest.raises(ValueError, match=r"'news': the source 'task_finished' needs tasks"):
        GaspModel(
            team_size=3,
            seed=1,
            safety=ConstantDistribution(0.5),
            rhythm=model.rhythm,
            reading=model.reading,
            perception=model.perception,
            climate_rule=model.climate_rule,
            expression=model.expression,
            message_types=model.message_types,
        )


def test_an_unknown_event_of_an_extension_is_an_error() -> None:
    lifetime = ConsultationLifetime()
    wrong = MessageType("news", "task", WorkEventSource("lunch"), lifetime, "lunch", "consultation")
    assert problems_with_events([wrong], working=True) == [
        ("news", "source", "unknown event of the work 'lunch'")
    ]
