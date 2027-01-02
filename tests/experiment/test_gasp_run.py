"""Tests of GASP runs: build, tables, summaries, determinism (step 6.1)."""

import csv
import json
import statistics
from pathlib import Path

import pytest

from gasp_sim.api import GASP, Period, run_single
from gasp_sim.experiment.gasp import (
    AgentRunRow,
    AgentRunSummary,
    ParticipationRow,
    ParticipationSummary,
    TypeRunRow,
    TypeRunSummary,
    build_message_types,
    build_model,
)
from gasp_sim.model.intentions import HoursLifetime, RateSource
from gasp_sim.model.observations import (
    AgentDescribed,
    ClimateUpdated,
    Consulted,
    IntentionEnded,
    MessagePosted,
    MessageTypeDescribed,
    ProxyEvaluated,
)
from gasp_sim.model.policies import GateThenChoose


def write(tmp_path: Path, text: str, name: str = "run.yaml") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def test_build_model_uses_every_setting(tmp_path: Path) -> None:
    text = (
        "seed: 5\ndays: 1\nteam_size: 5\nperception: {type: shared}\n"
        "participation_window_hours: 1\ntime: {tick_minutes: 10}\nstream_mode: single\n"
    )
    model = build_model(GASP.load(write(tmp_path, text)))
    assert model.team_size == 5
    assert model.window == 6
    assert model.grid.tick_minutes == 10
    assert model.streams.mode.value == "single"


def test_article_run_is_recorded(tmp_path: Path) -> None:
    loaded = GASP.load(write(tmp_path, "preset: article\nseed: 42\n"))
    result = run_single(GASP, loaded, tmp_path / "out", run_id="article")
    path = result.path
    assert sorted(p.name for p in (path / "tables").iterdir()) == [
        "agents.csv",
        "climate.csv",
        "consultations.csv",
        "intentions.csv",
        "message_types.csv",
        "messages.csv",
        "proxy_states.csv",
        "tasks.csv",
    ]
    assert sorted(p.name for p in (path / "summary").iterdir()) == [
        "agent_run.csv",
        "agents.csv",
        "run.csv",
        "types.csv",
        "windows.csv",
        "work.csv",
    ]
    consultations = rows(path / "tables" / "consultations.csv")
    climate = rows(path / "tables" / "climate.csv")
    messages = rows(path / "tables" / "messages.csv")
    assert len(consultations) == 800
    assert len(climate) == 100
    # The proxy of the article is evaluated at every tick.
    assert len(rows(path / "tables" / "proxy_states.csv")) == 600
    [run] = rows(path / "summary" / "run.csv")
    assert int(run["consultations"]) == 800
    assert int(run["messages"]) == len(messages)
    mean = statistics.fmean(float(row["participation"]) for row in climate)
    assert float(run["mean_participation"]) == pytest.approx(mean)
    assert float(run["climate_at_end"]) == float(climate[-1]["climate"])
    assert dict(result.headline) == {
        "consultations": 800,
        "messages": len(messages),
        "mean_participation": pytest.approx(mean),
    }
    windows = rows(path / "summary" / "windows.csv")
    assert [row["complete"] for row in windows] == ["true"] * 6 + ["false"]
    assert sum(int(row["messages"]) for row in windows) == len(messages)
    # The climate is updated after every cycle of consultations: 16 per day of 8 hours.
    assert [int(row["climate_updates"]) for row in windows] == [16] * 6 + [4]
    assert int(run["climate_updates"]) == len(climate) == 100
    agent_run = rows(path / "summary" / "agent_run.csv")
    assert [row["agent"] for row in agent_run] == [str(agent) for agent in range(8)]
    assert sum(int(row["messages"]) for row in agent_run) == len(messages)
    # The summary 'agents' is the table 'agents' without the time (ADR-0026).
    agents = rows(path / "tables" / "agents.csv")
    assert rows(path / "summary" / "agents.csv") == [
        {key: value for key, value in row.items() if key not in ("tick", "day", "minutes")}
        for row in agents
    ]
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "completed"
    assert manifest["configuration"]["preset"] == "article"
    assert manifest["time"]["hours"] == 50


def test_same_configuration_seed_and_identifier_give_identical_files(tmp_path: Path) -> None:
    path = write(tmp_path, "seed: 7\ndays: 2\n")
    first = run_single(GASP, GASP.load(path), tmp_path / "a", run_id="same")
    second = run_single(GASP, GASP.load(path), tmp_path / "b", run_id="same")
    names = sorted(
        str(item.relative_to(first.path))
        for item in first.path.rglob("*")
        if item.is_file() and item.name != "manifest.json"
    )
    assert len(names) == 15
    for name in names:
        assert (first.path / name).read_bytes() == (second.path / name).read_bytes(), name


