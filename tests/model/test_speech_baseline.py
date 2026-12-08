"""The baseline of speech of each speech model (ADR-0017, ADR-0022).

Benchmark: a member of average safety, propensity and fear of isolation (0.5 each), in a
neutral climate (0.5), speaks at about 38 % of their consultations, the share given by the
intercept -0.5 of the article's speech model (1 / (1 + e^0.5), about 37.75 %). Each speech
preset sets the intercept that meets it; these tests compute the share exactly, in pure
Python, from the settings of the preset, and check it within half a percentage point.

For ``intentions`` the share is computed on the stationary state of the intentions of one
type: before a consultation, the member has no pending intention of the type, or one that
appeared some consultations ago. A new one appears with probability ``1 - exp(-rate *
period)`` and replaces a pending one; a pending one is expressed with its probability, or
waits, until its lifetime is over. Types are independent (one draw each), so the member is
silent at a consultation if no type is expressed.
"""

from __future__ import annotations

import math
from typing import Any

import pytest

from gasp_sim.api import parse_config
from gasp_sim.model.config import SPEECH_INTERCEPTS, GaspConfig, default_registry
from gasp_sim.model.expression import LogisticParameters

#: Share of consultations at which the average member of the article speaks.
BENCHMARK = 1 / (1 + math.exp(0.5))
#: Tolerance: half a percentage point.
TOLERANCE = 0.005
#: Average member in a neutral climate.
AVERAGE = 0.5


def resolved(presets: str) -> dict[str, Any]:
    return parse_config(
        f"preset: {presets}\nseed: 1\ndays: 1\n", GaspConfig, default_registry()
    ).resolved()


def probability(expression: dict[str, Any], risk: float) -> float:
    """Probability that the average member expresses a message of ``risk``."""
    assert expression["type"] == "logistic"
    log_odds = (
        expression["intercept"]
        + expression["safety_weight"] * (AVERAGE - 0.5)
        + expression["climate_weight"] * (AVERAGE - 0.5)
        + expression["propensity_weight"] * (AVERAGE - 0.5)
        - expression["fear_risk_weight"] * AVERAGE * risk
    )
    return 1 / (1 + math.exp(-log_odds))


def pending_at_a_decision(arrival: float, expressed: float, decisions: int) -> float:
    """Stationary probability that an intention of one type is pending at a decision.

    State before a consultation: ``None`` (nothing pending) or the number of decisions the
    pending intention has already passed (from 1 to ``decisions - 1``).
    """
    states: dict[int | None, float] = {None: 1.0}
    pending = 0.0
    for _ in range(10_000):
        following: dict[int | None, float] = {}
        pending = 0.0
        for state, weight in states.items():
            for arrived, chance in ((True, arrival), (False, 1 - arrival)):
                passed = 0 if arrived else state
                if passed is None:
                    following[None] = following.get(None, 0.0) + weight * chance
                    continue
                pending += weight * chance
                following[None] = following.get(None, 0.0) + weight * chance * expressed
                # Not expressed: it waits if it has decisions left, else it expires.
                waiting = passed + 1 if passed + 1 < decisions else None
                following[waiting] = following.get(waiting, 0.0) + weight * chance * (1 - expressed)
        if max(abs(following.get(key, 0.0) - states.get(key, 0.0)) for key in following) < 1e-15:
            break
        states = following
    return pending


def share_of_consultations_with_speech(presets: str) -> float:
    config = resolved(presets)
    expression = config["expression"]
    period = config["rhythm"]["period_hours"]
    policy = config["expression_policy"]["type"]
    types = config["message_types"].values()
    if policy == "gate_then_choose":
        # The gate is passed with the probability of a message of risk 0; with intentions
        # always present, passing it is speaking.
        assert all(item["source"]["type"] == "always" for item in types)
        return probability(expression, 0.0)
    assert policy == "independent"
    silent = 1.0
    for item in types:
        chance = probability(expression, item["social_risk"])
        if item["source"]["type"] == "always":
            silent *= 1 - chance
            continue
        arrival = -math.expm1(-item["source"]["per_hour"] * period)
        decisions = math.ceil(item["lifetime"]["hours"] / period)
        silent *= 1 - pending_at_a_decision(arrival, chance, decisions) * chance
    return 1 - silent


@pytest.mark.parametrize("speech", sorted(SPEECH_INTERCEPTS))
def test_each_speech_model_meets_the_benchmark_of_38_percent(speech: str) -> None:
    for presets in (speech, f"[article, {speech}]"):
        share = share_of_consultations_with_speech(presets)
        assert share == pytest.approx(BENCHMARK, abs=TOLERANCE), (presets, share)


def test_the_default_intercept_is_the_one_of_the_default_speech_model() -> None:
    assert LogisticParameters.model_fields["intercept"].default == SPEECH_INTERCEPTS["intentions"]
    default = parse_config("seed: 1\ndays: 1\n", GaspConfig, default_registry()).resolved()
    assert default["message_types"] == resolved("intentions")["message_types"]


def test_without_the_benchmark_intercepts_the_speech_models_would_differ() -> None:
    # With the article's intercept everywhere, the six types speak far more often: the
    # reason why each speech model sets its own intercept.
    config = resolved("[article, independent_types]")
    expression = {**config["expression"], "intercept": -0.5}
    silent = math.prod(
        1 - probability(expression, item["social_risk"])
        for item in config["message_types"].values()
    )
    assert 1 - silent > 0.8


def test_the_stationary_state_of_an_intention() -> None:
    # Always a new intention, expressed with certainty: pending at every decision.
    assert pending_at_a_decision(1.0, 1.0, 4) == pytest.approx(1.0)
    # Never a new intention: nothing pending.
    assert pending_at_a_decision(0.0, 0.5, 4) == 0.0
    # One decision of life: pending exactly when one arrives.
    assert pending_at_a_decision(0.3, 0.5, 1) == pytest.approx(0.3)
