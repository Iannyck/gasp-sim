"""From personality to the mechanical parameters of a member (``personality_mapper``, ODD 7.1).

The translation of a personality profile into the parameters used by the model is a
replaceable component; its links and coefficients are modelling assumptions (ODD 7.1,
ADR-0020, ADR-0022). A parameter appears only at the step where it has an effect (step 6
decision D5). Since step 6.5 a member has five such parameters:

- ``proxy_sensitivity``: how much the alert of the proxy gives a member courage, from
  agreeableness (A): the sad dog seeks an empathy-driven response [article], and
  agreeableness is the trait of empathy and concern for others [modelling assumption];
- ``reward_sensitivity``: how much its reward reinforces a member, from extraversion (E),
  which a part of the literature links to the sensitivity to rewards [modelling
  assumption];
- ``speak_propensity``: the propensity to speak up, from extraversion (E) [modelling
  assumption]; it enters the probability of speaking (:mod:`gasp_sim.model.expression`);
- ``fear_of_isolation``: the fear of being isolated for what one says, from neuroticism
  (N) [modelling assumption]; it weighs the social risk of a message in the probability
  of expressing it (:mod:`gasp_sim.model.expression`). The spiral of silence rests on this
  fear [theory]; its link to neuroticism is an assumption of this model (ADR-0022);
- ``work_diligence``: how careful the member is at work, from conscientiousness (C)
  [modelling assumption]; it lowers the risk that a task fails
  (:mod:`gasp_sim.model.tasks`, ADR-0031), and has no effect without tasks.

Three components:

- ``fixed`` (``article`` preset): the same values for every member, without profile;
- ``big_five`` (default): each member gets a profile drawn trait by trait, then translated;
- ``listed``: the profile of each member is given in the configuration file.

Only the traits that have an effect appear: extraversion and agreeableness since step 6.3,
neuroticism since step 6.4, conscientiousness since step 6.5. Each parameter is a linear
function of its trait, ``low + (high - low) * trait``, the identity by default. Without
profile (``fixed``), the fear of isolation and the diligence are 0.5 unless given. In
``listed``, conscientiousness may be left out (0.5), so that the files written before step
6.5 stay valid.

Draws
-----
The ``personality`` stream of a member gives one seed per trait of the Big Five, always
five, in a fixed order (openness, conscientiousness, extraversion, agreeableness,
neuroticism); each trait is drawn from its own generator. Changing the distribution of one
trait, or adding a trait in a later step, therefore never changes the draws of the others:
neuroticism, drawn since step 6.4 from the fifth seed, and conscientiousness, drawn since
step 6.5 from the second, left the other traits as they were.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Annotated, Any, Protocol, Self, runtime_checkable

import numpy as np
from pydantic import Field, model_validator

from gasp_sim.config.base import ComponentParameters, ConfigSection, Slot
from gasp_sim.model.distributions import DISTRIBUTION, Distribution
from gasp_sim.registry import Component, ExtensionPoint, Registry

__all__ = [
    "BIG_FIVE",
    "PERSONALITY_MAPPER",
    "BigFiveParameters",
    "BigFivePersonality",
    "FixedParameters",
    "FixedPersonality",
    "LinearRange",
    "ListedParameters",
    "ListedPersonality",
    "PersonalityMapper",
    "ProfileParameters",
    "RangeParameters",
    "TraitLawsParameters",
    "Traits",
    "register_personality_mappers",
]

#: The traits of the Big Five, in the fixed order of their random sub-streams.
BIG_FIVE = ("openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism")

#: Traits that have an effect in the model (step 6.5).
_USED = ("extraversion", "agreeableness", "neuroticism", "conscientiousness")


@dataclass(frozen=True, slots=True)
class Traits:
    """Mechanical parameters of a member that come from their personality.

    Attributes
    ----------
    proxy_sensitivity : float
        Sensitivity to the alert of the proxy, in [0, 1].
    reward_sensitivity : float
        Sensitivity to the reward of the proxy, in [0, 1].
    speak_propensity : float
        Propensity to speak up, in [0, 1]; 0.5 is neutral.
    fear_of_isolation : float
        Fear of being isolated for what one says, in [0, 1]; 0.5 is average.
    profile : mapping of str to float
        Scores of the traits of the Big Five that the member has, by name, in [0, 1];
        empty without profile.
    work_diligence : float
        Diligence at work, in [0, 1]; 0.5 is average.
    """

    proxy_sensitivity: float
    reward_sensitivity: float
    speak_propensity: float = 0.5
    fear_of_isolation: float = 0.5
    profile: Mapping[str, float] = field(default_factory=dict)
    work_diligence: float = 0.5


@runtime_checkable
class PersonalityMapper(Protocol):
    """Gives the traits of each member (``personality_mapper``)."""

    def traits(self, agent: int, rng: np.random.Generator) -> Traits:
        """Return the traits of member ``agent``.

        ``rng`` is the ``personality`` stream of the member, for components that draw.
        """


#: Extension point of the translations of personality into parameters.
PERSONALITY_MAPPER: ExtensionPoint[PersonalityMapper] = ExtensionPoint(
    "personality_mapper",
    PersonalityMapper,
    summary="Parameters of each member that come from their personality.",
)


# --------------------------------------------------------------------------- parameters


class FixedParameters(ComponentParameters):
    """The same parameters for every member, without personality profile."""

    proxy_sensitivity: float = Field(
        default=1.0,
        ge=0,
        le=1,
        description="Sensitivity to the alert of the proxy (courage), from 0 to 1.",
    )
    reward_sensitivity: float = Field(
        default=1.0,
        ge=0,
        le=1,
        description="Sensitivity to the reward of the proxy (reinforcement), from 0 to 1.",
    )
    speak_propensity: float = Field(
        default=0.5,
        ge=0,
        le=1,
        description="Propensity to speak up, from 0 to 1 (0.5: neutral).",
    )
    fear_of_isolation: float = Field(
        default=0.5,
        ge=0,
        le=1,
        description=(
            "Fear of being isolated for what one says, from 0 to 1 (0.5: average); it weighs "
            "the social risk of a message."
        ),
    )
    work_diligence: float = Field(
        default=0.5,
        ge=0,
        le=1,
        description=(
            "Diligence at work, from 0 to 1 (0.5: average); it lowers the risk that a task "
            "fails, and has no effect without tasks."
        ),
    )


class RangeParameters(ConfigSection):
    """A parameter as a linear function of its trait: ``low + (high - low) * trait``."""

    low: float = Field(default=0.0, ge=0, le=1, description="Value for a trait of 0.")
    high: float = Field(default=1.0, ge=0, le=1, description="Value for a trait of 1.")

    @model_validator(mode="after")
    def _check_order(self) -> Self:
        if self.low > self.high:
            raise ValueError(
                f"low ({self.low:g}) must not exceed high ({self.high:g}): the parameter "
                "grows with its trait"
            )
        return self


def _bound_later() -> Any:
    """Return the placeholder default of a section holding components.

    Binding the schema to a registry replaces it with the defaults of the components
    (ADR-0018); the unbound schema is never used to validate a file.
    """
    return None


class TraitLawsParameters(ConfigSection):
    """Distribution of each trait in the team (traits drawn independently)."""

    extraversion: Annotated[ComponentParameters, Slot(DISTRIBUTION, default="beta")] = Field(
        description="Distribution of extraversion (E)."
    )
    agreeableness: Annotated[ComponentParameters, Slot(DISTRIBUTION, default="beta")] = Field(
        description="Distribution of agreeableness (A)."
    )
    neuroticism: Annotated[ComponentParameters, Slot(DISTRIBUTION, default="beta")] = Field(
        description="Distribution of neuroticism (N)."
    )
    conscientiousness: Annotated[ComponentParameters, Slot(DISTRIBUTION, default="beta")] = Field(
        description="Distribution of conscientiousness (C)."
    )


def _range(description: str) -> Any:
    """Return the field of a parameter that comes from a trait (identity by default)."""
    return Field(default_factory=RangeParameters, description=description)


_PROXY_SENSITIVITY = "Sensitivity to the alert of the proxy, from agreeableness."
_REWARD_SENSITIVITY = "Sensitivity to the reward of the proxy, from extraversion."
_SPEAK_PROPENSITY = "Propensity to speak up, from extraversion."
_FEAR_OF_ISOLATION = "Fear of being isolated for what one says, from neuroticism."
_WORK_DILIGENCE = "Diligence at work (fewer failed tasks), from conscientiousness."


class BigFiveParameters(ComponentParameters):
    """A Big Five profile drawn for each member, then translated into parameters."""

    traits: TraitLawsParameters = Field(
        default_factory=_bound_later,
        description="Distribution of each trait in the team.",
    )
    proxy_sensitivity: RangeParameters = _range(_PROXY_SENSITIVITY)
    reward_sensitivity: RangeParameters = _range(_REWARD_SENSITIVITY)
    speak_propensity: RangeParameters = _range(_SPEAK_PROPENSITY)
    fear_of_isolation: RangeParameters = _range(_FEAR_OF_ISOLATION)
    work_diligence: RangeParameters = _range(_WORK_DILIGENCE)


class ProfileParameters(ConfigSection):
    """Personality profile of one member (scores in [0, 1])."""

    extraversion: float = Field(ge=0, le=1, description="Extraversion (E).")
    agreeableness: float = Field(ge=0, le=1, description="Agreeableness (A).")
    neuroticism: float = Field(ge=0, le=1, description="Neuroticism (N).")
    conscientiousness: float = Field(
        default=0.5,
        ge=0,
        le=1,
        description="Conscientiousness (C); it only has an effect with tasks.",
    )


class ListedParameters(ComponentParameters):
    """The Big Five profile of each member, given member by member, then translated."""

    profiles: tuple[ProfileParameters, ...] = Field(
        min_length=1,
        description="One profile per member, in the order of the members (from member 0).",
    )
    proxy_sensitivity: RangeParameters = _range(_PROXY_SENSITIVITY)
    reward_sensitivity: RangeParameters = _range(_REWARD_SENSITIVITY)
    speak_propensity: RangeParameters = _range(_SPEAK_PROPENSITY)
    fear_of_isolation: RangeParameters = _range(_FEAR_OF_ISOLATION)
    work_diligence: RangeParameters = _range(_WORK_DILIGENCE)


# --------------------------------------------------------------------------- components


@dataclass(frozen=True, slots=True)
class LinearRange:
    """``low + (high - low) * trait``."""

    low: float = 0.0
    high: float = 1.0

    def __call__(self, trait: float) -> float:
        """Return the parameter for ``trait``."""
        return self.low + (self.high - self.low) * trait


@dataclass(frozen=True, slots=True)
class FixedPersonality:
    """Give every member the same parameters; no profile, no draw."""

    proxy_sensitivity: float = 1.0
    reward_sensitivity: float = 1.0
    speak_propensity: float = 0.5
    fear_of_isolation: float = 0.5
    work_diligence: float = 0.5

    def traits(self, agent: int, rng: np.random.Generator) -> Traits:
        """Return the configured parameters."""
        return Traits(
            self.proxy_sensitivity,
            self.reward_sensitivity,
            self.speak_propensity,
            self.fear_of_isolation,
            work_diligence=self.work_diligence,
        )


@dataclass(frozen=True, slots=True)
class _Mapping:
    """Translation of a profile into parameters (shared by ``big_five`` and ``listed``)."""

    proxy_sensitivity: LinearRange = LinearRange()
    reward_sensitivity: LinearRange = LinearRange()
    speak_propensity: LinearRange = LinearRange()
    fear_of_isolation: LinearRange = LinearRange()
    work_diligence: LinearRange = LinearRange()

    def translate(self, profile: Mapping[str, float]) -> Traits:
        """Return the parameters of a member of ``profile``."""
        return Traits(
            proxy_sensitivity=self.proxy_sensitivity(profile["agreeableness"]),
            reward_sensitivity=self.reward_sensitivity(profile["extraversion"]),
            speak_propensity=self.speak_propensity(profile["extraversion"]),
            fear_of_isolation=self.fear_of_isolation(profile["neuroticism"]),
            profile=dict(profile),
            work_diligence=self.work_diligence(profile.get("conscientiousness", 0.5)),
        )


@dataclass(frozen=True, slots=True)
class BigFivePersonality:
    """Draw a profile trait by trait, each from its own generator, then translate it."""

    laws: Mapping[str, Distribution]
    mapping: _Mapping = _Mapping()

    def traits(self, agent: int, rng: np.random.Generator) -> Traits:
        """Draw the profile of member ``agent`` and return its parameters."""
        # One seed per trait of the Big Five, always five, in the fixed order of BIG_FIVE.
        seeds = rng.integers(0, 2**63, size=len(BIG_FIVE), dtype=np.int64)
        generators = {
            name: np.random.Generator(np.random.PCG64DXSM(int(seed)))
            for name, seed in zip(BIG_FIVE, seeds, strict=True)
        }
        profile = {name: self.laws[name].draw(generators[name]) for name in _USED}
        return self.mapping.translate(profile)


@dataclass(frozen=True, slots=True)
class ListedPersonality:
    """Take the profile of each member from a list; no draw."""

    profiles: tuple[Mapping[str, float], ...]
    mapping: _Mapping = _Mapping()

    def traits(self, agent: int, rng: np.random.Generator) -> Traits:
        """Return the parameters of the profile of member ``agent``."""
        if agent >= len(self.profiles):
            raise ValueError(
                f"The personality lists {len(self.profiles)} profiles, but member {agent} "
                "has none: give one profile per member."
            )
        return self.mapping.translate(self.profiles[agent])


def _fixed(parameters: FixedParameters) -> FixedPersonality:
    return FixedPersonality(
        parameters.proxy_sensitivity,
        parameters.reward_sensitivity,
        parameters.speak_propensity,
        parameters.fear_of_isolation,
        parameters.work_diligence,
    )


def _mapping(parameters: BigFiveParameters | ListedParameters) -> _Mapping:
    def linear(selection: RangeParameters) -> LinearRange:
        return LinearRange(selection.low, selection.high)

    return _Mapping(
        linear(parameters.proxy_sensitivity),
        linear(parameters.reward_sensitivity),
        linear(parameters.speak_propensity),
        linear(parameters.fear_of_isolation),
        linear(parameters.work_diligence),
    )


def _big_five(parameters: BigFiveParameters, components: Mapping[str, Any]) -> BigFivePersonality:
    laws = {name: components[f"traits.{name}"] for name in _USED}
    return BigFivePersonality(laws, _mapping(parameters))


def _listed(parameters: ListedParameters) -> ListedPersonality:
    profiles = tuple(
        {
            "extraversion": profile.extraversion,
            "agreeableness": profile.agreeableness,
            "neuroticism": profile.neuroticism,
            "conscientiousness": profile.conscientiousness,
        }
        for profile in parameters.profiles
    )
    return ListedPersonality(profiles, _mapping(parameters))


def register_personality_mappers(registry: Registry) -> None:
    """Add the extension point and its built-in components to ``registry``."""
    registry.add_extension_point(PERSONALITY_MAPPER)
    registry.register(PERSONALITY_MAPPER, Component("fixed", FixedParameters, _fixed))
    registry.register(PERSONALITY_MAPPER, Component("big_five", BigFiveParameters, _big_five))
    registry.register(PERSONALITY_MAPPER, Component("listed", ListedParameters, _listed))