def test_participation_summary() -> None:
    summary = ParticipationSummary()
    for agent in range(4):
        summary.observe(
            AgentDescribed(
                0, agent, 0.5, None, None, None, 0.5, 1.0, 1.0, None, 0.5, None, 0.5, None
            )
        )
    empty = next(iter(summary.rows(Period(0, 0, 6))))
    assert empty == ParticipationRow(
        0,
        0,
        0.0,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        0,
    )
    summary.observe(
        Consulted(6, 0, 0, 0, None, 0.4, None, None, None, 0.4, 0.5, True, 1, 1, None, 0.5)
    )
    summary.observe(
        Consulted(6, 1, 0, 0, None, 0.6, None, None, None, 0.6, 0.5, False, 1, 0, None, 0.5)
    )
    summary.observe(MessagePosted(6, 0, 0, "generic", 0, 0.0))
    summary.observe(ClimateUpdated(6, 0.25, 0.45))
    summary.observe(ClimateUpdated(12, 0.75, 0.55))
    summary.observe("ignored")
    row = next(iter(summary.rows(Period(1, 6, 18))))
    assert row == ParticipationRow(
        consultations=2,
        messages=1,
        messages_per_agent=0.25,
        mean_participation=0.5,
        speech_per_consultation=0.5,
        mean_perceived_climate=0.5,
        climate_at_end=0.55,
        mean_decision_climate=0.5,
        consultations_with_alert=None,
        consultations_with_reward=None,
        speech_with_alert=None,
        episodes=None,
        waiting_share=None,
        celebrating_share=None,
        mean_extraversion=None,
        mean_agreeableness=None,
        mean_neuroticism=None,
        climate_updates=2,
    )
    # The climate at the end of a period without update is the last one seen.
    assert next(iter(summary.rows(Period(2, 18, 24)))).climate_at_end == 0.55


def test_participation_summary_gives_the_composition_of_the_team() -> None:
    summary = ParticipationSummary()
    summary.observe(
        AgentDescribed(0, 0, 0.5, None, 0.2, 0.9, 0.2, 0.9, 0.2, 0.3, 0.3, 0.4, 0.4, None)
    )
    summary.observe(
        AgentDescribed(0, 1, 0.5, None, 0.6, 0.5, 0.6, 0.5, 0.6, 0.5, 0.5, 0.6, 0.6, None)
    )
    [row] = summary.rows(Period(0, 0, 6))
    assert row.mean_extraversion == pytest.approx(0.4)
    assert row.mean_agreeableness == pytest.approx(0.7)
    assert row.mean_neuroticism == pytest.approx(0.4)
    # The composition is the same in every period.
    [row] = summary.rows(Period(1, 6, 12))
    assert row.mean_extraversion == pytest.approx(0.4)


def test_participation_summary_with_a_proxy() -> None:
    summary = ParticipationSummary()
    for agent in range(2):
        summary.observe(
            AgentDescribed(
                0, agent, 0.5, None, None, None, 0.5, 1.0, 1.0, None, 0.5, None, 0.5, None
            )
        )
    summary.observe(ProxyEvaluated(0, "napping", False, False, None, False))
    summary.observe(ProxyEvaluated(1, "waiting", True, False, 0, True))
    summary.observe(
        Consulted(1, 0, 0, 0, None, 0.4, True, False, None, 0.6, 0.5, True, 1, 1, None, 0.5)
    )
    summary.observe(
        Consulted(1, 1, 0, 0, None, 0.4, True, False, None, 0.6, 0.5, False, 1, 0, None, 0.5)
    )
    summary.observe(ProxyEvaluated(2, "celebrating", False, True, 0, True))
    summary.observe(
        Consulted(2, 0, 0, 0, None, 0.5, False, True, "author", 0.5, 0.5, False, 1, 0, None, 0.5)
    )
    summary.observe(ProxyEvaluated(3, "waiting", True, False, 1, True))
    [row] = summary.rows(Period(0, 0, 4))
    assert row.consultations_with_alert == 2
    assert row.consultations_with_reward == 1
    assert row.speech_with_alert == 0.5
    assert row.mean_decision_climate == pytest.approx((0.6 + 0.6 + 0.5) / 3)
    assert (row.episodes, row.waiting_share, row.celebrating_share) == (2, 0.5, 0.25)
    # An episode that goes on is not counted again in the next period.
    summary.observe(ProxyEvaluated(4, "waiting", True, False, 1, True))
    [row] = summary.rows(Period(1, 4, 8))
    assert (row.episodes, row.waiting_share, row.consultations_with_alert) == (0, 1.0, 0)
    assert row.speech_with_alert is None


