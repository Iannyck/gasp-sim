"""Configuration of the GASP model: schema, built-in components and presets.

Every modelling assumption is a replaceable component, chosen by name in a configuration
file with its own parameters (dev-conventions §9.1). A setting appears only once it has an
effect in the model.

The defaults are those of the model of this project; the ``article`` preset reconstructs
the setting of the simulation of the article, with the proxy (independent re-implementation
from its published description). Its control condition is the same preset with
``proxy: none`` (see ``examples/configs/article_control.yaml``).

Speech models (ADR-0004, ADR-0021, ADR-0022) are presets that only set ``message_types``,
``expression_policy`` and the ``intercept`` of the logistic expression probability; they
are combined with a setting in a list of presets, as in ``preset: [article, two_stage]``:

- ``single_type``: the single type ``generic``, always present for one consultation,
  policy ``independent`` (the article's speech model; included in ``article``);
- ``independent_types``: the six types, always present, ``independent`` (option A);
- ``two_stage``: the six types, always present, ``gate_then_choose`` (option B);
- ``intentions``: the six types at a rate, with a lifetime in hours, ``independent``
  (option C, the default).

Each speech model sets the ``intercept`` with which a member of average safety, propensity
and fear, in a neutral climate, speaks at about 38 % of their consultations (ADR-0022):
how often a member speaks depends on how many types they can express and how often they
have something to say, so the same intercept would not mean the same baseline. A speech
model sets the ``logistic`` expression probability with this intercept, its other weights
unchanged (or at their defaults). Given *after* a preset that chooses ``linear``, it would
bring back ``logistic``: give the speech model first, or the expression probability in the
file.

The preset ``work`` adds simulated work to the speech model ``intentions`` and links the two
(ADR-0032): a blocked member may ask for help, colleagues may answer, and a finished task
gives news. These events replace the rates of three of the six types. Like a speech model,
it is combined with a setting (``preset: [article, work]``) and sets its own intercept.

The tables, summaries and construction of a run from a loaded file live in
:mod:`gasp_sim.experiment.gasp`, since the model does not depend on the recording layer.
"""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from pydantic import Field, field_validator

from gasp_sim.config.base import ComponentParameters, ConfigSection, Hours, ReplacedWhole
from gasp_sim.config.schema import RunSettings, Slot
from gasp_sim.model.climate import CLIMATE_RULE, register_climate_rules
from gasp_sim.model.distributions import DISTRIBUTION, register_distributions
from gasp_sim.model.expression import EXPRESSION_PROBABILITY, register_expression_probabilities
from gasp_sim.model.helping import register_help_models
from gasp_sim.model.intentions import (
    GENERIC,
    MessageTypeParameters,
    register_intention_components,
)
from gasp_sim.model.perception import CLIMATE_PERCEPTION, register_perceptions
from gasp_sim.model.personality import PERSONALITY_MAPPER, register_personality_mappers
from gasp_sim.model.policies import EXPRESSION_POLICY, register_expression_policies
from gasp_sim.model.proxy import AFFECTIVE_PROXY, register_proxies
from gasp_sim.model.reactions import (
    COURAGE,
    DISTRACTION,
    PRETEXT_REACTION,
    REINFORCEMENT,
    register_reactions,
)
from gasp_sim.model.reading import READING_HABIT, register_reading_habits
from gasp_sim.model.rhythms import WORK_RHYTHM, register_rhythms
from gasp_sim.model.tasks import TASK_MODEL, register_task_components
from gasp_sim.registry import Preset, Registry

