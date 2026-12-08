"""Configuration of the GASP model: schema, built-in components and presets.

Every modelling assumption is a replaceable component, chosen by name in a configuration
file with its own parameters (dev-conventions §9.1). A setting appears only once it has an
effect in the model: neuroticism and conscientiousness, the social risk of message types
and tasks come in later steps.

The defaults are those of the model of this project; the ``article`` preset reconstructs
the setting of the simulation of the article, with the proxy (independent re-implementation
from its published description). Its control condition is the same preset with
``proxy: none`` (see ``examples/configs/article_control.yaml``).

Speech models (ADR-0004, ADR-0021) are presets that only set ``message_types`` and
``expression_policy``; they are combined with a setting in a list of presets, as in
``preset: [article, two_stage]``:

- ``single_type``: the single type ``generic``, always present for one consultation,
  policy ``independent`` (the article's speech model; included in ``article``);
- ``independent_types``: the six types, always present, ``independent`` (option A);
- ``two_stage``: the six types, always present, ``gate_then_choose`` (option B);
- ``intentions``: the six types at a rate, with a lifetime in hours, ``independent``
  (option C, the default).

The tables, summaries and construction of a run from a loaded file live in
:mod:`gasp_sim.experiment.gasp`, since the model does not depend on the recording layer.
"""

from __future__ import annotations

import re
from typing import Annotated, Any

from pydantic import Field, field_validator

from gasp_sim.config.base import ComponentParameters, ConfigSection, Hours, ReplacedWhole
from gasp_sim.config.schema import RunSettings, Slot
from gasp_sim.model.climate import CLIMATE_RULE, register_climate_rules
from gasp_sim.model.distributions import DISTRIBUTION, register_distributions
from gasp_sim.model.expression import EXPRESSION_PROBABILITY, register_expression_probabilities
from gasp_sim.model.intentions import (
    GENERIC,
    MessageTypeParameters,
    register_intention_components,
)
from gasp_sim.model.perception import CLIMATE_PERCEPTION, register_perceptions
from gasp_sim.model.personality import PERSONALITY_MAPPER, register_personality_mappers
from gasp_sim.model.policies import EXPRESSION_POLICY, register_expression_policies
from gasp_sim.model.proxy import AFFECTIVE_PROXY, register_proxies
from gasp_sim.model.reactions import COURAGE, REINFORCEMENT, register_reactions
from gasp_sim.model.reading import READING_HABIT, register_reading_habits
from gasp_sim.model.rhythms import WORK_RHYTHM, register_rhythms
from gasp_sim.registry import Preset, Registry

__all__ = [
    "ARTICLE",
    "ARTICLE_THRESHOLD",
    "BALES_TYPES",
    "INDEPENDENT_TYPES",
    "INTENTIONS",
    "PLUGIN_GROUP",
    "SINGLE_TYPE",
    "SPEECH_MODELS",
    "TWO_STAGE",
    "GaspConfig",
    "Reactions",
    "default_registry",
]

#: Entry-point group in which installed packages advertise GASP plugins (ADR-0016).
PLUGIN_GROUP = "gasp_sim.plugins"


def _bound_later() -> Any:
    """Return the placeholder default of a section holding components.

    Binding the schema to a registry replaces it with the defaults of the components
    (ADR-0018); the unbound schema is never used to validate a file.
    """
    return None


class Reactions(ConfigSection):
    """Reactions of the members to the signal of the proxy (ODD 7.5)."""

    courage: Annotated[ComponentParameters, Slot(COURAGE, default="climate")] = Field(
        description="How the alert of the proxy (dog waiting) changes the decision to speak."
    )
    reinforcement: Annotated[ComponentParameters, Slot(REINFORCEMENT, default="climate")] = Field(
        description=(
            "How the reward of the proxy (dog celebrating) changes a member's impression "
            "of the climate."
        )
    )


#: The six default message types and their domains, a simplified adaptation inspired by
#: Bales (1950) [modelling assumption].
BALES_TYPES: dict[str, str] = {
    "help_request": "task",
    "disagreement": "task",
    "question": "task",
    "help_response": "task",
    "status_update": "task",
    "socio_emotional": "socio_emotional",
}

#: Rate of every type in the ``intentions`` speech model, per working hour, and lifetime
#: of its intentions, in working hours [modelling assumptions, ADR-0021]. With six types at
#: 0.5 per hour and consultations every 30 minutes, at most 1 - exp(-6 * 0.5 * 0.5), about
#: 78 %, of the members have something new to say at a consultation.
INTENTION_RATE_PER_HOUR = 0.5
INTENTION_LIFETIME_HOURS = 2.0

