"""Tests of the start of the intentions: empty or stationary (ADR-0025)."""

from __future__ import annotations

import numpy as np
import pytest
from tests.model.test_speech_baseline import pending_at_a_decision, probability, resolved

from gasp_sim.config.loader import ConfigError
from gasp_sim.core.rng import RandomStreams
from gasp_sim.experiment.gasp import GASP, build_model
from gasp_sim.model.model import STREAMS, GaspModel, prelude_length
from gasp_sim.model.observations import Consulted, IntentionEnded

INTENTIONS = (
    "preset: [article, intentions]\nseed: {seed}\nhours: 1\nteam_size: 12\n"
    "psychological_safety: {{type: constant, value: 0.5}}\n"
)


def model(seed: int = 1, start: str = "stationary", extra: str = "") -> GaspModel:
    text = INTENTIONS.format(seed=seed) + f"initial_intentions: {start}\n" + extra
    return build_model(GASP.parse(text))


def first_decisions(built: GaspModel) -> list[Consulted]:
    seen: list[Consulted] = []
    built.simulation.bus.subscribe(Consulted, seen.append)
    built.simulation.step()
    return seen


def test_an_empty_start_has_nothing_pending() -> None:
    built = model(start="empty")
    assert all(not member.pending for member in built._members)
    assert {item.pending_intentions for item in first_decisions(built)} == {0}


def test_a_stationary_start_has_intentions_created_before_the_run() -> None:
    built = model()
    pending = [intention for member in built._members for intention in member.pending.values()]
    assert pending
    period = built.rhythm.period_ticks(built.grid)
    for intention in pending:
        assert intention.created < 0 and intention.created % period == 0
        assert intention.decisions == 0 and intention.alert_decisions == 0
        # Born k consultations before the start, it has let k occasions pass.
        assert intention.before == -intention.created // period
    assert sorted(intention.number for intention in pending) == list(range(len(pending)))
    assert all(member.intentions_since == -period for member in built._members)
    again = model()
    assert [m.pending for m in again._members] == [m.pending for m in built._members]


def test_the_stationary_start_is_the_stationary_state() -> None:
    # Average members in a neutral climate: the pending intentions at the first decision
    # are those of the stationary state, computed exactly as for the speech baseline.
    config = resolved("[article, intentions]")
    period = config["rhythm"]["period_hours"]
    expected = 0.0
    for item in config["message_types"].values():
        arrival = -np.expm1(-item["source"]["per_hour"] * period)
        decisions = int(np.ceil(item["lifetime"]["hours"] / period))
        chance = probability(config["expression"], item["social_risk"])
        expected += pending_at_a_decision(arrival, chance, decisions)
    found = [
        item.pending_intentions for seed in range(1, 301) for item in first_decisions(model(seed))
    ]
    error = float(np.std(found)) / np.sqrt(len(found))
    assert float(np.mean(found)) == pytest.approx(expected, abs=4 * error)


def test_the_prelude_draws_a_fixed_number_of_times_from_its_own_stream() -> None:
    built = model(seed=7)
    consultations = prelude_length(
        built.message_types, built.rhythm.period_ticks(built.grid), built.grid
    )
    assert consultations == 4
    per_consultation = sum(item.source.draws() for item in built.message_types)
    per_consultation += built.policy.draws(len(built.message_types))
    fresh = RandomStreams(seed=7, specs=STREAMS)
    for agent in range(built.team_size):
        stream = fresh.agent("initial_intentions", agent)
        stream.random(consultations * per_consultation)
        assert built.streams.agent("initial_intentions", agent).random() == stream.random()
    # The other streams do not move: the first decisions draw as without a prelude.
    empty = model(seed=7, start="empty")
    assert [m.safety for m in empty._members] == [m.safety for m in built._members]
    assert built.streams.agent("speech", 0).random() == empty.streams.agent("speech", 0).random()


def test_intentions_of_the_prelude_report_only_the_occasions_of_the_run() -> None:
    built = model(seed=3)
    ended: list[IntentionEnded] = []
    built.simulation.bus.subscribe(IntentionEnded, ended.append)
    built.simulation.run(12)
    built.simulation.finish()
    early = [item for item in ended if item.created_tick < 0]
    assert early
    assert all(item.missed_occasions <= 2 for item in early)
    assert all(item.age_hours >= 0.5 for item in early)


def test_types_of_one_consultation_need_no_prelude() -> None:
    built = build_model(
        GASP.parse("preset: article\nseed: 1\nhours: 1\ninitial_intentions: stationary\n")
    )
    assert all(not member.pending for member in built._members)


def test_a_lifetime_that_does_not_end_is_refused() -> None:
    types = (
        "message_types:\n  slow:\n    domain: task\n"
        "    source: {type: rate, per_hour: 0.5}\n    lifetime: {type: hours, hours: 1000}\n"
    )
    with pytest.raises(ConfigError, match="initial_intentions: a stationary start needs"):
        GASP.parse(INTENTIONS.format(seed=1) + "initial_intentions: stationary\n" + types)
    assert GASP.parse(INTENTIONS.format(seed=1) + types)  # an empty start needs no prelude


def test_an_unknown_start_is_refused() -> None:
    with pytest.raises(ValueError, match="initial_intentions must be one of empty, stationary"):
        GaspModel(
            team_size=3,
            seed=1,
            safety=None,  # type: ignore[arg-type]
            rhythm=None,  # type: ignore[arg-type]
            reading=None,  # type: ignore[arg-type]
            perception=None,  # type: ignore[arg-type]
            climate_rule=None,  # type: ignore[arg-type]
            expression=None,  # type: ignore[arg-type]
            initial_intentions="full",
        )


def test_lifetimes_of_different_lengths_in_one_prelude() -> None:
    types = (
        "message_types:\n"
        "  long: {domain: task, source: {type: rate, per_hour: 2.0}, "
        "lifetime: {type: hours, hours: 2.0}}\n"
        "  short: {domain: task, source: {type: rate, per_hour: 2.0}, "
        "lifetime: {type: hours, hours: 1.0}}\n"
        "  now: {domain: socio_emotional, source: always, lifetime: consultation}\n"
    )
    starts = [model(seed, extra=types) for seed in range(1, 41)]
    period = starts[0].rhythm.period_ticks(starts[0].grid)
    found = [
        (code, -intention.created // period)
        for built in starts
        for member in built._members
        for code, intention in member.pending.items()
    ]
    # An intention of one consultation never waits. The others may have reached their
    # lifetime: they expire at the first consultation, before its decision, as between
    # any two consultations of the run.
    assert {code for code, _ in found} == {"long", "short"}
    assert max(age for code, age in found if code == "short") == 2
    assert max(age for code, age in found if code == "long") == 4
