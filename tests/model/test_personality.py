"""Tests of the Big Five personality and of the parameters that come from it (ADR-0020)."""

from typing import Any

import numpy as np
import pytest

from gasp_sim.api import GASP, ConfigError, parse_config
from gasp_sim.model.config import GaspConfig, default_registry
from gasp_sim.model.distributions import BetaDistribution, ConstantDistribution
from gasp_sim.model.expression import LinearProbability, LogisticProbability, SpeakerView
from gasp_sim.model.personality import (
    BIG_FIVE,
    PERSONALITY_MAPPER,
    BigFivePersonality,
    FixedPersonality,
    LinearRange,
    ListedPersonality,
    PersonalityMapper,
    Traits,
)


def rng(seed: int = 7) -> np.random.Generator:
    return np.random.default_rng(seed)


LAWS = {
    "extraversion": BetaDistribution(0.5, 0.15),
    "agreeableness": BetaDistribution(0.5, 0.15),
    "neuroticism": BetaDistribution(0.5, 0.15),
    "conscientiousness": BetaDistribution(0.5, 0.15),
}
PROFILE = {"extraversion": 0.1, "agreeableness": 0.2, "neuroticism": 0.3}


def test_protocol_is_satisfied() -> None:
    assert isinstance(BigFivePersonality(LAWS), PersonalityMapper)
    assert isinstance(ListedPersonality((PROFILE,)), PersonalityMapper)


def test_the_order_of_the_big_five_is_fixed() -> None:
    assert BIG_FIVE == (
        "openness",
        "conscientiousness",
        "extraversion",
        "agreeableness",
        "neuroticism",
    )


def test_fixed_gives_a_neutral_propensity_an_average_fear_and_no_profile() -> None:
    assert FixedPersonality().traits(0, rng()) == Traits(1.0, 1.0, 0.5, 0.5, {})
    assert FixedPersonality(fear_of_isolation=0.2).traits(0, rng()).fear_of_isolation == 0.2


# --------------------------------------------------------------------------- big_five


def test_big_five_translates_each_trait_into_its_parameters() -> None:
    traits = BigFivePersonality(LAWS).traits(0, rng())
    extraversion = traits.profile["extraversion"]
    agreeableness = traits.profile["agreeableness"]
    neuroticism = traits.profile["neuroticism"]
    conscientiousness = traits.profile["conscientiousness"]
    assert set(traits.profile) == set(BIG_FIVE) - {"openness"}
    assert 0 < conscientiousness < 1
    assert 0 < extraversion < 1 and 0 < agreeableness < 1 and 0 < neuroticism < 1
    assert traits.proxy_sensitivity == agreeableness
    assert traits.reward_sensitivity == extraversion
    assert traits.speak_propensity == extraversion
    assert traits.fear_of_isolation == neuroticism
    assert traits.work_diligence == conscientiousness


def test_big_five_always_takes_five_seeds_from_the_stream() -> None:
    stream = rng()
    BigFivePersonality(LAWS).traits(0, stream)
    reference = rng()
    reference.integers(0, 2**63, size=5, dtype=np.int64)
    assert stream.bit_generator.state == reference.bit_generator.state


def test_changing_the_law_of_a_trait_keeps_the_draws_of_the_others() -> None:
    first = BigFivePersonality(LAWS).traits(0, rng())
    constant = {**LAWS, "agreeableness": ConstantDistribution(0.3)}
    second = BigFivePersonality(constant).traits(0, rng())
    assert second.profile["extraversion"] == first.profile["extraversion"]
    assert second.profile["agreeableness"] == 0.3


@pytest.mark.parametrize(
    ("trait", "position"),
    [("conscientiousness", 1), ("extraversion", 2), ("agreeableness", 3), ("neuroticism", 4)],
)
def test_each_trait_is_drawn_from_its_own_seed(trait: str, position: int) -> None:
    seeds = rng().integers(0, 2**63, size=5, dtype=np.int64)
    expected = BetaDistribution(0.5, 0.15).draw(
        np.random.Generator(np.random.PCG64DXSM(int(seeds[position])))
    )
    assert BigFivePersonality(LAWS).traits(0, rng()).profile[trait] == expected


def test_drawing_a_new_trait_kept_the_draws_of_the_others() -> None:
    # Before step 6.4, only E and A were drawn, then N until step 6.5, each from its own
    # seed of the five.
    stream = rng()
    seeds = stream.integers(0, 2**63, size=5, dtype=np.int64)
    before = {
        name: BetaDistribution(0.5, 0.15).draw(
            np.random.Generator(np.random.PCG64DXSM(int(seeds[position])))
        )
        for name, position in (("extraversion", 2), ("agreeableness", 3), ("neuroticism", 4))
    }
    profile = BigFivePersonality(LAWS).traits(0, rng()).profile
    assert {name: profile[name] for name in before} == before


def test_ranges_set_the_parameters_between_low_and_high() -> None:
    assert LinearRange()(0.3) == 0.3
    assert LinearRange(0.2, 0.6)(0.5) == pytest.approx(0.4)
    assert LinearRange(0.2, 0.6)(0.0) == 0.2


# --------------------------------------------------------------------------- listed


