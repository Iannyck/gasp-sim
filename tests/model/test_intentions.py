"""Tests of message types, intention sources and lifetimes (ADR-0021)."""

import math
from typing import Any

import pytest

from gasp_sim.core.clock import TimeGrid
from gasp_sim.model.config import default_registry
from gasp_sim.model.intentions import (
    INTENTION_LIFETIME,
    INTENTION_SOURCE,
    AlwaysParameters,
    AlwaysSource,
    ConsultationLifetime,
    ConsultationParameters,
    HoursLifetime,
    HoursParameters,
    MessageType,
    RateParameters,
    RateSource,
    check_types,
)

GRID = TimeGrid()


def rate_type(code: str, per_hour: float = 1.0, hours: float = 1.0) -> MessageType:
    return MessageType(code, "task", RateSource(per_hour), HoursLifetime(hours), "rate", "hours")


# --------------------------------------------------------------------------- sources


def test_always_source_gives_an_intention_without_drawing() -> None:
    source = AlwaysSource()
    assert source.draws() == 0
    assert source.always_present()
    assert source.appears((), elapsed_hours=0.0)


def test_rate_source_draws_once_and_follows_a_poisson_process() -> None:
    source = RateSource(0.5)
    assert source.draws() == 1
    assert not source.always_present()
    assert source.probability(0.5) == pytest.approx(1 - math.exp(-0.25))
    assert source.probability(0.0) == 0.0


def test_rate_source_compares_strictly() -> None:
    source = RateSource(2.0)
    p = source.probability(0.5)
    assert source.appears((math.nextafter(p, 0),), elapsed_hours=0.5)
    assert not source.appears((p,), elapsed_hours=0.5)
    # A probability of 0 never gives an intention, even with a draw of exactly 0.
    assert not source.appears((0.0,), elapsed_hours=0.0)
    assert not RateSource(0.0).appears((0.0,), elapsed_hours=8.0)


# --------------------------------------------------------------------------- lifetimes


def test_consultation_lifetime_ends_after_the_first_decision() -> None:
    lifetime = ConsultationLifetime()
    assert lifetime.lasts_one_consultation()
    assert lifetime.alive(age_ticks=0, decisions=0, grid=GRID)
    assert not lifetime.alive(age_ticks=0, decisions=1, grid=GRID)


def test_hours_lifetime_ends_when_the_age_reaches_it() -> None:
    lifetime = HoursLifetime(0.5)
    assert not lifetime.lasts_one_consultation()
    assert lifetime.alive(age_ticks=5, decisions=3, grid=GRID)
    assert not lifetime.alive(age_ticks=6, decisions=0, grid=GRID)


# --------------------------------------------------------------------------- types


def test_types_are_sorted_by_code_and_checked() -> None:
    ordered = check_types([rate_type("question"), rate_type("disagreement")])
    assert [item.code for item in ordered] == ["disagreement", "question"]
    with pytest.raises(ValueError, match="At least one message type"):
        check_types([])
    with pytest.raises(ValueError, match="must be unique"):
        check_types([rate_type("question"), rate_type("question")])
    always_hours = MessageType("a", "task", AlwaysSource(), HoursLifetime(1), "always", "hours")
    with pytest.raises(ValueError, match="needs the lifetime 'consultation'"):
        check_types([always_hours])


def test_generic_type_is_the_article_speech_model() -> None:
    generic = MessageType.generic()
    assert (generic.code, generic.domain, generic.source_name, generic.lifetime_name) == (
        "generic",
        "unspecified",
        "always",
        "consultation",
    )
    assert generic.source.always_present() and generic.lifetime.lasts_one_consultation()


def test_components_are_built_from_their_parameters() -> None:
    registry = default_registry()

    def build(point: Any, name: str, parameters: Any) -> object:
        return registry.component(point, name).factory(parameters)

    assert build(INTENTION_SOURCE, "always", AlwaysParameters()) == AlwaysSource()
    assert build(INTENTION_SOURCE, "rate", RateParameters(per_hour=0.5)) == RateSource(0.5)
    assert build(INTENTION_LIFETIME, "consultation", ConsultationParameters()) == (
        ConsultationLifetime()
    )
    assert build(INTENTION_LIFETIME, "hours", HoursParameters(hours=2.0)) == HoursLifetime(2.0)