__all__ = [
    "ARTICLE",
    "ARTICLE_THRESHOLD",
    "BALES_TYPES",
    "INDEPENDENT_TYPES",
    "INTENTIONS",
    "PLUGIN_GROUP",
    "SINGLE_TYPE",
    "SOCIAL_RISKS",
    "SPEECH_INTERCEPTS",
    "SPEECH_MODELS",
    "TWO_STAGE",
    "WORK",
    "WORK_INTERCEPT",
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
    distraction: Annotated[ComponentParameters, Slot(DISTRACTION, default="share")] = Field(
        description=(
            "How much of their time at work a member loses when they see the proxy awake (dog "
            "waiting or celebrating). No effect without tasks."
        )
    )
    pretext: Annotated[ComponentParameters, Slot(PRETEXT_REACTION, default="none")] = Field(
        description=(
            "Whether the alert of the proxy (dog waiting) gives members something new to say: "
            "small talk about the dog, without social risk, of the message type 'pretext'."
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

#: Social risk of the six default message types, from 0 to 1 [modelling assumptions,
#: ADR-0022]: the order rests on the literature on psychological safety and voice (asking
#: for help and disagreeing are the most exposed); the values are to be explored.
SOCIAL_RISKS: dict[str, float] = {
    "help_request": 1.0,
    "disagreement": 1.0,
    "question": 0.6,
    "help_response": 0.3,
    "status_update": 0.3,
    "socio_emotional": 0.1,
}

#: Intercept of the logistic expression probability set by each speech model: the one with
#: which a member of average safety, propensity and fear of isolation, in a neutral
#: climate, speaks at about 38 % of their consultations (ADR-0017, ADR-0022). For
#: ``intentions`` it is computed on the stationary state of the intentions of such a member
#: (``tests/model/test_speech_baseline.py``).
SPEECH_INTERCEPTS: dict[str, float] = {
    "single_type": -0.5,
    "independent_types": -2.0,
    "two_stage": -0.5,
    "intentions": -1.27,
}

#: Rate of every type in the ``intentions`` speech model, per working hour, and lifetime
#: of its intentions, in working hours [modelling assumptions, ADR-0021]. With six types at
#: 0.5 per hour and consultations every 30 minutes, at most 1 - exp(-6 * 0.5 * 0.5), about
#: 78 %, of the members have something new to say at a consultation.
INTENTION_RATE_PER_HOUR = 0.5
INTENTION_LIFETIME_HOURS = 2.0

#: Intercept of the preset ``work``, chosen with the same benchmark as the speech models: a
#: member of average safety, propensity and fear, in a neutral climate, speaks at about 38 %
#: of their consultations. How often work gives something to say depends on the whole team,
#: so the share is measured on simulated runs (``tests/experiment/test_gasp_help.py``).
WORK_INTERCEPT = -0.6

#: Source and lifetime of the intentions that come from work in the preset ``work``.
WORK_EVENTS: dict[str, dict[str, Any]] = {
    "help_request": {"source": "blocked", "lifetime": "until_resolved"},
    "help_response": {"source": "request_read", "lifetime": "until_resolved"},
    "status_update": {
        "source": "task_finished",
        "lifetime": {"type": "hours", "hours": INTENTION_LIFETIME_HOURS},
    },
}

_CODE = re.compile(r"[a-z][a-z0-9_]*")


def _always_types(codes: dict[str, str], risks: dict[str, float]) -> dict[str, Any]:
    return {
        code: {
            "domain": domain,
            "social_risk": risks[code],
            "source": "always",
            "lifetime": "consultation",
        }
        for code, domain in codes.items()
    }


def _speech(name: str, types: dict[str, Any], policy: str) -> dict[str, Any]:
    """Return the values of a speech model: its types, its policy and its intercept."""
    return {
        "message_types": types,
        "expression_policy": policy,
        "expression": {"type": "logistic", "intercept": SPEECH_INTERCEPTS[name]},
    }


_GENERIC_TYPES = _always_types({GENERIC: "unspecified"}, {GENERIC: 0.0})
_BALES_ALWAYS = _always_types(BALES_TYPES, SOCIAL_RISKS)
_INTENTIONS_TYPES: dict[str, Any] = {
    code: {
        "domain": domain,
        "social_risk": SOCIAL_RISKS[code],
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
    initial_intentions: Literal["empty", "stationary"] = Field(
        default="empty",
        description=(
            "Intentions pending at the start: none ('empty'), or the stationary state of the "
            "intentions of each member, given its probabilities of expression at the start "
            "in a neutral climate ('stationary', ADR-0025)."
        ),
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
    tasks: Annotated[ComponentParameters, Slot(TASK_MODEL, default="none")] = Field(
        description=(
            "Simulated work of the members ('none': no tasks). Work gives members something "
            "to say only if the sources of the message types say so (preset 'work')."
        )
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
        "intercept": SPEECH_INTERCEPTS["single_type"],
        "safety_weight": 2.0,
        "climate_weight": 2.0,
        "propensity_weight": 1.0,
        "fear_risk_weight": 2.0,
    },
    "personality": {
        "type": "fixed",
        "proxy_sensitivity": 1.0,
        "reward_sensitivity": 1.0,
        "speak_propensity": 0.5,
        "fear_of_isolation": 0.5,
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
    # The speech model of the article (``single_type``); its intercept is set above.
    "message_types": _GENERIC_TYPES,
    "expression_policy": "independent",
}

#: Reconstruction of the setting of the article's simulation: 8 members, 100 consultation
#: cycles of 30 minutes (50 working hours), safety drawn uniformly in [0, 1], a neutral
#: initial climate perceived by everyone, members without personality profile (all alike, as
#: in the article), the single message type ``generic`` (social risk 0), and the dog GASP,
#: sad when the participation of the last cycle falls below a threshold.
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
    _speech("single_type", _GENERIC_TYPES, "independent"),
    summary=(
        "Speech model of the article: a single type 'generic' (social risk 0), always "
        "present for one consultation, policy 'independent', intercept -0.5. Combine it "
        "with a setting: preset: [<setting>, single_type]."
    ),
)

#: Option A of ADR-0004: one independent decision per type.
INDEPENDENT_TYPES = Preset(
    "independent_types",
    _speech("independent_types", _BALES_ALWAYS, "independent"),
    summary=(
        "Speech model A: the six types, always present for one consultation, each "
        "expressed or not independently, intercept -2.0 (with more chances to speak, each "
        "one is smaller)."
    ),
)

#: Option B of ADR-0004: decide to speak, then choose a type.
TWO_STAGE = Preset(
    "two_stage",
    _speech("two_stage", _BALES_ALWAYS, "gate_then_choose"),
    summary=(
        "Speech model B: the six types, always present for one consultation; decide "
        "whether to speak (without the risk), then express one of them, the less risky "
        "ones more often; intercept -0.5."
    ),
)

#: Option C of ADR-0004, the default: intentions at a rate, then expression.
INTENTIONS = Preset(
    "intentions",
    _speech("intentions", _INTENTIONS_TYPES, "independent"),
    summary=(
        "Speech model C (default): the six types at 0.5 intention per working hour each, "
        "pending for at most 2 hours, each expressed or not independently; intercept -1.27."
    ),
)

#: Work and speech together: tasks, and three of the six types given by their events.
WORK = Preset(
    "work",
    {
        "message_types": {
            code: {**values, **WORK_EVENTS.get(code, {})}
            for code, values in _INTENTIONS_TYPES.items()
        },
        "expression_policy": "independent",
        "expression": {"type": "logistic", "intercept": WORK_INTERCEPT},
        "tasks": "competence_gap",
        # The default, named here so that an experiment can vary its shares.
        "reactions": {"distraction": {"type": "share"}},
    },
    summary=(
        "Simulated work linked to speech: members work on tasks, a blocked member may ask for "
        "help, more competent colleagues may answer, and a finished task gives news; the other "
        "types as in 'intentions'; the proxy distracts members from their work; intercept "
        "-0.6. Combine it with a setting: preset: [<setting>, work]."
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
    register_help_models(registry)
    register_task_components(registry)
    registry.add_preset(ARTICLE)
    registry.add_preset(ARTICLE_THRESHOLD)
    for preset in SPEECH_MODELS:
        registry.add_preset(preset)
    registry.add_preset(WORK)
    return registry
