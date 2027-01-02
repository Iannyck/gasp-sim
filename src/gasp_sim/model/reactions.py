"""Reactions of the members to the signal of the proxy (ODD 7.5).

The reactions belong to the members, not to the proxy (ADR-0005): the same signal can move
members differently, according to their sensitivities (:mod:`gasp_sim.model.personality`).
The mechanisms are modelling assumptions. The article only says that the sad dog
"encourages re-engagement by increasing the probability that team members participate",
that the happy dog gives "immediate feedback, rewarding the user for breaking the Spiral
of Silence", and, among its limitations, that the dog may cause "a small degree of
cognitive distraction for some users" [article].

Courage (the alert acts *before* speaking)
------------------------------------------
At a consultation where the member sees the alert, they find the courage to say what they
would otherwise keep to themselves: their probability of speaking rises at that
consultation only. Their impression of the climate does not change. Three components:

- ``climate`` (default): the member decides with a *decision climate* raised by the alert,
  ``min(1, perceived + weight * proxy_sensitivity)``. The effect goes through the same
  channel as the climate, so it is read on the same scale. The default weight, 0.4, gives
  the average member of the Big Five (sensitivity about 0.5) a rise of about 0.2: roughly
  what brings them back to the neutral climate while the dog is sad (ADR-0019, ADR-0020).
- ``log_odds``: ``weight * proxy_sensitivity`` is added to the log-odds of the probability
  of speaking, whatever the expression probability. Another functional form, for
  sensitivity analyses (ODD 7.3, methodological safeguard).

Reinforcement (the reward acts *after* speaking)
------------------------------------------------
At the first consultation where a member sees the reward of an episode, their impression of
the climate moves towards 1 by a share of the gap::

    impression <- impression + weight * reward_sensitivity * share * (1 - impression)

where ``share`` is 1 for an **author** (a member who wrote at least once since the start of
the episode, that is since the proxy gave its alert) and ``bystander_share`` for the
others. The effect lasts: it fades afterwards at the pace of the inertia of the member's
memory, like any impression. It is applied once per episode, so that it does not depend on
how often a member consults. With ``weight`` 0 (default) the reward changes nothing.
Reinforcement needs an impression of one's own: with the ``shared`` perception, a weight
above 0 is an error.

Pretext (the alert gives something to say)
------------------------------------------
Courage helps to say what one already has to say. A pretext gives something *new* to say:
small talk about the sad dog, addressed to colleagues, without social risk (ADR-0035) [modelling
assumption: the article does not speak of it]. Off by default (``none``). With
``small_talk``, at the first consultation where a member sees the alert of an episode, they
find something to say about it with the probability ``probability * proxy_sensitivity``: at most
one pretext per member and per episode. It waits as long as the member sees the dog sad.
Whether they dare to write it is decided as for any other message, for a risk of 0. The
messages have a type of their own, ``pretext``, added to the declared types.

Distraction (the signal costs time at work)
-------------------------------------------
A member who sees a signal at a consultation loses a share of their time at work until the
next one (component ``share``, ADR-0034)::

    alert_share * proxy_sensitivity      while the last signal seen is the alert
    reward_share * reward_sensitivity    while it is the reward

The dog costs nothing while it sleeps (no signal). The same sensitivities decide how much a
member is helped and how much they are distracted: paying attention to the dog does both
[modelling assumption]. Without tasks, distraction has no effect.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from pydantic import Field

from gasp_sim.config.base import ComponentParameters
from gasp_sim.registry import Component, ExtensionPoint, Registry

__all__ = [
    "AUTHOR",
    "BYSTANDER",
    "COURAGE",
    "DISTRACTION",
    "PRETEXT_REACTION",
    "REINFORCEMENT",
    "ClimateCourage",
    "ClimateCourageParameters",
    "ClimateReinforcement",
    "ClimateReinforcementParameters",
    "Courage",
    "Distraction",
    "FearCourage",
    "FearCourageParameters",
    "LogOddsCourage",
    "LogOddsCourageParameters",
    "NoPretext",
    "NoPretextParameters",
    "Pretext",
    "Reinforcement",
    "ShareDistraction",
    "ShareDistractionParameters",
    "SmallTalk",
    "SmallTalkParameters",
    "register_reactions",
]

#: Roles of a member when the reward is applied (codes of the ``reward_role`` column).
AUTHOR = "author"
BYSTANDER = "bystander"


@runtime_checkable
class Courage(Protocol):
    """How the alert of the proxy changes a member's decision to speak (``courage``)."""

    def decision_climate(self, perceived: float, *, alert: bool, sensitivity: float) -> float:
        """Return the climate with which the member decides, in [0, 1]."""

    def probability(self, probability: float, *, alert: bool, sensitivity: float) -> float:
        """Return the probability of speaking after the reaction, in [0, 1]."""

    def fear_of_isolation(self, fear: float, *, alert: bool, sensitivity: float) -> float:
        """Return the fear of isolation with which the member decides, in [0, 1]."""


