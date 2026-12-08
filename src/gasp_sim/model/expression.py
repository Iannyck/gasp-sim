"""Probability of expressing an intention (extension point ``expression_probability``).

According to the article, the probability of speaking decreases with perceived isolation
and increases with psychological safety; its formula is not published [article]. A member
speaks if a uniform draw ``r`` satisfies ``r ≤ P`` (equation 1 of the article).

Two components [modelling assumptions]:

- ``logistic`` (default):
  ``logit P = intercept + safety_weight (safety - 0.5) + climate_weight (climate - 0.5)
  + propensity_weight (propensity - 0.5) - fear_risk_weight * fear * risk``.
  Centring on 0.5 makes the weights readable: ``exp(safety_weight)`` is the odds ratio
  between the safest member and the least safe one, and ``exp(propensity_weight)`` between
  the most and the least inclined to speak (from extraversion, step 6.3). The last term
  (step 6.4, ADR-0022) lowers the log-odds of a message by its social risk (from 0 to 1, a
  property of its type), weighed by the member's fear of isolation (from neuroticism):
  ``exp(-fear_risk_weight)`` is the odds ratio between a message of risk 1 and one of
  risk 0 for the most fearful member. A message of risk 0 (the article's ``generic``) is
  not affected. Courage acts on the climate, on the log-odds or on the fear (ADR-0019,
  ADR-0022).
- ``linear``: ``P = intercept + safety_weight * safety + climate_weight * climate
  + propensity_weight * propensity - fear_risk_weight * fear * risk``, clipped to [0, 1];
  easier to read, but flat beyond the bounds. For sensitivity analyses.

The ``intercept`` sets the baseline of speech. Its benchmark is a member of average safety,
propensity and fear in a neutral climate, who speaks at about 38 % of their consultations
(ADR-0017, ADR-0022). How often a member speaks also depends on the speech model (how many
types, how often there is something to say), so each speech preset sets the ``intercept``
that meets this benchmark; the default, -1.27, is the one of the default speech model
``intentions``.

The climate is the one perceived by the member (see :mod:`gasp_sim.model.perception`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from pydantic import Field

from gasp_sim.config.base import ComponentParameters
from gasp_sim.registry import Component, ExtensionPoint, Registry

__all__ = [
    "EXPRESSION_PROBABILITY",
    "ExpressionProbability",
    "LinearParameters",
    "LinearProbability",
    "LogisticParameters",
    "LogisticProbability",
    "SpeakerView",
    "register_expression_probabilities",
]


@dataclass(frozen=True, slots=True)
class SpeakerView:
    """What the probability of expressing an intention may depend on.

    New attributes may be added as the model grows; components only read those they use.

    Attributes
    ----------
    psychological_safety : float
        Psychological safety of the member, in [0, 1].
    perceived_climate : float
        Climate with which the member decides at this consultation, in [0, 1].
    speak_propensity : float
        Propensity of the member to speak up, in [0, 1]; 0.5 is neutral.
    fear_of_isolation : float
        Fear of isolation with which the member decides, in [0, 1] (lowered by the courage
        ``fear`` when the alert is seen); 0.5 is average.
    social_risk : float
        Social risk of the message, in [0, 1], from its type; 0 is no risk.
    """

    psychological_safety: float
    perceived_climate: float
    speak_propensity: float = 0.5
    fear_of_isolation: float = 0.5
    social_risk: float = 0.0


@runtime_checkable
class ExpressionProbability(Protocol):
    """Gives the probability that a member expresses an intention (``expression_probability``)."""

    def probability(self, speaker: SpeakerView) -> float:
        """Return a probability in [0, 1]."""


#: Extension point of the probability of expressing an intention.
EXPRESSION_PROBABILITY: ExtensionPoint[ExpressionProbability] = ExtensionPoint(
    "expression_probability",
    ExpressionProbability,
    summary="Probability that a member expresses an intention at a consultation.",
)


class LogisticParameters(ComponentParameters):
    """Logistic: weights on the log-odds, centred on safety 0.5 and climate 0.5."""

    intercept: float = Field(
        default=-1.27,
        description=(
            "Log-odds of expressing an intention of risk 0, for a member of average safety and "
            "propensity in a neutral climate. Each speech preset sets the value with which "
            "such a member, of average fear, speaks at about 38 % of their consultations; "
            "-1.27 is the one of the default speech model 'intentions'."
        ),
    )
    safety_weight: float = Field(
        default=2.0,
        ge=0,
        description="Increase of the log-odds from the least safe to the safest member.",
    )
    climate_weight: float = Field(
        default=2.0,
        ge=0,
        description="Increase of the log-odds from a silent to a fully active climate.",
    )
    propensity_weight: float = Field(
        default=1.0,
        ge=0,
        description=(
            "Increase of the log-odds from the member least inclined to speak to the most "
            "inclined one (propensity from extraversion)."
        ),
    )
    fear_risk_weight: float = Field(
        default=2.0,
        ge=0,
        description=(
            "Decrease of the log-odds for a member of fear 1 and a message of social risk 1 "
            "(the term is fear * risk * this weight; 0: risk has no effect)."
        ),
    )


class LinearParameters(ComponentParameters):
    """Linear, clipped to [0, 1]: intercept + weights * safety, climate and propensity.

    For sensitivity analyses; its parameters have no default and must be given, except
    ``propensity_weight`` and ``fear_risk_weight`` (0 by default), added in steps 6.3 and
    6.4 without breaking earlier files.
    """

    intercept: float = Field(description="Probability for safety 0 and climate 0.")
    safety_weight: float = Field(ge=0, description="Added per unit of safety.")
    climate_weight: float = Field(ge=0, description="Added per unit of climate.")
    propensity_weight: float = Field(
        default=0.0, ge=0, description="Added per unit of propensity to speak."
    )
    fear_risk_weight: float = Field(
        default=0.0,
        ge=0,
        description="Removed per unit of fear of isolation times social risk of the message.",
    )


@dataclass(frozen=True, slots=True)
class LogisticProbability:
    """Logistic probability, centred on safety, climate and propensity 0.5."""

    intercept: float
    safety_weight: float
    climate_weight: float
    propensity_weight: float = 1.0
    fear_risk_weight: float = 2.0

    def probability(self, speaker: SpeakerView) -> float:
        """Return the probability."""
        # The risk term comes last: with a risk of 0 it subtracts 0.0, which leaves the sum
        # of the other terms exactly as it was before step 6.4.
        log_odds = (
            self.intercept
            + self.safety_weight * (speaker.psychological_safety - 0.5)
            + self.climate_weight * (speaker.perceived_climate - 0.5)
            + self.propensity_weight * (speaker.speak_propensity - 0.5)
            - self.fear_risk_weight * speaker.fear_of_isolation * speaker.social_risk
        )
        return 1 / (1 + math.exp(-log_odds))


@dataclass(frozen=True, slots=True)
class LinearProbability:
    """Linear probability, clipped to [0, 1]."""

    intercept: float
    safety_weight: float
    climate_weight: float
    propensity_weight: float = 0.0
    fear_risk_weight: float = 0.0

    def probability(self, speaker: SpeakerView) -> float:
        """Return the probability."""
        value = (
            self.intercept
            + self.safety_weight * speaker.psychological_safety
            + self.climate_weight * speaker.perceived_climate
            + self.propensity_weight * speaker.speak_propensity
            - self.fear_risk_weight * speaker.fear_of_isolation * speaker.social_risk
        )
        return min(1.0, max(0.0, value))


def _logistic(parameters: LogisticParameters) -> LogisticProbability:
    return LogisticProbability(
        parameters.intercept,
        parameters.safety_weight,
        parameters.climate_weight,
        parameters.propensity_weight,
        parameters.fear_risk_weight,
    )


def _linear(parameters: LinearParameters) -> LinearProbability:
    return LinearProbability(
        parameters.intercept,
        parameters.safety_weight,
        parameters.climate_weight,
        parameters.propensity_weight,
        parameters.fear_risk_weight,
    )


def register_expression_probabilities(registry: Registry) -> None:
    """Add the extension point and its built-in components to ``registry``."""
    registry.add_extension_point(EXPRESSION_PROBABILITY)
    registry.register(EXPRESSION_PROBABILITY, Component("logistic", LogisticParameters, _logistic))
    registry.register(EXPRESSION_PROBABILITY, Component("linear", LinearParameters, _linear))
