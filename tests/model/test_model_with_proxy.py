"""Tests of the GASP model with a proxy: order of a tick, courage, reinforcement (ADR-0019)."""

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pytest

from gasp_sim.api import TimeGrid
from gasp_sim.model.climate import EmaRule
from gasp_sim.model.distributions import UniformDistribution
from gasp_sim.model.expression import LogisticProbability, SpeakerView
from gasp_sim.model.model import GaspModel
from gasp_sim.model.observations import (
    AgentDescribed,
    ClimateUpdated,
    Consulted,
    MessagePosted,
    ProxyEvaluated,
)
from gasp_sim.model.perception import IndividualMemoryPerception, SharedPerception
from gasp_sim.model.personality import FixedPersonality, ListedPersonality, Traits
from gasp_sim.model.proxy import (
    CELEBRATING,
    NAPPING,
    NO_SIGNAL,
    WAITING,
    ChannelActivity,
    GaspProxy,
    NoProxy,
    ProxyState,
    Signal,
    SilenceTrigger,
)
from gasp_sim.model.reactions import ClimateCourage, ClimateReinforcement, LogOddsCourage
from gasp_sim.model.reading import RecentHabit
from gasp_sim.model.rhythms import SynchronousRhythm

OBSERVATIONS = (AgentDescribed, Consulted, MessagePosted, ClimateUpdated, ProxyEvaluated)
ALERT = Signal(alert=True, reward=False)
REWARD = Signal(alert=False, reward=True)


def make(**overrides: Any) -> GaspModel:
    settings: dict[str, Any] = {
        "team_size": 8,
        "seed": 42,
        "safety": UniformDistribution(0.0, 1.0),
        "rhythm": SynchronousRhythm(0.5),
        "reading": RecentHabit(0.5),
        "perception": SharedPerception(),
        "climate_rule": EmaRule(0.5),
        "expression": LogisticProbability(-0.5, 2.0, 2.0),
    }
    settings.update(overrides)
    return GaspModel(**settings)


def run(model: GaspModel, ticks: int) -> list[object]:
    seen: list[object] = []
    for kind in OBSERVATIONS:
        model.simulation.bus.subscribe(kind, seen.append)
    model.simulation.run(ticks)
    return seen


def of[T](kind: type[T], seen: Sequence[object]) -> list[T]:
    return [item for item in seen if isinstance(item, kind)]


@dataclass
class Scripted:
    """A proxy that takes the states it is given, at the ticks it is given."""

    states: dict[int, ProxyState]
    period: int = 1

    def initial_state(self) -> ProxyState | None:
        return ProxyState(NAPPING, NO_SIGNAL)

    def period_ticks(self, grid: TimeGrid) -> int:
        return self.period

    def window_ticks(self, grid: TimeGrid) -> int | None:
        return None

    def evaluate(
        self, state: ProxyState, activity: ChannelActivity, *, tick: int, grid: TimeGrid
    ) -> ProxyState:
        return self.states.get(tick, state)


@dataclass
class Listed:
    """Psychological safety given member by member."""

    values: list[float] = field(default_factory=lambda: [0.9, 0.9, 0.1, 0.1])

    def draw(self, rng: np.random.Generator) -> float:
        return self.values.pop(0)


class BySafety:
    """Members of safety above 0.5 always speak; the others never do."""

    def probability(self, speaker: SpeakerView) -> float:
        return 1.0 if speaker.psychological_safety > 0.5 else 0.0


@dataclass(frozen=True)
class Traited:
    value: float

    def traits(self, agent: int, rng: np.random.Generator) -> Traits:
        return Traits(self.value, 0.5)


# --------------------------------------------------------------------------- control


def test_without_proxy_nothing_is_said_about_a_proxy() -> None:
    seen = run(make(), 60)
    assert of(ProxyEvaluated, seen) == []
    for consulted in of(Consulted, seen):
        assert (consulted.alert_seen, consulted.reward_seen, consulted.reward_role) == (
            None,
            None,
            None,
        )
        assert consulted.decision_climate == consulted.perceived_climate


def test_members_are_described_with_their_sensitivities() -> None:
    seen = run(make(personality=FixedPersonality(0.3, 0.7)), 1)
    agents = of(AgentDescribed, seen)
    assert {(agent.proxy_sensitivity, agent.reward_sensitivity) for agent in agents} == {(0.3, 0.7)}


