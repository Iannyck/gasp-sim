"""Tests of the reactions to the proxy and of the personality mapper (ADR-0019)."""

import math

import numpy as np
import pytest

from gasp_sim.api import ConfigError, parse_config
from gasp_sim.model.config import GaspConfig, default_registry
from gasp_sim.model.personality import (
    PERSONALITY_MAPPER,
    FixedPersonality,
    PersonalityMapper,
    Traits,
)
from gasp_sim.model.reactions import (
    COURAGE,
    DISTRACTION,
    PRETEXT_REACTION,
    REINFORCEMENT,
    ClimateCourage,
    ClimateReinforcement,
    Courage,
    Distraction,
    LogOddsCourage,
    NoPretext,
    Pretext,
    Reinforcement,
    ShareDistraction,
    SmallTalk,
)


def test_protocols_are_satisfied() -> None:
    assert isinstance(ClimateCourage(0.2), Courage)
    assert isinstance(LogOddsCourage(0.4), Courage)
    assert isinstance(ClimateReinforcement(), Reinforcement)
    assert isinstance(FixedPersonality(), PersonalityMapper)


# --------------------------------------------------------------------------- courage


def test_climate_courage_raises_the_decision_climate_when_the_alert_is_seen() -> None:
    courage = ClimateCourage(0.2)
    assert courage.decision_climate(0.3, alert=False, sensitivity=1.0) == 0.3
    assert courage.decision_climate(0.3, alert=True, sensitivity=1.0) == pytest.approx(0.5)
    assert courage.decision_climate(0.3, alert=True, sensitivity=0.5) == pytest.approx(0.4)
    assert courage.decision_climate(0.9, alert=True, sensitivity=1.0) == 1.0
    assert courage.probability(0.4, alert=True, sensitivity=1.0) == 0.4


def test_log_odds_courage_raises_the_log_odds_of_speaking() -> None:
    courage = LogOddsCourage(0.4)
    assert courage.decision_climate(0.3, alert=True, sensitivity=1.0) == 0.3
    assert courage.probability(0.4, alert=False, sensitivity=1.0) == 0.4
    raised = courage.probability(0.4, alert=True, sensitivity=0.5)
    assert math.log(raised / (1 - raised)) == pytest.approx(math.log(0.4 / 0.6) + 0.2)
    assert courage.probability(0.0, alert=True, sensitivity=1.0) == 0.0
    assert courage.probability(1.0, alert=True, sensitivity=1.0) == 1.0


def test_both_forms_of_courage_agree_for_the_logistic_default_below_the_bound() -> None:
    """With climate_weight 2, a climate raised by w gives log-odds raised by 2 w."""
    log_odds = -0.5 + 2.0 * (0.6 - 0.5) + 2.0 * (0.3 - 0.5)
    probability = 1 / (1 + math.exp(-log_odds))
    by_climate = 1 / (1 + math.exp(-(log_odds + 2.0 * 0.2)))
    assert LogOddsCourage(0.4).probability(
        probability, alert=True, sensitivity=1.0
    ) == pytest.approx(by_climate)


# --------------------------------------------------------------------------- reinforcement


def test_reinforcement_closes_a_share_of_the_gap_to_1() -> None:
    reinforcement = ClimateReinforcement(weight=0.5, bystander_share=0.2)
    assert reinforcement.active()
    assert reinforcement.reinforce(0.4, author=True, sensitivity=1.0) == pytest.approx(0.7)
    assert reinforcement.reinforce(0.4, author=True, sensitivity=0.5) == pytest.approx(0.55)
    assert reinforcement.reinforce(0.4, author=False, sensitivity=1.0) == pytest.approx(0.46)
    assert reinforcement.reinforce(1.0, author=True, sensitivity=1.0) == 1.0


def test_reinforcement_without_weight_changes_nothing() -> None:
    reinforcement = ClimateReinforcement()
    assert not reinforcement.active()
    assert reinforcement.reinforce(0.4, author=True, sensitivity=1.0) == 0.4


