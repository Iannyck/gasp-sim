"""What a member dares to say: expression policies (extension point ``expression_policy``).

At a consultation, a member has pending intentions (:mod:`gasp_sim.model.intentions`) and
a probability of expressing each of them (:mod:`gasp_sim.model.expression`). The policy
decides which ones are expressed (ADR-0004, ADR-0021):

- ``independent`` (default): each pending intention is expressed or not, independently,
  with its probability. A member may write several messages at one consultation, at most
  one per type. One uniform draw per **declared** type, used or not, in alphabetical order
  of codes; the intention is expressed if ``u <= p`` (equation 1 of the article).
- ``gate_then_choose``: the member first decides whether to speak (``u0 <= p``, with the
  probability of speaking); if so and if intentions are pending, they express **one** of
  them, chosen with a chance proportional to its own probability of expression, by
  inversion of the cumulative distribution with ``u1`` in alphabetical order of codes.
  Passing the gate with nothing pending sends nothing ("nothing to say"). Two draws, used
  or not. With intentions always present for every type, this is option B of ADR-0004.

With a single type always present, both policies give the article's model, but not with
the same draws: ``independent`` draws once per consultation (exactly the article's
reconstruction), ``gate_then_choose`` twice.

Policies never draw themselves: they declare how many uniform draws they need, and the
model draws them from the stream ``speech`` and passes them. The number of draws per
consultation is therefore fixed by construction (ADR-0002, ADR-0021).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from gasp_sim.config.base import ComponentParameters
from gasp_sim.registry import Component, ExtensionPoint, Registry

__all__ = [
    "EXPRESSION_POLICY",
    "Candidate",
    "Expression",
    "ExpressionPolicy",
    "GateThenChoose",
    "GateThenChooseParameters",
    "Independent",
    "IndependentParameters",
    "register_expression_policies",
]


@dataclass(frozen=True, slots=True)
class Candidate:
    """A declared message type at a decision.

    Attributes
    ----------
    pending : bool
        Whether the member has a pending intention of this type.
    probability : float
        Probability of expressing an intention of this type, in [0, 1].
    """

    pending: bool
    probability: float


@dataclass(frozen=True, slots=True)
class Expression:
    """What a policy decided.

    Attributes
    ----------
    expressed : tuple of int
        Positions, among the candidates, of the intentions expressed, in increasing order.
    gate_passed : bool or None
        Whether the member decided to speak, for policies that decide it first; ``None``
        for the others.
    """

    expressed: tuple[int, ...]
    gate_passed: bool | None = None


@runtime_checkable
class ExpressionPolicy(Protocol):
    """Decides which pending intentions a member expresses (``expression_policy``)."""

    def draws(self, types: int) -> int:
        """Return the number of uniform draws needed at a consultation with ``types`` types."""

    def decide(
        self,
        candidates: Sequence[Candidate],
        uniforms: tuple[float, ...],
        *,
        speak_probability: float,
    ) -> Expression:
        """Decide which intentions are expressed.

        Parameters
        ----------
        candidates : sequence of Candidate
            One per declared type, in alphabetical order of codes.
        uniforms : tuple of float
            As many uniform draws in [0, 1) as :meth:`draws` declares.
        speak_probability : float
            Probability of speaking at this consultation, whatever the type.
        """


#: Extension point of the expression policies.
EXPRESSION_POLICY: ExtensionPoint[ExpressionPolicy] = ExtensionPoint(
    "expression_policy",
    ExpressionPolicy,
    summary="Which pending intentions a member expresses at a consultation.",
)


class IndependentParameters(ComponentParameters):
    """Each pending intention is expressed or not, independently (default)."""


class GateThenChooseParameters(ComponentParameters):
    """Decide first whether to speak, then express one pending intention."""


@dataclass(frozen=True, slots=True)
class Independent:
    """One decision per declared type; one draw per declared type."""

    def draws(self, types: int) -> int:
        """Return ``types``."""
        return types

    def decide(
        self,
        candidates: Sequence[Candidate],
        uniforms: tuple[float, ...],
        *,
        speak_probability: float,
    ) -> Expression:
        """Express each pending intention whose draw is at most its probability."""
        return Expression(
            tuple(
                position
                for position, (candidate, draw) in enumerate(zip(candidates, uniforms, strict=True))
                if candidate.pending and draw <= candidate.probability
            )
        )


@dataclass(frozen=True, slots=True)
class GateThenChoose:
    """A gate, then one choice; two draws."""

    def draws(self, types: int) -> int:
        """Return 2."""
        return 2

    def decide(
        self,
        candidates: Sequence[Candidate],
        uniforms: tuple[float, ...],
        *,
        speak_probability: float,
    ) -> Expression:
        """Pass the gate if ``u0 <= p``, then choose one pending intention with ``u1``."""
        gate, choice = uniforms
        if gate > speak_probability:
            return Expression((), gate_passed=False)
        weights = [
            (position, candidate.probability)
            for position, candidate in enumerate(candidates)
            if candidate.pending
        ]
        total = sum(weight for _, weight in weights)
        if total <= 0:
            return Expression((), gate_passed=True)
        target = choice * total
        cumulative = 0.0
        for position, weight in weights[:-1]:
            cumulative += weight
            if target < cumulative:
                return Expression((position,), gate_passed=True)
        # The last pending intention takes the rest (also when rounding brings the target
        # to the total).
        return Expression((weights[-1][0],), gate_passed=True)


def _independent(parameters: IndependentParameters) -> Independent:
    return Independent()


def _gate_then_choose(parameters: GateThenChooseParameters) -> GateThenChoose:
    return GateThenChoose()


def register_expression_policies(registry: Registry) -> None:
    """Add the extension point and its built-in policies to ``registry``."""
    registry.add_extension_point(EXPRESSION_POLICY)
    registry.register(
        EXPRESSION_POLICY, Component("independent", IndependentParameters, _independent)
    )
    registry.register(
        EXPRESSION_POLICY,
        Component("gate_then_choose", GateThenChooseParameters, _gate_then_choose),
    )
