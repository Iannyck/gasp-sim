"""Tests of the social risk of messages and of the fear of isolation (ADR-0022)."""

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import pytest

from gasp_sim.api import TimeGrid
from gasp_sim.model.climate import EmaRule
from gasp_sim.model.config import default_registry
from gasp_sim.model.distributions import UniformDistribution
from gasp_sim.model.expression import LinearProbability, LogisticProbability, SpeakerView
from gasp_sim.model.intentions import (
    AlwaysSource,
    ConsultationLifetime,
    MessageType,
    check_types,
)
from gasp_sim.model.model import GaspModel
from gasp_sim.model.observations import Consulted, IntentionEnded, MessageTypeDescribed
from gasp_sim.model.perception import SharedPerception
from gasp_sim.model.personality import FixedPersonality
from gasp_sim.model.policies import Candidate, Expression, GateThenChoose, Independent
from gasp_sim.model.proxy import NAPPING, NO_SIGNAL, WAITING, ChannelActivity, ProxyState, Signal
from gasp_sim.model.reactions import (
    COURAGE,
    ClimateCourage,
    Courage,
    FearCourage,
    FearCourageParameters,
    LogOddsCourage,
)
from gasp_sim.model.reading import RecentHabit
from gasp_sim.model.rhythms import SynchronousRhythm

OBSERVATIONS = (Consulted, IntentionEnded, MessageTypeDescribed)
ALERT = ProxyState(WAITING, Signal(alert=True, reward=False))


def logit(probability: float) -> float:
    return math.log(probability / (1 - probability))


# --------------------------------------------------------------------------- expression


def test_a_message_of_risk_0_has_the_probability_it_had_before_step_6_4() -> None:
    logistic = LogisticProbability(-0.5, 2.0, 2.0, 1.0)
    view = SpeakerView(0.3, 0.7, 0.4)
    before = 1 / (1 + math.exp(-(-0.5 + 2.0 * (0.3 - 0.5) + 2.0 * (0.7 - 0.5) + 1.0 * -0.1)))
    assert logistic.probability(view) == before
    assert logistic.probability(SpeakerView(0.3, 0.7, 0.4, 1.0, 0.0)) == before


def test_the_risk_lowers_the_log_odds_by_weight_times_fear_times_risk() -> None:
    logistic = LogisticProbability(-0.5, 2.0, 2.0, 1.0, 2.0)
    safe = logistic.probability(SpeakerView(0.5, 0.5, 0.5, 0.8, 0.0))
    risky = logistic.probability(SpeakerView(0.5, 0.5, 0.5, 0.8, 0.6))
    assert logit(safe) - logit(risky) == pytest.approx(2.0 * 0.8 * 0.6)
    # Without fear, the risk changes nothing.
    assert logistic.probability(SpeakerView(0.5, 0.5, 0.5, 0.0, 1.0)) == safe


def test_the_linear_probability_ignores_the_risk_unless_given_a_weight() -> None:
    view = SpeakerView(0.5, 0.5, 0.5, 1.0, 1.0)
    assert LinearProbability(0.1, 0.2, 0.3).probability(view) == pytest.approx(0.35)
    weighted = LinearProbability(0.1, 0.2, 0.3, 0.0, 0.1).probability(view)
    assert weighted == pytest.approx(0.25)


# --------------------------------------------------------------------------- types


def typed(code: str, risk: float) -> MessageType:
    return MessageType(
        code, "task", AlwaysSource(), ConsultationLifetime(), "always", "consultation", risk
    )


@pytest.mark.parametrize("risk", [-0.1, 1.5, math.nan])
def test_a_social_risk_out_of_range_is_refused(risk: float) -> None:
    with pytest.raises(ValueError, match="'a': the social risk must be a number in"):
        check_types([typed("a", risk)])


def test_the_generic_type_has_no_risk() -> None:
    assert MessageType.generic().social_risk == 0.0