def test_participation_summary_without_members() -> None:
    assert next(iter(ParticipationSummary().rows(Period(0, 0, 1)))).messages_per_agent == 0.0


def test_agent_run_summary() -> None:
    summary = AgentRunSummary()
    for agent in range(3):
        summary.observe(
            AgentDescribed(
                0, agent, 0.5, None, None, None, 0.5, 1.0, 1.0, None, 0.5, None, 0.5, None
            )
        )
    summary.observe(
        Consulted(0, 0, 0, 0, None, 0.5, None, None, None, 0.5, 0.5, True, 1, 1, None, 0.5)
    )
    summary.observe(
        Consulted(6, 0, 0, 0, None, 0.5, None, None, None, 0.5, 0.5, False, 1, 0, None, 0.5)
    )
    summary.observe(
        Consulted(0, 1, 0, 0, None, 0.5, None, None, None, 0.5, 0.5, False, 1, 0, None, 0.5)
    )
    summary.observe(MessagePosted(0, 0, 0, "generic", 0, 0.0))
    summary.observe(ClimateUpdated(0, 0.3, 0.4))
    assert list(summary.rows(Period(0, 0, 12))) == [
        AgentRunRow(0, 2, 1, 0.5, None, None, None, None),
        AgentRunRow(1, 1, 0, 0.0, None, None, None, None),
        AgentRunRow(2, 0, 0, None, None, None, None, None),
    ]


def test_agent_run_summary_with_a_proxy() -> None:
    summary = AgentRunSummary()
    for agent in range(2):
        summary.observe(
            AgentDescribed(
                0, agent, 0.5, None, None, None, 0.5, 1.0, 1.0, None, 0.5, None, 0.5, None
            )
        )
    summary.observe(
        Consulted(0, 0, 0, 0, None, 0.5, True, False, None, 0.7, 0.5, True, 1, 1, None, 0.5)
    )
    summary.observe(
        Consulted(0, 1, 0, 0, None, 0.5, True, False, None, 0.7, 0.5, False, 1, 0, None, 0.5)
    )
    summary.observe(
        Consulted(6, 0, 0, 0, None, 0.5, False, True, "author", 0.5, 0.5, False, 1, 0, None, 0.5)
    )
    summary.observe(
        Consulted(6, 1, 0, 0, None, 0.5, False, True, "bystander", 0.5, 0.5, False, 1, 0, None, 0.5)
    )
    summary.observe(
        Consulted(12, 1, 0, 0, None, 0.5, False, True, None, 0.5, 0.5, False, 1, 0, None, 0.5)
    )
    summary.observe(MessagePosted(0, 0, 0, "generic", 0, 0.0))
    assert list(summary.rows(Period(0, 0, 18))) == [
        AgentRunRow(0, 2, 1, 0.5, 1, 1.0, 1, 0),
        AgentRunRow(1, 3, 0, 0.0, 1, 0.0, 0, 1),
    ]


@pytest.mark.parametrize(
    "text",
    [
        "psychological_safety: {type: beta, mean: 0.6, sd: 0.1}\n"
        "climate_rule: {type: threshold}\n"
        "expression: {type: linear, intercept: 0.1, safety_weight: 0.3, climate_weight: 0.4}\n"
        "reading: {type: last_messages, messages: 5, max_hours: 1}\n",
        "psychological_safety: {type: constant, value: 0.7}\n"
        "reading: {type: unread, max_hours: 2}\n"
        "perception: {type: individual_memory, initial_sd: 0, inertia_hours: 4}\n",
    ],
)
def test_every_built_in_component_can_be_run(tmp_path: Path, text: str) -> None:
    loaded = GASP.load(write(tmp_path, "seed: 3\ndays: 1\n" + text))
    result = run_single(GASP, loaded, tmp_path, run_id="components")
    assert dict(result.headline)["consultations"] == 128


