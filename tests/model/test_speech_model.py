"""Tests of intentions and expression inside the GASP model (ADR-0004, ADR-0021)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from gasp_sim.api import RandomStreams, TimeGrid
from gasp_sim.model.climate import EmaRule
from gasp_sim.model.distributions import UniformDistribution
from gasp_sim.model.expression import LogisticProbability, SpeakerView
from gasp_sim.model.intentions import (
    AlwaysSource,
    ConsultationLifetime,
    HoursLifetime,
    MessageType,
    RateSource,
)
from gasp_sim.model.model import STREAMS, GaspModel
from gasp_sim.model.observations import (
    Consulted,
    IntentionEnded,
    MessagePosted,
    MessageTypeDescribed,
)
from gasp_sim.model.perception import SharedPerception
from gasp_sim.model.policies import (
    Candidate,
    Expression,
    ExpressionPolicy,
    GateThenChoose,
    Independent,
)
from gasp_sim.model.reactions import SmallTalk
from gasp_sim.model.reading import RecentHabit
from gasp_sim.model.rhythms import SynchronousRhythm

OBSERVATIONS = (Consulted, MessagePosted, IntentionEnded, MessageTypeDescribed)
GRID = TimeGrid()


@dataclass(frozen=True)
class Fixed:
    """Expression probability that ignores the speaker."""

    value: float

    def probability(self, speaker: SpeakerView) -> float:
        return self.value


def rate(code: str, per_hour: float, hours: float | None = None) -> MessageType:
    lifetime = HoursLifetime(hours) if hours is not None else ConsultationLifetime()
    name = "hours" if hours is not None else "consultation"
    return MessageType(code, "task", RateSource(per_hour), lifetime, "rate", name)


def always(code: str) -> MessageType:
    return MessageType(
        code, "task", AlwaysSource(), ConsultationLifetime(), "always", "consultation"
    )


def make(**overrides: Any) -> GaspModel:
    settings_: dict[str, Any] = {
        "team_size": 4,
        "seed": 7,
        "safety": UniformDistribution(0.0, 1.0),
        "rhythm": SynchronousRhythm(0.5),
        "reading": RecentHabit(0.5),
        "perception": SharedPerception(),
        "climate_rule": EmaRule(0.5),
        "expression": LogisticProbability(-0.5, 2.0, 2.0),
    }
    settings_.update(overrides)
    return GaspModel(**settings_)


def run(model: GaspModel, ticks: int, *, finish: bool = True) -> list[object]:
    seen: list[object] = []
    for kind in OBSERVATIONS:
        model.simulation.bus.subscribe(kind, seen.append)
    model.simulation.run(ticks)
    if finish:
        model.simulation.finish()
    return seen


def of[T](kind: type[T], seen: Sequence[object]) -> list[T]:
    return [item for item in seen if isinstance(item, kind)]


# --------------------------------------------------------------------------- article model


def test_the_default_is_the_article_speech_model() -> None:
    seen = run(make(), 60)
    consultations = of(Consulted, seen)
    messages = of(MessagePosted, seen)
    [described] = of(MessageTypeDescribed, seen)
    assert described == MessageTypeDescribed(
        0, "generic", "unspecified", "always", "consultation", 0.0
    )
    assert len(messages) == sum(item.spoke for item in consultations)
    assert all(item.pending_intentions == 1 and item.gate_passed is None for item in consultations)
    assert all(
        item.message_type == "generic" and item.intention_age_hours == 0 for item in messages
    )
    ended = of(IntentionEnded, seen)
    # One intention per consultation, ended at that consultation; nothing left at the end.
    assert len(ended) == len(consultations)
    assert {item.status for item in ended} == {"expressed", "expired"}
    assert all(item.tick == item.created_tick and item.age_hours == 0 for item in ended)
    assert all(item.missed_occasions == (item.status == "expired") for item in ended)


def test_messages_and_intentions_refer_to_each_other() -> None:
    seen = run(make(message_types=[rate("question", 2.0, 2.0)]), 96)
    ended = of(IntentionEnded, seen)
    expressed = {item.intention: item for item in ended if item.message is not None}
    for message in of(MessagePosted, seen):
        intention = expressed[message.intention]
        assert intention.message == message.message
        assert intention.status == "expressed"
        assert intention.age_hours == message.intention_age_hours


# --------------------------------------------------------------------------- lifecycle


def test_an_hours_lifetime_expires_at_the_first_consultation_where_it_is_reached() -> None:
    # Nobody ever speaks: every intention waits until its lifetime is over.
    model = make(expression=Fixed(0.0), message_types=[rate("question", 100.0, 1.0)])
    seen = run(model, 30)
    ended = [item for item in of(IntentionEnded, seen) if item.agent == 0]
    # Appears at the second consultation (tick 6: nothing elapsed at tick 0), expires two
    # consultations later (tick 18), unless a newer one replaced it at tick 12.
    first = ended[0]
    assert first.created_tick == 6
    assert first.status in ("expired", "replaced")


def test_a_new_intention_replaces_a_pending_one_of_the_same_type() -> None:
    model = make(expression=Fixed(0.0), message_types=[rate("question", 1000.0, 8.0)])
    seen = run(model, 25)
    ended = [item for item in of(IntentionEnded, seen) if item.agent == 1]
    statuses = [item.status for item in ended]
    # A need appears at every consultation after the first: each replaces the previous one.
    assert statuses == ["replaced", "replaced", "replaced", "pending"]
    assert [item.created_tick for item in ended] == [6, 12, 18, 24]
    assert [item.tick for item in ended] == [12, 18, 24, 25]
    assert [item.missed_occasions for item in ended] == [1, 1, 1, 1]
    assert ended[-1].age_hours == pytest.approx(GRID.ticks_to_hours(1))


def test_a_rate_of_zero_gives_no_intention() -> None:
    seen = run(make(message_types=[rate("question", 0.0, 1.0)]), 40)
    assert not of(IntentionEnded, seen)
    assert all(item.pending_intentions == 0 and not item.spoke for item in of(Consulted, seen))


def test_intentions_are_conserved_and_reported_at_the_end() -> None:
    types = [rate("question", 1.0, 2.0), rate("status_update", 0.5, 1.0), always("generic")]
    model = make(message_types=types)
    seen = run(model, 200)
    ended = of(IntentionEnded, seen)
    numbers = sorted(item.intention for item in ended)
    assert numbers == list(range(len(numbers)))
    pending = [item for item in ended if item.status == "pending"]
    assert all(item.tick == 200 for item in pending)
    assert len({(item.agent, item.message_type) for item in pending}) == len(pending)


def test_several_messages_at_one_consultation() -> None:
    model = make(expression=Fixed(1.0), message_types=[always("a"), always("b"), always("c")])
    seen = run(model, 1)
    consultations = of(Consulted, seen)
    assert all(item.messages_sent == 3 and item.spoke for item in consultations)
    messages = of(MessagePosted, seen)
    assert [item.message_type for item in messages[:3]] == ["a", "b", "c"]
    assert [item.message for item in messages] == list(range(12))


def test_gate_then_choose_reports_the_gate_and_sends_at_most_one_message() -> None:
    model = make(message_types=[always("a"), always("b")], policy=GateThenChoose())
    seen = run(model, 60)
    consultations = of(Consulted, seen)
    assert all(item.gate_passed is not None for item in consultations)
    assert all(item.messages_sent == int(bool(item.gate_passed)) for item in consultations)


# --------------------------------------------------------------------------- draws


def advanced(stream: str, agent: int, draws: int) -> float:
    generator = RandomStreams(seed=7, specs=STREAMS).agent(stream, agent)
    generator.random(draws)
    return float(generator.random())


@pytest.mark.parametrize(
    ("policy", "per_consultation"), [(Independent(), 3), (GateThenChoose(), 2)]
)
def test_the_number_of_draws_per_consultation_is_fixed(
    policy: ExpressionPolicy, per_consultation: int
) -> None:
    types = [rate("a", 1.0, 1.0), always("b"), rate("c", 0.0, 1.0)]
    model = make(message_types=types, policy=policy)
    seen = run(model, 50, finish=False)
    consultations = len([item for item in of(Consulted, seen) if item.agent == 2])
    streams = model.streams
    # Two sources at a rate draw once each; the policy draws for its decision.
    assert float(streams.agent("intentions", 2).random()) == advanced(
        "intentions", 2, 2 * consultations
    )
    assert float(streams.agent("speech", 2).random()) == advanced(
        "speech", 2, per_consultation * consultations
    )


@settings(max_examples=25, deadline=None)
@given(
    rates=st.lists(st.sampled_from([0.0, 0.5, 2.0]), min_size=1, max_size=4),
    hours=st.sampled_from([None, 0.5, 2.0]),
    gate=st.booleans(),
    probability=st.sampled_from([0.0, 0.3, 1.0]),
)
def test_intentions_and_draws_whatever_the_settings(
    rates: list[float], hours: float | None, gate: bool, probability: float
) -> None:
    types = [rate(f"t{index}", value, hours) for index, value in enumerate(rates)]
    policy: ExpressionPolicy = GateThenChoose() if gate else Independent()
    model = make(message_types=types, policy=policy, expression=Fixed(probability))
    seen = run(model, 40)
    consultations = of(Consulted, seen)
    ended = of(IntentionEnded, seen)
    # Conservation: every intention ends exactly once, the last ones as pending.
    numbers = [item.intention for item in ended]
    assert sorted(numbers) == list(range(len(numbers)))
    assert sum(item.status == "expressed" for item in ended) == len(of(MessagePosted, seen))
    assert all(item.pending_intentions <= len(types) for item in consultations)
    per_consultation = 2 if gate else len(types)
    count = len([item for item in consultations if item.agent == 0])
    assert float(model.streams.agent("speech", 0).random()) == advanced(
        "speech", 0, per_consultation * count
    )


# --------------------------------------------------------------------------- errors


@dataclass(frozen=True)
class Broken:
    """A policy that breaks the rules."""

    draws_value: Any = 1
    express: tuple[int, ...] = ()

    def draws(self, types: int) -> int:
        return self.draws_value  # type: ignore[no-any-return]

    def decide(
        self,
        candidates: Sequence[Candidate],
        uniforms: tuple[float, ...],
        *,
        speak_probability: float,
    ) -> Expression:
        return Expression(self.express)


@pytest.mark.parametrize("value", [-1, True, 1.5])
def test_a_policy_must_declare_a_whole_number_of_draws(value: object) -> None:
    with pytest.raises(ValueError, match="policy must declare a whole number of draws"):
        make(policy=Broken(draws_value=value))


def test_a_policy_cannot_express_a_type_without_pending_intention() -> None:
    model = make(message_types=[rate("a", 0.0, 1.0)], policy=Broken(express=(0,)))
    with pytest.raises(ValueError, match="without pending intention"):
        model.simulation.run(1)


def test_the_code_of_the_pretexts_cannot_be_declared_when_they_are_on() -> None:
    (declared,) = make(message_types=[always("pretext")]).message_types
    assert declared.code == "pretext"
    with pytest.raises(ValueError, match="belongs to the reaction of that name"):
        make(message_types=[always("pretext")], pretext=SmallTalk())


def test_invalid_message_types_are_refused() -> None:
    with pytest.raises(ValueError, match="unique"):
        make(message_types=[always("a"), always("a")])