def test_listed_gives_each_member_their_profile() -> None:
    second_profile = {"extraversion": 0.8, "agreeableness": 0.2, "neuroticism": 0.7}
    mapper = ListedPersonality((PROFILE, second_profile))
    second = mapper.traits(1, rng())
    assert second.profile == second_profile
    assert (second.speak_propensity, second.proxy_sensitivity) == (0.8, 0.2)
    assert second.fear_of_isolation == 0.7
    # Conscientiousness may be left out: average diligence (ADR-0031).
    assert second.work_diligence == 0.5
    careful = ListedPersonality(({**PROFILE, "conscientiousness": 0.9},))
    assert careful.traits(0, rng()).work_diligence == 0.9
    with pytest.raises(ValueError, match="lists 2 profiles, but member 2 has none"):
        mapper.traits(2, rng())


# --------------------------------------------------------------------------- probability


def test_the_propensity_enters_the_logistic_probability_centred_on_half() -> None:
    logistic = LogisticProbability(-0.5, 2.0, 2.0, 1.0)
    neutral = logistic.probability(SpeakerView(0.5, 0.5, 0.5))
    assert neutral == LogisticProbability(-0.5, 2.0, 2.0).probability(SpeakerView(0.5, 0.5))
    high = logistic.probability(SpeakerView(0.5, 0.5, 1.0))
    assert np.log(high / (1 - high)) == pytest.approx(-0.5 + 0.5)


def test_the_propensity_enters_the_linear_probability_with_weight_0_by_default() -> None:
    assert LinearProbability(0.1, 0.2, 0.3).probability(
        SpeakerView(0.5, 0.5, 1.0)
    ) == pytest.approx(0.35)
    assert LinearProbability(0.1, 0.2, 0.3, 0.2).probability(
        SpeakerView(0.5, 0.5, 1.0)
    ) == pytest.approx(0.55)


# --------------------------------------------------------------------------- configuration


def personality_of(text: str) -> Any:
    registry = default_registry()
    config = parse_config("seed: 1\ndays: 1\n" + text, GaspConfig, registry).config
    return registry.create(PERSONALITY_MAPPER, config.personality)


def test_big_five_is_built_from_its_configuration() -> None:
    mapper = personality_of(
        "personality:\n  type: big_five\n"
        "  traits: {extraversion: uniform, agreeableness: {type: constant, value: 0.4},\n"
        "           neuroticism: {type: constant, value: 0.5}}\n"
        "  proxy_sensitivity: {low: 0.2, high: 0.8}\n"
        "  fear_of_isolation: {low: 0.4, high: 0.6}\n"
    )
    assert isinstance(mapper, BigFivePersonality)
    traits = mapper.traits(0, rng())
    assert traits.profile["agreeableness"] == 0.4
    assert traits.proxy_sensitivity == pytest.approx(0.2 + 0.6 * 0.4)
    assert traits.fear_of_isolation == pytest.approx(0.5)


def test_fixed_is_built_from_its_configuration() -> None:
    mapper = personality_of("personality: {type: fixed, fear_of_isolation: 0.8}\n")
    assert mapper.traits(0, rng()).fear_of_isolation == 0.8


def test_listed_is_built_from_its_configuration() -> None:
    mapper = personality_of(
        "team_size: 3\npersonality:\n  type: listed\n  profiles:\n"
        "    - {extraversion: 0.1, agreeableness: 0.2, neuroticism: 0.3}\n"
        "    - {extraversion: 0.3, agreeableness: 0.4, neuroticism: 0.5}\n"
        "    - {extraversion: 0.5, agreeableness: 0.6, neuroticism: 0.7}\n"
    )
    assert mapper.traits(2, rng()).profile == {
        "extraversion": 0.5,
        "agreeableness": 0.6,
        "neuroticism": 0.7,
        "conscientiousness": 0.5,
    }


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            "personality: {type: big_five, speak_propensity: {low: 0.8, high: 0.2}}\n",
            r"speak_propensity: low \(0.8\) must not exceed high \(0.2\)",
        ),
        (
            "personality: {type: big_five, traits: {openness: uniform}}\n",
            "personality → traits → openness: unknown setting",
        ),
        ("personality: {type: listed, profiles: []}\n", "personality → profiles"),
        (
            "personality: {type: listed, profiles: [{extraversion: 0.5}]}\n",
            "agreeableness: required setting is missing",
        ),
        (
            "personality: {type: listed, profiles: [{extraversion: 0.5, agreeableness: 0.5}]}\n",
            "neuroticism: required setting is missing",
        ),
        ("personality: {type: fixed, fear_of_isolation: -0.1}\n", "must be at least 0"),
        ("personality: {type: fixed, speak_propensity: 2}\n", "must be at most 1"),
    ],
)
def test_invalid_personalities(text: str, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        personality_of(text)


def test_a_list_of_profiles_must_match_the_team(tmp_path: Any) -> None:
    path = tmp_path / "run.yaml"
    path.write_text(
        "seed: 1\ndays: 1\nteam_size: 3\n"
        "personality: {type: listed, profiles: "
        "[{extraversion: 0.5, agreeableness: 0.5, neuroticism: 0.5}]}\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError) as caught:
        GASP.load(path)
    assert [str(issue) for issue in caught.value.errors] == [
        "personality → profiles: 1 profiles for a team of 3 members: give one profile per "
        "member, in the order of the members"
    ]


def test_the_unbound_parameters_hold_a_placeholder_for_the_traits() -> None:
    from gasp_sim.model.personality import BigFiveParameters

    factory = BigFiveParameters.model_fields["traits"].default_factory
    assert factory is not None
    assert factory() is None  # type: ignore[call-arg]