# --------------------------------------------------------------------------- personality


def test_fixed_personality_gives_everyone_the_same_traits_without_drawing() -> None:
    rng = np.random.default_rng(1)
    state = rng.bit_generator.state
    assert FixedPersonality(0.3, 0.7).traits(2, rng) == Traits(0.3, 0.7)
    assert rng.bit_generator.state == state


# --------------------------------------------------------------------------- configuration


def test_reactions_and_personality_are_built_from_the_configuration() -> None:
    registry = default_registry()
    text = (
        "seed: 1\ndays: 1\npersonality: {type: fixed, proxy_sensitivity: 0.5}\n"
        "reactions:\n  courage: {type: log_odds, weight: 1}\n"
        "  reinforcement: {type: climate, weight: 0.3, bystander_share: 0.5}\n"
        "  distraction: {type: share, alert_share: 0.1, reward_share: 0}\n"
    )
    config = parse_config(text, GaspConfig, registry).config
    assert registry.create(PERSONALITY_MAPPER, config.personality) == FixedPersonality(0.5, 1.0)
    assert registry.create(COURAGE, config.reactions.courage) == LogOddsCourage(1.0)
    assert registry.create(REINFORCEMENT, config.reactions.reinforcement) == ClimateReinforcement(
        0.3, 0.5
    )
    distraction = registry.create(DISTRACTION, config.reactions.distraction)
    assert distraction == ShareDistraction(0.1, 0.0)
    assert isinstance(distraction, Distraction)


@pytest.mark.parametrize(
    ("alert", "reward", "expected"),
    [(False, False, 0.0), (True, False, 0.1), (False, True, 0.05), (True, True, 0.1)],
)
def test_distraction_follows_the_signal_and_the_sensitivity_to_it(
    alert: bool, reward: bool, expected: float
) -> None:
    lost = ShareDistraction(alert_share=0.2, reward_share=0.2).lost_share(
        alert=alert, reward=reward, proxy_sensitivity=0.5, reward_sensitivity=0.25
    )
    assert lost == pytest.approx(expected)


def test_a_short_form_selects_the_courage() -> None:
    text = "seed: 1\ndays: 1\nreactions: {courage: log_odds}\n"
    resolved = parse_config(text, GaspConfig, default_registry()).resolved()
    assert resolved["reactions"]["courage"] == {"type": "log_odds", "weight": 0.8}


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("personality: {type: fixed, proxy_sensitivity: 1.5}\n", "must be at most 1"),
        ("reactions: {courage: {type: climate, weight: -0.1}}\n", "must be at least 0"),
        ("reactions: {reinforcement: {type: climate, weight: 1.2}}\n", "must be at most 1"),
        (
            "reactions: {reinforcement: {type: climate, bystander_share: 2}}\n",
            "must be at most 1",
        ),
        ("reactions: {distraction: {type: share, alert_share: 1.1}}\n", "must be at most 1"),
        ("reactions: {distraction: {type: share, reward_share: -0.1}}\n", "must be at least 0"),
        ("reactions: {fear: {}}\n", "fear"),
    ],
)
def test_invalid_reactions(text: str, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        parse_config("seed: 1\ndays: 1\n" + text, GaspConfig, default_registry())


def test_small_talk_follows_the_sensitivity_to_the_alert() -> None:
    pretext = SmallTalk(0.8)
    assert pretext.active() and isinstance(pretext, Pretext)
    assert pretext.appears(0.39, sensitivity=0.5)
    assert not pretext.appears(0.4, sensitivity=0.5)
    assert not SmallTalk(0.0).appears(0.0, sensitivity=1.0)


def test_there_is_no_pretext_by_default() -> None:
    config = parse_config("seed: 1\ndays: 1\n", GaspConfig, default_registry()).config
    pretext = default_registry().create(PRETEXT_REACTION, config.reactions.pretext)
    assert pretext == NoPretext()
    assert not pretext.active()
    assert not pretext.appears(0.0, sensitivity=1.0)