@runtime_checkable
class Reinforcement(Protocol):
    """How the reward of the proxy changes a member's impression (``reinforcement``)."""

    def active(self) -> bool:
        """Whether the reward can change an impression at all."""

    def reinforce(self, impression: float, *, author: bool, sensitivity: float) -> float:
        """Return the impression after the reward, in [0, 1]."""


@runtime_checkable
class Pretext(Protocol):
    """Whether the alert of the proxy gives a member something new to say (``pretext``)."""

    def active(self) -> bool:
        """Whether there are pretexts at all; if not, the type ``pretext`` does not exist."""

    def appears(self, uniform: float, *, sensitivity: float) -> bool:
        """Whether a member finds a pretext to write in this episode of the proxy.

        Called at the first consultation where the member sees the alert of an episode, with
        a uniform draw in [0, 1) and their sensitivity to the alert.
        """


@runtime_checkable
class Distraction(Protocol):
    """How much of their time at work a member loses to the proxy (``distraction``)."""

    def lost_share(
        self, *, alert: bool, reward: bool, proxy_sensitivity: float, reward_sensitivity: float
    ) -> float:
        """Return the share of the time at work lost until the next consultation, in [0, 1].

        Called at each consultation with the signal the member sees.
        """


#: Extension point of the reactions to the alert.
COURAGE: ExtensionPoint[Courage] = ExtensionPoint(
    "courage",
    Courage,
    summary="How the alert of the proxy changes the decision to speak.",
)

#: Extension point of the reactions to the reward.
REINFORCEMENT: ExtensionPoint[Reinforcement] = ExtensionPoint(
    "reinforcement",
    Reinforcement,
    summary="How the reward of the proxy changes a member's impression of the climate.",
)


#: Extension point of the pretexts given by the alert.
PRETEXT_REACTION: ExtensionPoint[Pretext] = ExtensionPoint(
    "pretext",
    Pretext,
    summary="Whether the alert of the proxy gives a member something new to say.",
)

#: Extension point of the cost of the signal for the work of the members.
DISTRACTION: ExtensionPoint[Distraction] = ExtensionPoint(
    "distraction",
    Distraction,
    summary="How much of their time at work a member loses when they see the proxy awake.",
)


class ClimateCourageParameters(ComponentParameters):
    """The alert raises the climate with which a member decides."""

    weight: float = Field(
        default=0.4,
        ge=0,
        description=(
            "Rise of the decision climate for a member of sensitivity 1 who sees the alert "
            "(0: no courage). With the Big Five, the average member (sensitivity about 0.5) "
            "gets about half of it."
        ),
    )


class LogOddsCourageParameters(ComponentParameters):
    """The alert raises the log-odds of speaking."""

    weight: float = Field(
        default=0.8,
        ge=0,
        description=(
            "Rise of the log-odds of speaking for a member of sensitivity 1 who sees the "
            "alert (0: no courage); 0.8 matches the default of 'climate' with the default "
            "logistic probability."
        ),
    )