def test_a_proxy_without_reaction_changes_nothing() -> None:
    """Paired runs: same seed, same draws; the proxy acts only through the reactions."""
    proxy = GaspProxy(SilenceTrigger(0.5))
    quiet = make(proxy=proxy, courage=ClimateCourage(0.0))
    control = make(proxy=NoProxy())
    spoke = [item.spoke for item in of(Consulted, run(quiet, 600))]
    assert spoke == [item.spoke for item in of(Consulted, run(control, 600))]


# --------------------------------------------------------------------------- order


def test_the_proxy_is_evaluated_before_the_consultations_of_its_tick() -> None:
    """At tick t, members see a signal that reflects the messages written before t."""
    silent = LogisticProbability(-50.0, 0.0, 0.0)  # nobody speaks
    seen = run(make(proxy=GaspProxy(SilenceTrigger(0.5)), expression=silent), 13)
    evaluations = of(ProxyEvaluated, seen)
    assert [item.tick for item in evaluations] == list(range(13))
    assert [item.active for item in evaluations] == [False] * 6 + [True] * 7
    assert evaluations[6].state == WAITING
    consulted = of(Consulted, seen)
    assert {item.alert_seen for item in consulted if item.tick == 0} == {False}
    at_6 = [item for item in consulted if item.tick == 6]
    assert {item.alert_seen for item in at_6} == {True}
    assert all(
        item.decision_climate == pytest.approx(item.perceived_climate + 0.2) for item in at_6
    )


def test_the_proxy_is_evaluated_at_its_period_only() -> None:
    proxy = GaspProxy(SilenceTrigger(0.5), evaluation_period_hours=0.25)
    seen = run(make(proxy=proxy), 13)
    assert [item.tick for item in of(ProxyEvaluated, seen)] == [0, 3, 6, 9, 12]


def test_log_odds_courage_keeps_the_decision_climate() -> None:
    state = ProxyState(WAITING, ALERT, 0, 0, 0, active=True)
    model = make(proxy=Scripted({0: state}), courage=LogOddsCourage(0.4))
    for item in of(Consulted, run(model, 1)):
        assert item.alert_seen
        assert item.decision_climate == item.perceived_climate


# --------------------------------------------------------------------------- reinforcement


def rewarded(weight: float, bystander_share: float = 0.2) -> list[Consulted]:
    states = {
        6: ProxyState(WAITING, ALERT, 0, 6, 6, active=True),
        12: ProxyState(CELEBRATING, REWARD, 0, 6, 12, active=True),
        24: ProxyState(NAPPING, NO_SIGNAL, 0, 6, 24, active=True),
    }
    model = make(
        team_size=4,
        safety=Listed(),
        expression=BySafety(),
        perception=IndividualMemoryPerception(0.5, 0.0, None),
        proxy=Scripted(states),
        personality=FixedPersonality(1.0, 1.0),
        reinforcement=ClimateReinforcement(weight, bystander_share),
    )
    return of(Consulted, run(model, 25))


def test_the_reward_is_applied_once_per_episode_with_the_role_of_each_member() -> None:
    consulted = rewarded(0.5)
    roles = {(item.tick, item.agent): item.reward_role for item in consulted if item.reward_role}
    assert roles == {
        (12, 0): "author",
        (12, 1): "author",
        (12, 2): "bystander",
        (12, 3): "bystander",
    }
    at_18 = [item for item in consulted if item.tick == 18]
    assert all(item.reward_seen and item.reward_role is None for item in at_18)


def test_the_reward_reinforces_authors_and_some_of_the_bystanders() -> None:
    without = {(item.tick, item.agent): item for item in rewarded(0.0)}
    for item in rewarded(0.5):
        before = without[item.tick, item.agent].perceived_climate
        if item.tick == 12:
            share = 1.0 if item.agent < 2 else 0.2
            expected = before + 0.5 * share * (1 - before)
            assert item.perceived_climate == pytest.approx(expected)
            assert item.decision_climate == item.perceived_climate
        elif item.tick < 12:
            assert item.perceived_climate == before
        else:
            # The reinforcement lasts: it fades with the inertia of the impression.
            assert item.perceived_climate > before


