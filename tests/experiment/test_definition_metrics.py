"""Metrics declared by a model definition (ADR-0024)."""

import dataclasses
from typing import Any

import pytest

from examples.toy_chatter.config import ToyConfig, build, default_registry
from examples.toy_chatter.outputs import SUMMARIES, TABLES
from gasp_sim.analysis.members import MemberSummaries
from gasp_sim.analysis.metrics import Gini, PeriodMean, RunValue
from gasp_sim.api import ModelDefinition
from gasp_sim.experiment.gasp import GASP, METRICS, AgentRunRow, AgentRunSummary
from gasp_sim.recording.tables import SummaryTable


def _build(loaded: Any) -> Any:
    return build(loaded).simulation


def toy(**settings: Any) -> ModelDefinition[ToyConfig]:
    return ModelDefinition(
        name="toy",
        schema=ToyConfig,
        registry=default_registry,
        build=_build,
        tables=TABLES,
        summaries=SUMMARIES,
        **settings,
    )


def test_the_metrics_of_gasp() -> None:
    assert GASP.analysis_metrics() == METRICS
    assert GASP.primary() == "participation"
    names = [metric.name for metric in METRICS]
    assert names == [
        "participation",
        "speech_per_consultation",
        "messages_per_member",
        "participation_decline",
        "perceived_climate",
        "mean_risk_of_messages",
        "expression_rate",
        "silence_share",
        "speech_gini",
        "speech_gini_per_consultation",
        "alert_exposure",
        "waiting_share",
        "tasks_completed_per_member",
        "task_failure_share",
        "blocked_time_share",
        "help_request_share",
        "hours_to_help_request",
        "distracted_time_share",
    ]
    assert [metric.name for metric in METRICS if metric.per_window] == names[:5]
    assert [metric.name for metric in METRICS if metric.proportion] == [
        "participation",
        "speech_per_consultation",
        "expression_rate",
        "silence_share",
        "alert_exposure",
        "waiting_share",
        "task_failure_share",
        "blocked_time_share",
        "help_request_share",
        "distracted_time_share",
    ]
    # Every metric but those per message type can be compared across cells (ADR-0027).
    assert GASP.single_value_metrics() == tuple(
        name for name in names if name not in ("expression_rate", "silence_share")
    )


def test_without_metrics_the_headline_values_are_compared() -> None:
    definition = toy(headline=(("run", "consultations"),))
    assert definition.analysis_metrics() == (
        RunValue("consultations", "Column consultations of summary run.", "run", "consultations"),
    )
    assert definition.primary() == "consultations"
    assert toy().primary() is None


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ({"metrics": (RunValue("Bad", "", "run", "messages"),)}, "a name is made of lowercase"),
        (
            {"metrics": (RunValue("a", "", "run", "x"), RunValue("a", "", "run", "y"))},
            "Metric 'a' of model 'toy' is declared twice",
        ),
        (
            {"metrics": (Gini("g", "", "members", "messages"),)},
            "reads summary 'members', which is not recorded",
        ),
        (
            {"metrics": (PeriodMean("p", "", "x", None, windows="run", run="run"),)},
            "'run' must be a summary per window and 'run' a summary of the whole run",
        ),
        (
            {"metrics": (PeriodMean("p", "", "x", None, windows="windows", run="windows"),)},
            "must be a summary per window",
        ),
        (
            {"metrics": (RunValue("a", "", "run", "x"),), "primary_metric": "b"},
            "Primary metric 'b' of model 'toy' is not one of its metrics",
        ),
    ],
)
def test_invalid_metrics(settings: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        toy(**settings)


def test_the_members_of_gasp() -> None:
    assert GASP.members is not None
    assert GASP.members.summaries == ("agents", "agent_run", "work")
    columns = GASP.member_columns()
    assert columns["agents"][:3] == ("agent", "psychological_safety", "initial_impression")
    assert columns["agent_run"][:3] == ("agent", "consultations", "messages")
    descriptions = GASP.member_descriptions()
    assert "agent" not in descriptions
    assert descriptions["neuroticism"].endswith("(summary agents)")
    assert toy().members is None
    assert toy().member_columns() == {} == toy().member_descriptions()


@pytest.mark.parametrize(
    ("members", "message"),
    [
        (MemberSummaries("windows"), "'windows' is not a summary of the whole run"),
        (MemberSummaries("agents", ("agents",)), "summary 'agents' is named twice"),
        (MemberSummaries("run"), "summary 'run' has no column 'agent'"),
        (
            MemberSummaries("agents", ("agent_run",), column="member"),
            "summary 'agents' has no column 'member'",
        ),
        (
            MemberSummaries("agent_run", ("agent_run_copy",)),
            "column 'consultations' is in summaries 'agent_run' and 'agent_run_copy'",
        ),
        (
            MemberSummaries("agents", ("agent_run",), ("neuroticism",)),
            "'neuroticism' is not a numeric column of the summaries of results",
        ),
    ],
)
def test_invalid_members(members: MemberSummaries, message: str) -> None:
    copy = SummaryTable("agent_run_copy", AgentRunRow, AgentRunSummary, per="run", description="C.")
    with pytest.raises(ValueError, match=message):
        dataclasses.replace(GASP, summaries=(*GASP.summaries, copy), members=members)