class FearCourageParameters(ComponentParameters):
    """The alert lowers the fear of isolation with which a member decides."""

    weight: float = Field(
        default=0.8,
        ge=0,
        description=(
            "Share of the fear of isolation removed for a member of sensitivity 1 who sees "
            "the alert (0: no courage; 1 or more: no fear left). With the Big Five, the "
            "average member (sensitivity about 0.5) loses about half of it."
        ),
    )


class ClimateReinforcementParameters(ComponentParameters):
    """The reward moves a member's impression of the climate towards 1."""

    weight: float = Field(
        default=0.0,
        ge=0,
        le=1,
        description=(
            "Share of the gap between the impression and 1 closed by the reward, for an "
            "author of sensitivity 1 (0: no reinforcement)."
        ),
    )
    bystander_share: float = Field(
        default=0.0,
        ge=0,
        le=1,
        description=(
            "Share of the effect received by the members who did not write during the "
            "episode (0: none; 1: as much as the authors)."
        ),
    )


class NoPretextParameters(ComponentParameters):
    """The alert gives nothing new to say (default)."""


class SmallTalkParameters(ComponentParameters):
    """The sad dog gives a pretext for small talk, at most once per member and episode."""

    probability: float = Field(
        default=1.0,
        ge=0,
        le=1,
        description=(
            "Probability that a member of sensitivity 1 finds something to say about the sad "
            "dog in an episode; multiplied by the sensitivity of the member. Whether they "
            "dare to write it is decided as for any other message, without social risk."
        ),
    )


class ShareDistractionParameters(ComponentParameters):
    """A member who sees a signal loses a share of their time at work."""

    alert_share: float = Field(
        default=0.05,
        ge=0,
        le=1,
        description=(
            "Share of the time at work lost by a member of sensitivity 1 after a consultation "
            "where they see the alert, until the next one (0: no distraction). With the Big "
            "Five, the average member (sensitivity about 0.5) loses about half of it. No "
            "effect without tasks."
        ),
    )
    reward_share: float = Field(
        default=0.05,
        ge=0,
        le=1,
        description=(
            "The same for the reward (dog celebrating), with the sensitivity to the reward."
        ),
    )


@dataclass(frozen=True, slots=True)
class ClimateCourage:
    """Decision climate ``min(1, perceived + weight * sensitivity)`` when the alert is seen."""

    weight: float

    def decision_climate(self, perceived: float, *, alert: bool, sensitivity: float) -> float:
        """Raise the perceived climate when the alert is seen."""
        if not alert:
            return perceived
        return min(1.0, perceived + self.weight * sensitivity)

    def probability(self, probability: float, *, alert: bool, sensitivity: float) -> float:
        """Return ``probability`` unchanged."""
        return probability

    def fear_of_isolation(self, fear: float, *, alert: bool, sensitivity: float) -> float:
        """Return ``fear`` unchanged."""
        return fear


@dataclass(frozen=True, slots=True)
class LogOddsCourage:
    """Add ``weight * sensitivity`` to the log-odds of speaking when the alert is seen."""

    weight: float

    def decision_climate(self, perceived: float, *, alert: bool, sensitivity: float) -> float:
        """Return ``perceived`` unchanged."""
        return perceived

    def probability(self, probability: float, *, alert: bool, sensitivity: float) -> float:
        """Raise the log-odds of ``probability``; 0 and 1 stay as they are."""
        if not alert or probability in (0.0, 1.0):
            return probability
        log_odds = math.log(probability / (1 - probability)) + self.weight * sensitivity
        return 1 / (1 + math.exp(-log_odds))

    def fear_of_isolation(self, fear: float, *, alert: bool, sensitivity: float) -> float:
        """Return ``fear`` unchanged."""
        return fear


@dataclass(frozen=True, slots=True)
class FearCourage:
    """Fear ``fear * max(0, 1 - weight * sensitivity)`` when the alert is seen."""

    weight: float

    def decision_climate(self, perceived: float, *, alert: bool, sensitivity: float) -> float:
        """Return ``perceived`` unchanged."""
        return perceived

    def probability(self, probability: float, *, alert: bool, sensitivity: float) -> float:
        """Return ``probability`` unchanged."""
        return probability

    def fear_of_isolation(self, fear: float, *, alert: bool, sensitivity: float) -> float:
        """Lower the fear when the alert is seen; it never goes below 0."""
        if not alert:
            return fear
        return fear * max(0.0, 1.0 - self.weight * sensitivity)