_CODE = re.compile(r"[a-z][a-z0-9_]*")


def _always_types(codes: dict[str, str]) -> dict[str, Any]:
    return {
        code: {"domain": domain, "source": "always", "lifetime": "consultation"}
        for code, domain in codes.items()
    }


_SINGLE_TYPE_VALUES: dict[str, Any] = {
    "message_types": _always_types({GENERIC: "unspecified"}),
    "expression_policy": "independent",
}
_INTENTIONS_TYPES: dict[str, Any] = {
    code: {
        "domain": domain,
        "source": {"type": "rate", "per_hour": INTENTION_RATE_PER_HOUR},
        "lifetime": {"type": "hours", "hours": INTENTION_LIFETIME_HOURS},
    }
    for code, domain in BALES_TYPES.items()
}


def _default_types() -> Any:
    """Return the default message types as plain data; validated when the schema is bound."""
    return _INTENTIONS_TYPES


class GaspConfig(RunSettings):
    """Configuration of the GASP model."""

    team_size: int = Field(default=8, ge=3, le=12, description="Number of team members.")
    psychological_safety: Annotated[ComponentParameters, Slot(DISTRIBUTION, default="uniform")] = (
        Field(description="Distribution of the psychological safety of the members.")
    )
    rhythm: Annotated[ComponentParameters, Slot(WORK_RHYTHM, default="synchronous")] = Field(
        description="When the members consult the team channel."
    )
    reading: Annotated[ComponentParameters, Slot(READING_HABIT, default="recent")] = Field(
        description="Which messages a member reads at a consultation."
    )
    perception: Annotated[
        ComponentParameters, Slot(CLIMATE_PERCEPTION, default="individual_memory")
    ] = Field(description="What climate each member perceives when deciding to speak.")
    initial_climate: float = Field(
        default=0.5,
        ge=0,
        le=1,
        description="Climate of the team before the first update (0.5: neutral).",
    )
    participation_window_hours: Annotated[Hours, Field(gt=0)] = Field(
        default=0.5,
        description=(
            "Window over which the participation of the team is measured, in working hours."
        ),
    )
    climate_rule: Annotated[ComponentParameters, Slot(CLIMATE_RULE, default="ema")] = Field(
        description="How the climate follows the participation."
    )
    expression: Annotated[ComponentParameters, Slot(EXPRESSION_PROBABILITY, default="logistic")] = (
        Field(description="Probability that a member expresses an intention at a consultation.")
    )
    message_types: Annotated[dict[str, MessageTypeParameters], ReplacedWhole()] = Field(
        default_factory=_default_types,
        description=(
            "Message types, by code (lowercase letters, digits and '_'): their domain and the "
            "source and lifetime of their intentions. Replaced as a whole, not type by type, "
            "when given over a preset."
        ),
    )
    expression_policy: Annotated[
        ComponentParameters, Slot(EXPRESSION_POLICY, default="independent")
    ] = Field(description="Which pending intentions a member expresses at a consultation.")
    personality: Annotated[ComponentParameters, Slot(PERSONALITY_MAPPER, default="big_five")] = (
        Field(description="Personality of the members and the parameters that come from it.")
    )
    proxy: Annotated[ComponentParameters, Slot(AFFECTIVE_PROXY, default="gasp")] = Field(
        description="The affective proxy of the team ('none': control condition)."
    )
    reactions: Reactions = Field(
        default_factory=_bound_later,
        description="Reactions of the members to the signal of the proxy.",
    )

    @field_validator("message_types")
    @classmethod
    def _check_codes(cls, types: dict[str, Any]) -> dict[str, Any]:
        if not types:
            raise ValueError("give at least one message type")
        wrong = [code for code in types if _CODE.fullmatch(code) is None]
        if wrong:
            raise ValueError(
                f"invalid code {wrong[0]!r}: a code starts with a lowercase letter, followed "
                "by lowercase letters, digits or '_'"
            )
        return types


