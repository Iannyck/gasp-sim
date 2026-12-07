"""From personality to the mechanical parameters of a member (``personality_mapper``, ODD 2.1).

The translation of a personality profile into the parameters used by the model is a
replaceable component; its coefficients are modelling assumptions (ODD 2.1). A parameter
appears only at the step where it has an effect (step 6 decision D5). Step 6.2 brings the
two sensitivities to the proxy, kept apart because the two signals act at different
moments (ADR-0019):

- ``proxy_sensitivity``: how much the alert of the proxy gives a member courage;
- ``reward_sensitivity``: how much its reward reinforces a member.

Version 6.2 has one component, ``fixed``: the same values for every member, 1 by default.
Values drawn from a Big Five profile come at step 6.3; the ``personality`` stream of each
member is already given to the component for that purpose.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import numpy as np
from pydantic import Field

from gasp_sim.config.base import ComponentParameters
from gasp_sim.registry import Component, ExtensionPoint, Registry

__all__ = [
    "PERSONALITY_MAPPER",
    "FixedParameters",
    "FixedPersonality",
    "PersonalityMapper",
    "Traits",
    "register_personality_mappers",
]


@dataclass(frozen=True, slots=True)
class Traits:
    """Mechanical parameters of a member that come from their personality.

    Attributes
    ----------
    proxy_sensitivity : float
        Sensitivity to the alert of the proxy, in [0, 1].
    reward_sensitivity : float
        Sensitivity to the reward of the proxy, in [0, 1].
    """

    proxy_sensitivity: float
    reward_sensitivity: float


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


class FixedParameters(ComponentParameters):
    """The same sensitivities for every member."""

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


@dataclass(frozen=True, slots=True)
class FixedPersonality:
    """Give every member the same traits; draws nothing."""

    proxy_sensitivity: float = 1.0
    reward_sensitivity: float = 1.0

    def traits(self, agent: int, rng: np.random.Generator) -> Traits:
        """Return the configured traits."""
        return Traits(self.proxy_sensitivity, self.reward_sensitivity)


def _fixed(parameters: FixedParameters) -> FixedPersonality:
    return FixedPersonality(parameters.proxy_sensitivity, parameters.reward_sensitivity)


def register_personality_mappers(registry: Registry) -> None:
    """Add the extension point and its built-in components to ``registry``."""
    registry.add_extension_point(PERSONALITY_MAPPER)
    registry.register(PERSONALITY_MAPPER, Component("fixed", FixedParameters, _fixed))