@dataclass(frozen=True, slots=True)
class ClimateReinforcement:
    """Move the impression towards 1 by ``weight * sensitivity * share`` of the gap."""

    weight: float = 0.0
    bystander_share: float = 0.0

    def active(self) -> bool:
        """Whether ``weight`` is above 0."""
        return self.weight > 0

    def reinforce(self, impression: float, *, author: bool, sensitivity: float) -> float:
        """Return the reinforced impression."""
        share = 1.0 if author else self.bystander_share
        return impression + self.weight * sensitivity * share * (1 - impression)


@dataclass(frozen=True, slots=True)
class NoPretext:
    """No pretext."""

    def active(self) -> bool:
        """Return false."""
        return False

    def appears(self, uniform: float, *, sensitivity: float) -> bool:
        """Return false."""
        return False


@dataclass(frozen=True, slots=True)
class SmallTalk:
    """A pretext per episode with the chance ``probability * sensitivity``."""

    probability: float = 1.0

    def active(self) -> bool:
        """Return true: the type exists even with a probability of 0."""
        return True

    def appears(self, uniform: float, *, sensitivity: float) -> bool:
        """Return whether ``u < p``; strict, so that a probability of 0 never gives one."""
        return uniform < self.probability * sensitivity


@dataclass(frozen=True, slots=True)
class ShareDistraction:
    """Lose ``alert_share`` or ``reward_share``, times the sensitivity to that signal."""

    alert_share: float = 0.05
    reward_share: float = 0.05

    def lost_share(
        self, *, alert: bool, reward: bool, proxy_sensitivity: float, reward_sensitivity: float
    ) -> float:
        """Return the share lost; the larger one if a proxy gives both signals at once."""
        return max(
            self.alert_share * proxy_sensitivity if alert else 0.0,
            self.reward_share * reward_sensitivity if reward else 0.0,
        )


def _climate_courage(parameters: ClimateCourageParameters) -> ClimateCourage:
    return ClimateCourage(parameters.weight)


def _log_odds_courage(parameters: LogOddsCourageParameters) -> LogOddsCourage:
    return LogOddsCourage(parameters.weight)


def _fear_courage(parameters: FearCourageParameters) -> FearCourage:
    return FearCourage(parameters.weight)


def _climate_reinforcement(parameters: ClimateReinforcementParameters) -> ClimateReinforcement:
    return ClimateReinforcement(parameters.weight, parameters.bystander_share)


def _no_pretext(parameters: NoPretextParameters) -> NoPretext:
    return NoPretext()


def _small_talk(parameters: SmallTalkParameters) -> SmallTalk:
    return SmallTalk(parameters.probability)


def _share_distraction(parameters: ShareDistractionParameters) -> ShareDistraction:
    return ShareDistraction(parameters.alert_share, parameters.reward_share)


def register_reactions(registry: Registry) -> None:
    """Add the extension points of the reactions and their components to ``registry``."""
    registry.add_extension_point(COURAGE)
    registry.register(COURAGE, Component("climate", ClimateCourageParameters, _climate_courage))
    registry.register(COURAGE, Component("log_odds", LogOddsCourageParameters, _log_odds_courage))
    registry.register(COURAGE, Component("fear", FearCourageParameters, _fear_courage))
    registry.add_extension_point(REINFORCEMENT)
    registry.register(
        REINFORCEMENT,
        Component("climate", ClimateReinforcementParameters, _climate_reinforcement),
    )
    registry.add_extension_point(PRETEXT_REACTION)
    registry.register(PRETEXT_REACTION, Component("none", NoPretextParameters, _no_pretext))
    registry.register(PRETEXT_REACTION, Component("small_talk", SmallTalkParameters, _small_talk))
    registry.add_extension_point(DISTRACTION)
    registry.register(
        DISTRACTION, Component("share", ShareDistractionParameters, _share_distraction)
    )
