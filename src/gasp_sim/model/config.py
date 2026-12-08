"""Configuration of the GASP model: schema, built-in components and presets.

Every modelling assumption is a replaceable component, chosen by name in a configuration
file with its own parameters (dev-conventions §9.1). A setting appears only once it has an
effect in the model: neuroticism and conscientiousness, types of messages and tasks come in
later steps.

The defaults are those of the model of this project; the ``article`` preset reconstructs
the setting of the simulation of the article, with the proxy (independent re-implementation
from its published description). Its control condition is the same preset with
``proxy: none`` (see ``examples/configs/article_control.yaml``).

The tables, summaries and construction of a run from a loaded file live in
:mod:`gasp_sim.experiment.gasp`, since the model does not depend on the recording layer.
"""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from gasp_sim.config.base import ComponentParameters, ConfigSection, Hours
from gasp_sim.config.schema import RunSettings, Slot
from gasp_sim.model.climate import CLIMATE_RULE, register_climate_rules
from gasp_sim.model.distributions import DISTRIBUTION, register_distributions
from gasp_sim.model.expression import EXPRESSION_PROBABILITY, register_expression_probabilities
from gasp_sim.model.perception import CLIMATE_PERCEPTION, register_perceptions
from gasp_sim.model.personality import PERSONALITY_MAPPER, register_personality_mappers
from gasp_sim.model.proxy import AFFECTIVE_PROXY, register_proxies
from gasp_sim.model.reactions import COURAGE, REINFORCEMENT, register_reactions
from gasp_sim.model.reading import READING_HABIT, register_reading_habits
from gasp_sim.model.rhythms import WORK_RHYTHM, register_rhythms
from gasp_sim.registry import Preset, Registry

__all__ = [
    "ARTICLE",
    "ARTICLE_THRESHOLD",
    "PLUGIN_GROUP",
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
        Field(description="Probability that a member speaks at a consultation.")
    )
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


def default_registry() -> Registry:
    """Return a registry with the built-in components and presets of the GASP model."""
    registry = Registry()
    register_distributions(registry)
    register_rhythms(registry)
    register_reading_habits(registry)
    register_perceptions(registry)
    register_climate_rules(registry)
    register_expression_probabilities(registry)
    register_personality_mappers(registry)
    register_proxies(registry)
    register_reactions(registry)
    registry.add_preset(ARTICLE)
    registry.add_preset(ARTICLE_THRESHOLD)
    return registry