# --------------------------------------------------------------------------- courage


def test_every_courage_has_a_fear_of_isolation() -> None:
    assert isinstance(FearCourage(0.8), Courage)
    for courage in (ClimateCourage(0.4), LogOddsCourage(0.8)):
        assert courage.fear_of_isolation(0.6, alert=True, sensitivity=1.0) == 0.6


def test_fear_courage_lowers_the_fear_when_the_alert_is_seen() -> None:
    courage = FearCourage(0.8)
    assert courage.fear_of_isolation(0.6, alert=False, sensitivity=1.0) == 0.6
    assert courage.fear_of_isolation(0.6, alert=True, sensitivity=0.5) == pytest.approx(0.36)
    assert courage.fear_of_isolation(0.6, alert=True, sensitivity=1.0) == pytest.approx(0.12)
    # Never below 0.
    assert FearCourage(1.5).fear_of_isolation(0.6, alert=True, sensitivity=1.0) == 0.0
    assert courage.decision_climate(0.3, alert=True, sensitivity=1.0) == 0.3
    assert courage.probability(0.4, alert=True, sensitivity=1.0) == 0.4


def test_fear_courage_is_built_from_its_configuration() -> None:
    registry = default_registry()
    factory = registry.component(COURAGE, "fear").factory
    assert factory(FearCourageParameters()) == FearCourage(0.8)
    assert factory(FearCourageParameters(weight=0.4)) == FearCourage(0.4)


# --------------------------------------------------------------------------- model


@dataclass
class Recording:
    """An expression policy that records what it is given, and expresses nothing."""

    inner: Any = field(default_factory=Independent)
    seen: list[tuple[list[Candidate], float]] = field(default_factory=list)

    def draws(self, types: int) -> int:
        return int(self.inner.draws(types))

    def decide(
        self,
        candidates: Sequence[Candidate],
        uniforms: tuple[float, ...],
        *,
        speak_probability: float,
    ) -> Expression:
        self.seen.append((list(candidates), speak_probability))
        result: Expression = self.inner.decide(
            candidates, uniforms, speak_probability=speak_probability
        )
        return result


@dataclass
class Always:
    """A proxy that gives its alert at every evaluation, or never."""

    alert: bool = True

    def initial_state(self) -> ProxyState | None:
        return ProxyState(NAPPING, NO_SIGNAL)

    def period_ticks(self, grid: TimeGrid) -> int:
        return 1

    def window_ticks(self, grid: TimeGrid) -> int | None:
        return None

    def evaluate(
        self, state: ProxyState, activity: ChannelActivity, *, tick: int, grid: TimeGrid
    ) -> ProxyState:
        return ALERT if self.alert else ProxyState(NAPPING, NO_SIGNAL)


def make(**overrides: Any) -> GaspModel:
    settings: dict[str, Any] = {
        "team_size": 3,
        "seed": 5,
        "safety": UniformDistribution(0.0, 1.0),
        "rhythm": SynchronousRhythm(0.5),
        "reading": RecentHabit(0.5),
        "perception": SharedPerception(),
        "climate_rule": EmaRule(0.5),
        "expression": LogisticProbability(-0.5, 2.0, 2.0, 1.0, 2.0),
        "message_types": [typed("calm", 0.0), typed("risky", 1.0)],
        "personality": FixedPersonality(fear_of_isolation=0.7),
    }
    settings.update(overrides)
    return GaspModel(**settings)


def run(model: GaspModel, ticks: int) -> list[object]:
    seen: list[object] = []
    for kind in OBSERVATIONS:
        model.simulation.bus.subscribe(kind, seen.append)
    model.simulation.run(ticks)
    model.simulation.finish()
    return seen


def of[T](kind: type[T], seen: Sequence[object]) -> list[T]:
    return [item for item in seen if isinstance(item, kind)]