def test_speech_per_consultation_counts_consultations_not_messages() -> None:
    summary = AgentRunSummary()
    summary.observe(
        AgentDescribed(0, 0, 0.5, None, None, None, 0.5, 1.0, 1.0, None, 0.5, None, 0.5, None)
    )
    summary.observe(
        Consulted(0, 0, 0, 0, None, 0.5, None, None, None, 0.5, 0.5, True, 3, 3, None, 0.5)
    )
    summary.observe(
        Consulted(6, 0, 0, 0, None, 0.5, None, None, None, 0.5, 0.5, False, 0, 0, None, 0.5)
    )
    for number in range(3):
        summary.observe(MessagePosted(0, number, 0, "a", number, 0.0))
    assert list(summary.rows(Period(0, 0, 12))) == [
        AgentRunRow(0, 2, 3, 0.5, None, None, None, None)
    ]


def test_type_summary_counts_intentions_by_how_they_ended() -> None:
    summary = TypeRunSummary()
    summary.observe(MessageTypeDescribed(0, "question", "task", "rate", "hours", 0.6))
    summary.observe(MessageTypeDescribed(0, "off", "task", "rate", "hours", 0.0))
    for number, (status, age, missed) in enumerate(
        [("expressed", 0.5, 0), ("expressed", 1.5, 2), ("expired", 2.0, 4), ("replaced", 0.5, 1)]
    ):
        message = number if status == "expressed" else None
        summary.observe(
            IntentionEnded(
                6, number, 0, "question", "task", 0, status, age, missed, message, None, None
            )
        )
    summary.observe(
        IntentionEnded(12, 4, 1, "question", "task", 6, "pending", 0.5, 1, None, None, None)
    )
    summary.observe("ignored")
    assert list(summary.rows(Period(0, 0, 12))) == [
        TypeRunRow("off", "task", 0, 0, 0, 0, 0, None, None, 0.0, 0, None, None, None, 0),
        # Decisions: the missed occasions (0 + 2 + 4 + 1 + 1) and the two expressions.
        TypeRunRow("question", "task", 5, 2, 1, 1, 1, 0.5, 1.0, 0.6, 10, None, None, None, 0),
    ]


def test_type_summary_with_a_proxy_counts_decisions_and_expressions_with_alert() -> None:
    summary = TypeRunSummary()
    summary.observe(MessageTypeDescribed(0, "help_request", "task", "rate", "hours", 1.0))
    summary.observe(ProxyEvaluated(0, "napping", False, False, None, False))
    ended = [
        # status, missed occasions, decisions with alert, expressed with alert
        ("expressed", 1, 2, True),
        ("expressed", 0, 0, False),
        ("expired", 3, 1, None),
    ]
    for number, (status, missed, alert_decisions, with_alert) in enumerate(ended):
        message = number if status == "expressed" else None
        summary.observe(
            IntentionEnded(
                6,
                number,
                0,
                "help_request",
                "task",
                0,
                status,
                0.5,
                missed,
                message,
                alert_decisions,
                with_alert,
            )
        )
    [row] = summary.rows(Period(0, 0, 12))
    assert (row.decisions, row.decisions_with_alert) == (6, 3)
    assert (row.expressed_with_alert, row.expressed_without_alert) == (1, 1)


def test_message_types_are_built_with_their_components(tmp_path: Path) -> None:
    text = (
        "seed: 1\ndays: 1\nexpression_policy: gate_then_choose\n"
        "message_types: {question: {domain: task, source: {type: rate, per_hour: 2}, "
        "lifetime: {type: hours, hours: 1}}}\n"
    )
    loaded = GASP.load(write(tmp_path, text))
    [question] = build_message_types(loaded)
    assert (question.code, question.domain, question.source_name, question.lifetime_name) == (
        "question",
        "task",
        "rate",
        "hours",
    )
    assert (question.source, question.lifetime) == (RateSource(2.0), HoursLifetime(1.0))
    assert build_model(loaded).policy == GateThenChoose()


def test_intentions_still_pending_are_recorded_at_the_end_of_the_run(tmp_path: Path) -> None:
    loaded = GASP.load(write(tmp_path, "seed: 3\nhours: 4\n"))
    path = run_single(GASP, loaded, tmp_path / "out", run_id="intentions").path
    intentions = rows(path / "tables" / "intentions.csv")
    pending = [row for row in intentions if row["status"] == "pending"]
    assert pending
    assert {row["tick"] for row in pending} == {"48"}
    assert {row["day"] for row in pending} == {"0"}
    types = rows(path / "summary" / "types.csv")
    assert [row["message_type"] for row in types] == sorted(row["message_type"] for row in types)
    assert sum(int(row["intentions"]) for row in types) == len(intentions)
    assert sum(int(row["expressed"]) for row in types) == len(
        rows(path / "tables" / "messages.csv")
    )
    described = rows(path / "tables" / "message_types.csv")
    assert {row["source"] for row in described} == {"rate"}