def test_a_member_who_wrote_before_the_episode_is_a_bystander() -> None:
    states = {
        12: ProxyState(WAITING, ALERT, 0, 12, 12, active=True),
        13: ProxyState(CELEBRATING, REWARD, 0, 12, 13, active=True),
    }
    model = make(
        team_size=4,
        safety=Listed(),
        expression=BySafety(),
        proxy=Scripted(states),
        rhythm=SynchronousRhythm(0.5),
    )
    # Members consult at ticks 0, 6, 12, 18: those who speak wrote at 12, after the start.
    roles = {
        item.agent: item.reward_role for item in of(Consulted, run(model, 19)) if item.tick == 18
    }
    assert roles == {0: "author", 1: "author", 2: "bystander", 3: "bystander"}
    states = {
        13: ProxyState(WAITING, ALERT, 0, 13, 13, active=True),
        14: ProxyState(CELEBRATING, REWARD, 0, 13, 14, active=True),
    }
    model = make(team_size=4, safety=Listed(), expression=BySafety(), proxy=Scripted(states))
    roles = {
        item.agent: item.reward_role for item in of(Consulted, run(model, 19)) if item.tick == 18
    }
    assert set(roles.values()) == {"bystander"}


# --------------------------------------------------------------------------- errors


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        (
            {"reinforcement": ClimateReinforcement(0.1)},
            "reinforcement by the reward of the proxy changes the impression",
        ),
        ({"proxy": Scripted({}, period=0)}, "evaluation period of the proxy must be at least"),
        ({"personality": Traited(1.5)}, "proxy sensitivity must be a number in"),
    ],
)
def test_invalid_settings(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        make(**overrides)


def test_a_reinforcement_out_of_range_stops_the_run() -> None:
    states = {0: ProxyState(CELEBRATING, REWARD, 0, 0, 0, active=True)}
    model = make(
        perception=IndividualMemoryPerception(0.5, 0.0, None),
        proxy=Scripted(states),
        reinforcement=ClimateReinforcement(1.0, 1.0),
        personality=Traited(1.0),
    )
    model.reinforcement = Broken()
    with pytest.raises(ValueError, match="reinforced impression must be a number in"):
        model.simulation.run(1)


class Broken:
    def active(self) -> bool:
        return True

    def reinforce(self, impression: float, *, author: bool, sensitivity: float) -> float:
        return 2.0


# --------------------------------------------------------------------------- personality


def test_members_are_described_with_their_profile_and_propensity() -> None:
    profiles = (
        {"extraversion": 0.9, "agreeableness": 0.1, "neuroticism": 0.2},
        {"extraversion": 0.1, "agreeableness": 0.9, "neuroticism": 0.8},
    )
    model = make(team_size=2, personality=ListedPersonality(profiles))
    agents = of(AgentDescribed, run(model, 1))
    assert [(a.extraversion, a.agreeableness, a.speak_propensity) for a in agents] == [
        (0.9, 0.1, 0.9),
        (0.1, 0.9, 0.1),
    ]
    assert [a.proxy_sensitivity for a in agents] == [0.1, 0.9]
    assert [(a.neuroticism, a.fear_of_isolation) for a in agents] == [(0.2, 0.2), (0.8, 0.8)]


def test_members_without_profile_have_an_average_fear() -> None:
    agents = of(AgentDescribed, run(make(team_size=2), 1))
    assert [(a.neuroticism, a.fear_of_isolation) for a in agents] == [(None, 0.5), (None, 0.5)]


def test_the_propensity_changes_the_probability_by_its_weight() -> None:
    def probability(propensity: float) -> float:
        model = make(
            team_size=2,
            safety=Listed([0.5, 0.5]),
            personality=FixedPersonality(1.0, 1.0, propensity),
        )
        return of(Consulted, run(model, 1))[0].probability

    neutral, high = probability(0.5), probability(1.0)
    assert math.log(high / (1 - high)) - math.log(neutral / (1 - neutral)) == pytest.approx(0.5)


def test_a_profile_out_of_range_is_refused() -> None:
    class Wrong:
        def traits(self, agent: int, rng: np.random.Generator) -> Traits:
            return Traits(0.5, 0.5, 0.5, 0.5, {"extraversion": 1.5})

    with pytest.raises(ValueError, match="extraversion must be a number in"):
        make(personality=Wrong())


def test_a_fear_out_of_range_is_refused() -> None:
    class Wrong:
        def traits(self, agent: int, rng: np.random.Generator) -> Traits:
            return Traits(0.5, 0.5, 0.5, 1.5)

    with pytest.raises(ValueError, match="fear of isolation must be a number in"):
        make(personality=Wrong())