def test_each_type_is_expressed_with_the_probability_of_its_risk() -> None:
    policy = Recording()
    seen = run(make(policy=policy), 12)
    consulted = of(Consulted, seen)
    assert len(policy.seen) == len(consulted) > 0
    for (calm, risky), speak in policy.seen:
        assert calm.probability == speak
        assert logit(calm.probability) - logit(risky.probability) == pytest.approx(2.0 * 0.7)
    # The recorded probability is the one of a message of risk 0.
    assert [item.probability for item in consulted] == [speak for _, speak in policy.seen]
    assert [item.social_risk for item in of(MessageTypeDescribed, seen)] == [0.0, 1.0]


def test_the_gate_uses_the_probability_without_risk() -> None:
    policy = Recording(GateThenChoose())
    run(make(policy=policy, message_types=[typed("risky", 1.0)]), 6)
    for [risky], speak in policy.seen:
        assert risky.probability < speak


def test_without_alert_members_decide_with_their_own_fear() -> None:
    consulted = of(Consulted, run(make(courage=FearCourage(0.8)), 12))
    assert {item.decision_fear for item in consulted} == {0.7}


def test_the_fear_courage_lowers_the_fear_with_the_alert_only_for_risky_messages() -> None:
    policy = Recording()
    model = make(courage=FearCourage(0.5), proxy=Always(), policy=policy)
    consulted = of(Consulted, run(model, 12))
    assert all(item.decision_fear == pytest.approx(0.7 * 0.5) for item in consulted)
    for (calm, risky), speak in policy.seen:
        assert calm.probability == speak
        assert logit(calm.probability) - logit(risky.probability) == pytest.approx(2.0 * 0.35)


def test_a_fear_out_of_range_after_courage_is_refused() -> None:
    @dataclass(frozen=True)
    class Wrong:
        def decision_climate(self, perceived: float, *, alert: bool, sensitivity: float) -> float:
            return perceived

        def probability(self, probability: float, *, alert: bool, sensitivity: float) -> float:
            return probability

        def fear_of_isolation(self, fear: float, *, alert: bool, sensitivity: float) -> float:
            return 1.5

    with pytest.raises(ValueError, match="decision fear of isolation must be a number in"):
        run(make(courage=Wrong()), 6)


def test_intentions_count_their_decisions_with_alert() -> None:
    ended = of(IntentionEnded, run(make(proxy=Always()), 24))
    assert ended
    for item in ended:
        # Always present for one consultation: one decision, at which the alert was seen
        # (the proxy is evaluated before the consultations of a tick).
        assert item.alert_decisions == 1
        expressed = item.status == "expressed"
        assert item.expressed_with_alert is (True if expressed else None)


def test_without_alert_intentions_have_no_decision_with_alert() -> None:
    ended = of(IntentionEnded, run(make(proxy=Always(alert=False)), 24))
    assert {item.alert_decisions for item in ended} == {0}
    assert {item.expressed_with_alert for item in ended} <= {False, None}


def test_without_proxy_the_alert_counts_are_empty() -> None:
    ended = of(IntentionEnded, run(make(), 24))
    assert {(item.alert_decisions, item.expressed_with_alert) for item in ended} == {(None, None)}


def test_the_draws_do_not_depend_on_the_risks() -> None:
    # Same seed, different risks: the same uniform draws, so a risk of 0 everywhere gives
    # the same messages as the article's probabilities.
    def messages(risk: float) -> list[tuple[int, str]]:
        seen = run(make(message_types=[typed("calm", 0.0), typed("risky", risk)]), 60)
        return [
            (item.tick, item.message_type)
            for item in of(IntentionEnded, seen)
            if item.status == "expressed"
        ]

    assert messages(0.0) != messages(1.0)
    no_fear = make(personality=FixedPersonality(fear_of_isolation=0.0))
    seen = run(no_fear, 60)
    expressed = [
        (item.tick, item.message_type)
        for item in of(IntentionEnded, seen)
        if item.status == "expressed"
    ]
    assert expressed == messages(0.0)