_ARTICLE_VALUES: dict[str, Any] = {
    "team_size": 8,
    "hours": 50,
    "psychological_safety": {"type": "uniform", "low": 0.0, "high": 1.0},
    "rhythm": {"type": "synchronous", "period_hours": 0.5},
    "reading": {"type": "recent", "hours": 0.5},
    "perception": {"type": "shared"},
    "initial_climate": 0.5,
    "participation_window_hours": 0.5,
    "climate_rule": {"type": "ema", "inertia_hours": 0.5},
    "expression": {
        "type": "logistic",
        "intercept": -0.5,
        "safety_weight": 2.0,
        "climate_weight": 2.0,
        "propensity_weight": 1.0,
    },
    "personality": {
        "type": "fixed",
        "proxy_sensitivity": 1.0,
        "reward_sensitivity": 1.0,
        "speak_propensity": 0.5,
    },
    "proxy": {
        "type": "gasp",
        "trigger": {
            "type": "participation",
            "threshold": 0.5,
            "window_hours": 0.5,
            "resume_margin": 0.0,
        },
        "celebrating_hours": 0.5,
        "evaluation_period_hours": None,
        "start_after_hours": 0.0,
    },
    "reactions": {
        "courage": {"type": "climate", "weight": 0.2},
        "reinforcement": {"type": "climate", "weight": 0.0, "bystander_share": 0.0},
    },
    **_SINGLE_TYPE_VALUES,
}

#: Reconstruction of the setting of the article's simulation: 8 members, 100 consultation
#: cycles of 30 minutes (50 working hours), safety drawn uniformly in [0, 1], a neutral
#: initial climate perceived by everyone, members without personality profile (all alike, as
#: in the article), and the dog GASP, sad when the participation of the last cycle falls
#: below a threshold.
ARTICLE = Preset(
    "article",
    _ARTICLE_VALUES,
    summary=(
        "Setting of the simulation of the article (independent re-implementation): 8 members, "
        "50 working hours, consultations every 30 minutes, climate shared by everyone, GASP "
        "sad below a participation threshold. Control condition: add 'proxy: none'."
    ),
)

#: The ``article`` preset with the literal reading of the article's climate rule.
ARTICLE_THRESHOLD = Preset(
    "article_threshold",
    {
        **_ARTICLE_VALUES,
        "climate_rule": {"type": "threshold", "threshold": 0.5, "rate_per_hour": 0.1},
    },
    summary=(
        "The 'article' preset with a threshold climate rule, the literal reading of the "
        "article; the level reached then depends mostly on the threshold."
    ),
)


#: The article's speech model: one type, always present for one consultation.
SINGLE_TYPE = Preset(
    "single_type",
    _SINGLE_TYPE_VALUES,
    summary=(
        "Speech model of the article: a single type 'generic', always present for one "
        "consultation, policy 'independent'. Combine it with a setting: "
        "preset: [<setting>, single_type]."
    ),
)

#: Option A of ADR-0004: one independent decision per type.
INDEPENDENT_TYPES = Preset(
    "independent_types",
    {"message_types": _always_types(BALES_TYPES), "expression_policy": "independent"},
    summary=(
        "Speech model A: the six types, always present for one consultation, each "
        "expressed or not independently (participation rises with the number of types)."
    ),
)

#: Option B of ADR-0004: decide to speak, then choose a type.
TWO_STAGE = Preset(
    "two_stage",
    {"message_types": _always_types(BALES_TYPES), "expression_policy": "gate_then_choose"},
    summary=(
        "Speech model B: the six types, always present for one consultation; decide "
        "whether to speak, then express one of them."
    ),
)

#: Option C of ADR-0004, the default: intentions at a rate, then expression.
INTENTIONS = Preset(
    "intentions",
    {"message_types": _INTENTIONS_TYPES, "expression_policy": "independent"},
    summary=(
        "Speech model C (default): the six types at 0.5 intention per working hour each, "
        "pending for at most 2 hours, each expressed or not independently."
    ),
)

#: Presets that only choose the speech model.
SPEECH_MODELS = (SINGLE_TYPE, INDEPENDENT_TYPES, TWO_STAGE, INTENTIONS)


def default_registry() -> Registry:
    """Return a registry with the built-in components and presets of the GASP model."""
    registry = Registry()
    register_distributions(registry)
    register_rhythms(registry)
    register_reading_habits(registry)
    register_perceptions(registry)
    register_climate_rules(registry)
    register_expression_probabilities(registry)
    register_intention_components(registry)
    register_expression_policies(registry)
    register_personality_mappers(registry)
    register_proxies(registry)
    register_reactions(registry)
    registry.add_preset(ARTICLE)
    registry.add_preset(ARTICLE_THRESHOLD)
    for preset in SPEECH_MODELS:
        registry.add_preset(preset)
    return registry
