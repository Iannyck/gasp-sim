"""Tests of the expression policies (ADR-0021)."""

import math

import pytest

from gasp_sim.model.config import default_registry
from gasp_sim.model.policies import (
    EXPRESSION_POLICY,
    Candidate,
    Expression,
    GateThenChoose,
    GateThenChooseParameters,
    Independent,
    IndependentParameters,
)


def test_independent_draws_once_per_declared_type() -> None:
    assert Independent().draws(6) == 6
    assert Independent().draws(1) == 1


def test_independent_expresses_each_pending_intention_whose_draw_is_at_most_p() -> None:
    candidates = [Candidate(True, 0.5), Candidate(False, 0.5), Candidate(True, 0.5)]
    decision = Independent().decide(candidates, (0.5, 0.0, 0.7), speak_probability=0.5)
    # The draw equal to the probability expresses (equation 1); a type without pending
    # intention is never expressed, whatever its draw.
    assert decision == Expression((0,), None)
    assert Independent().decide(candidates, (0.9, 0.9, 0.1), speak_probability=0.5) == (
        Expression((2,))
    )


def test_gate_then_choose_draws_twice() -> None:
    assert GateThenChoose().draws(6) == 2
    assert GateThenChoose().draws(1) == 2


def test_gate_closed_expresses_nothing() -> None:
    candidates = [Candidate(True, 0.4)]
    decision = GateThenChoose().decide(candidates, (0.41, 0.0), speak_probability=0.4)
    assert decision == Expression((), gate_passed=False)


def test_gate_passed_with_nothing_pending_sends_nothing() -> None:
    candidates = [Candidate(False, 0.4), Candidate(False, 0.4)]
    decision = GateThenChoose().decide(candidates, (0.4, 0.5), speak_probability=0.4)
    assert decision == Expression((), gate_passed=True)


def test_gate_passed_with_only_zero_probabilities_sends_nothing() -> None:
    candidates = [Candidate(True, 0.0)]
    decision = GateThenChoose().decide(candidates, (0.0, 0.5), speak_probability=0.4)
    assert decision == Expression((), gate_passed=True)


@pytest.mark.parametrize(
    ("choice", "expected"),
    [(0.0, 0), (0.249, 0), (0.25, 2), (0.999, 3), (math.nextafter(1.0, 0), 3)],
)
def test_the_choice_is_proportional_to_the_probabilities(choice: float, expected: int) -> None:
    candidates = [
        Candidate(True, 0.1),
        Candidate(False, 0.9),
        Candidate(True, 0.1),
        Candidate(True, 0.2),
    ]
    # Pending weights 0.1, 0.1 and 0.2: shares 25 %, 25 % and 50 %.
    decision = GateThenChoose().decide(candidates, (0.0, choice), speak_probability=0.5)
    assert decision == Expression((expected,), gate_passed=True)


def test_policies_are_built_from_their_parameters() -> None:
    registry = default_registry()
    independent = registry.component(EXPRESSION_POLICY, "independent")
    gate = registry.component(EXPRESSION_POLICY, "gate_then_choose")
    assert independent.factory(IndependentParameters()) == Independent()  # type: ignore[arg-type]
    assert gate.factory(GateThenChooseParameters()) == GateThenChoose()  # type: ignore[arg-type]
