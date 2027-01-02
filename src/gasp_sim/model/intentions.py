"""What a member has to say: message types, intention sources and lifetimes (ODD 2.5, 7.3).

The speech model separates what a member **has to say** (intentions) from what they **dare
to say** (expression, :mod:`gasp_sim.model.policies`) (ADR-0004, ADR-0021).

Message types
-------------
Every message has a type, which stands for its content. Types are configuration data, not
code: a type is a code (``help_request``), a domain, a social risk and the source and
lifetime of its intentions. The six default types are a simplified adaptation inspired by
Bales' Interaction Process Analysis (1950) [modelling assumption]: ``help_request``,
``disagreement``, ``question``, ``help_response``, ``status_update`` and
``socio_emotional``. The type ``generic`` is the single type of the article's speech
model. The domain only groups types in analyses; it has no effect on the simulation.

The **social risk** of a type, from 0 to 1, is how much expressing it exposes the member
to being judged (ADR-0022). It lowers the probability of expressing a message of the type,
in proportion to the member's fear of isolation (:mod:`gasp_sim.model.expression`). It is
a fixed property of the type [modelling assumption]: asking for help and disagreeing are
the most exposed (1.0), then a question (0.6), an answer to a request and a status update
(0.3), and socio-emotional messages (0.1); ``generic`` has 0, so the article's model is
unchanged. The order rests on the literature on psychological safety and voice; the
values are assumptions to be explored.

Intentions
----------
A member has **at most one pending intention per type**. At each consultation, in this
order (ADR-0021):

1. pending intentions whose lifetime has run out **expire**;
2. each type, in alphabetical order of codes, may give a new intention (its *source*);
   a new intention **replaces** a pending one of the same type, which ends as
   ``replaced``: with a source at a rate, every arrival is something different to say;
3. the member perceives the climate, reacts to the proxy and decides which intentions to
   express (:mod:`gasp_sim.model.policies`);
4. intentions not expressed have passed an occasion; those whose lifetime is over expire.

Sources (extension point ``intention_source``):

- ``always``: an intention is present at every consultation (the article's model); no draw;
- ``rate``: needs appear as a Poisson process of ``per_hour`` intentions per working hour.
  At a consultation, at least one appeared since the previous one (or since the start of
  the run) with probability ``1 - exp(-per_hour * elapsed_hours)``; one uniform draw ``u``
  per type and consultation, the intention appears if ``u < p``. It is dated at the
  consultation where the member notices it. A rate of 0 switches a type off without
  shifting the draws of the other types;
- ``blocked``, ``request_read`` and ``task_finished`` (they need tasks, ADR-0032): an event
  of the work gives the intention, at the first consultation that follows it: the member is
  blocked, has read a request for help they can answer, or has finished a task. No draw.
  The same blockage or request never gives a second intention to the same member.

Lifetimes (extension point ``intention_lifetime``):

- ``consultation``: the intention ends with the consultation at which it appears;
- ``hours``: it expires at the first consultation where its age reaches ``hours``;
- ``until_resolved``: it never expires. Only for the sources ``blocked`` and
  ``request_read``.

Whatever its lifetime, an intention that comes from ``blocked`` or ``request_read`` ends as
``resolved`` once there is no point in it any more: the member is no longer blocked, or the
request has been answered (:mod:`gasp_sim.model.requests`). This comes before step 1 above.

One more type, ``pretext``, is added to the declared ones when the reaction ``pretext`` to
the alert of the proxy is on (:mod:`gasp_sim.model.reactions`, ADR-0035): small talk about the
dog, without social risk. Its intentions come from the reaction, not from a source, and end
as ``resolved`` when the member sees that the dog is no longer sad.

Sources and lifetimes never draw random numbers themselves: a source declares how many
uniform draws it needs per consultation, and the model draws them from the stream
``intentions`` and passes them (ADR-0021). The number of draws is therefore fixed by
construction.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Literal, Protocol, runtime_checkable

from pydantic import Field

from gasp_sim.config.base import ComponentParameters, ConfigSection, ExactHours, Slot
from gasp_sim.core.clock import TimeGrid
from gasp_sim.model._time import ticks_of
from gasp_sim.registry import Component, ExtensionPoint, Registry

__all__ = [
    "BLOCKED",
    "DOMAINS",
    "EXPIRED",
    "EXPRESSED",
    "GENERIC",
    "INTENTION_LIFETIME",
    "INTENTION_SOURCE",
    "PENDING",
    "PRETEXT",
    "REPLACED",
    "REQUEST_READ",
    "RESOLVED",
    "TASK_FINISHED",
    "AlwaysParameters",
    "AlwaysSource",
    "BlockedParameters",
    "ConsultationLifetime",
    "ConsultationParameters",
    "Domain",
    "EventSource",
    "HoursLifetime",
    "HoursParameters",
    "IntentionLifetime",
    "IntentionSource",
    "MessageType",
    "MessageTypeParameters",
    "PretextSource",
    "RateParameters",
    "RateSource",
    "RequestReadParameters",
    "TaskFinishedParameters",
    "UntilResolvedLifetime",
    "UntilResolvedParameters",
    "WorkEventSource",
    "check_types",
    "event_of",
    "problems_with_events",
    "register_intention_components",
]

#: Code of the single message type of the article's speech model.
GENERIC = "generic"

#: Code of the type of the messages that the sad dog gives a pretext for (ADR-0035).
PRETEXT = "pretext"

#: Domains of message types (closed list, ADR-0021); they only group types in analyses.
DOMAINS = ("task", "socio_emotional", "unspecified")

#: Domain of a message type.
Domain = Literal["task", "socio_emotional", "unspecified"]

#: How an intention ends (codes of the ``status`` column of the ``intentions`` table).
EXPRESSED = "expressed"
EXPIRED = "expired"
REPLACED = "replaced"
PENDING = "pending"
#: There was no point in it any more: no longer blocked, request already answered, dog no
#: longer sad.
RESOLVED = "resolved"

#: Events of the work that give an intention (names of the sources, ADR-0032).
BLOCKED = "blocked"
REQUEST_READ = "request_read"
TASK_FINISHED = "task_finished"

#: Events whose intentions end once the matter is settled.
_SETTLED_EVENTS = (BLOCKED, REQUEST_READ)


@runtime_checkable
class IntentionSource(Protocol):
    """Where the intentions of a message type come from (``intention_source``)."""

    def draws(self) -> int:
        """Return the number of uniform draws the source needs at every consultation."""

    def always_present(self) -> bool:
        """Whether an intention is present at every consultation (without drawing)."""

    def appears(self, uniforms: tuple[float, ...], *, elapsed_hours: float) -> bool:
        """Whether a new intention appears at this consultation.

        Parameters
        ----------
        uniforms : tuple of float
            As many uniform draws in [0, 1) as :meth:`draws` declares.
        elapsed_hours : float
            Working hours since the member's previous consultation (since the start of
            the run at the first one).
        """


@runtime_checkable
class EventSource(IntentionSource, Protocol):
    """A source whose intentions come from an event of the work, and not from time."""

    def event(self) -> str:
        """Return the event: ``blocked``, ``request_read`` or ``task_finished``."""


@runtime_checkable
class IntentionLifetime(Protocol):
    """How long an intention not yet expressed stays pending (``intention_lifetime``)."""

    def lasts_one_consultation(self) -> bool:
        """Whether the intention always ends with the consultation at which it appears."""

    def alive(self, *, age_ticks: int, decisions: int, grid: TimeGrid) -> bool:
        """Whether the intention can still be expressed.

        Parameters
        ----------
        age_ticks : int
            Ticks since the consultation at which it appeared.
        decisions : int
            Decisions at which it was pending and not expressed.
        grid : TimeGrid
            Time grid of the run.
        """


#: Extension point of the sources of intentions.
INTENTION_SOURCE: ExtensionPoint[IntentionSource] = ExtensionPoint(
    "intention_source",
    IntentionSource,
    summary="Where the intentions of a message type come from.",
)

#: Extension point of the lifetimes of intentions.
INTENTION_LIFETIME: ExtensionPoint[IntentionLifetime] = ExtensionPoint(
    "intention_lifetime",
    IntentionLifetime,
    summary="How long an intention not yet expressed stays pending.",
)


# --------------------------------------------------------------------------- sources


class AlwaysParameters(ComponentParameters):
    """An intention is present at every consultation (the article's speech model)."""


class RateParameters(ComponentParameters):
    """Intentions appear at a rate per working hour (a Poisson process)."""

    per_hour: float = Field(
        ge=0,
        description=(
            "Intentions per working hour. A rate of 0 switches the type off without "
            "shifting the random draws of the other types (paired comparisons)."
        ),
    )


class BlockedParameters(ComponentParameters):
    """The member is blocked on their task: something to ask (needs tasks)."""


class RequestReadParameters(ComponentParameters):
    """The member has read a request for help they can answer (needs tasks)."""


class TaskFinishedParameters(ComponentParameters):
    """The member has finished a task, completed or failed (needs tasks)."""


@dataclass(frozen=True, slots=True)
class AlwaysSource:
    """An intention at every consultation; no draw."""

    def draws(self) -> int:
        """Return 0: the source does not draw."""
        return 0

    def always_present(self) -> bool:
        """Return true."""
        return True

    def appears(self, uniforms: tuple[float, ...], *, elapsed_hours: float) -> bool:
        """Return true: there is always something to say."""
        return True


@dataclass(frozen=True, slots=True)
class RateSource:
    """Intentions at ``per_hour`` per working hour; one draw per consultation."""

    per_hour: float

    def draws(self) -> int:
        """Return 1."""
        return 1

    def always_present(self) -> bool:
        """Return false."""
        return False

    def probability(self, elapsed_hours: float) -> float:
        """Return the probability that at least one need appeared in ``elapsed_hours``."""
        return -math.expm1(-self.per_hour * elapsed_hours)

    def appears(self, uniforms: tuple[float, ...], *, elapsed_hours: float) -> bool:
        """Return whether ``u < p``; strict, so that a probability of 0 never gives one."""
        return uniforms[0] < self.probability(elapsed_hours)


@dataclass(frozen=True, slots=True)
class WorkEventSource:
    """Intentions given by an event of the work; no draw, and none without the event."""

    name: str

    def event(self) -> str:
        """Return the event."""
        return self.name

    def draws(self) -> int:
        """Return 0: the source does not draw."""
        return 0

    def always_present(self) -> bool:
        """Return false."""
        return False

    def appears(self, uniforms: tuple[float, ...], *, elapsed_hours: float) -> bool:
        """Return false: time alone gives no intention."""
        return False


@dataclass(frozen=True, slots=True)
class PretextSource:
    """Stands for the reaction ``pretext``, which gives the intentions itself; no draw."""

    def draws(self) -> int:
        """Return 0: the source does not draw."""
        return 0

    def always_present(self) -> bool:
        """Return false."""
        return False

    def appears(self, uniforms: tuple[float, ...], *, elapsed_hours: float) -> bool:
        """Return false: time alone gives no pretext."""
        return False


def event_of(source: IntentionSource) -> str | None:
    """Return the event of the work that ``source`` depends on, if any."""
    return source.event() if isinstance(source, EventSource) else None


# --------------------------------------------------------------------------- lifetimes


class ConsultationParameters(ComponentParameters):
    """The intention ends with the consultation at which it appears."""


class HoursParameters(ComponentParameters):
    """The intention expires at the first consultation where its age reaches ``hours``."""

    hours: Annotated[ExactHours, Field(gt=0)] = Field(
        description=(
            "Lifetime in working hours, a whole number of ticks. Shorter than the time "
            "between two consultations, it is the same as 'consultation'."
        )
    )


class UntilResolvedParameters(ComponentParameters):
    """The intention waits as long as it has a point (sources of help only)."""


@dataclass(frozen=True, slots=True)
class ConsultationLifetime:
    """One consultation."""

    def lasts_one_consultation(self) -> bool:
        """Return true."""
        return True

    def alive(self, *, age_ticks: int, decisions: int, grid: TimeGrid) -> bool:
        """Return whether no decision has been taken yet."""
        return decisions == 0


@dataclass(frozen=True, slots=True)
class HoursLifetime:
    """A number of working hours."""

    hours: float

    def lasts_one_consultation(self) -> bool:
        """Return false."""
        return False

    def alive(self, *, age_ticks: int, decisions: int, grid: TimeGrid) -> bool:
        """Return whether the age is below the lifetime."""
        return age_ticks < ticks_of(self.hours, grid)


@dataclass(frozen=True, slots=True)
class UntilResolvedLifetime:
    """No limit: the intention ends when it is expressed or has no point any more."""

    def lasts_one_consultation(self) -> bool:
        """Return false."""
        return False

    def alive(self, *, age_ticks: int, decisions: int, grid: TimeGrid) -> bool:
        """Return true."""
        return True


# --------------------------------------------------------------------------- types


class MessageTypeParameters(ConfigSection):
    """A message type: its domain, social risk, and the source and lifetime of its intentions."""

    domain: Domain = Field(
        description=(
            "Domain of the type, for analyses only: 'task', 'socio_emotional', or "
            "'unspecified' (the article's 'generic' type)."
        )
    )
    social_risk: float = Field(
        default=0.0,
        ge=0,
        le=1,
        description=(
            "How much expressing a message of this type exposes the member to being judged, "
            "from 0 (no risk) to 1; it lowers the probability of expressing it in proportion "
            "to the member's fear of isolation."
        ),
    )
    source: Annotated[ComponentParameters, Slot(INTENTION_SOURCE, default="always")] = Field(
        description="Where the intentions of this type come from."
    )
    lifetime: Annotated[ComponentParameters, Slot(INTENTION_LIFETIME, default="consultation")] = (
        Field(description="How long an intention of this type stays pending.")
    )


@dataclass(frozen=True, slots=True)
class MessageType:
    """A message type of a run, with its components built.

    Attributes
    ----------
    code : str
        Code of the type, in lowercase (``help_request``).
    domain : str
        Domain of the type, for analyses.
    source : IntentionSource
        Source of its intentions.
    lifetime : IntentionLifetime
        Lifetime of its intentions.
    source_name, lifetime_name : str
        Names of the source and of the lifetime in the configuration, for the outputs.
    social_risk : float
        Social risk of its messages, in [0, 1].
    """

    code: str
    domain: str
    source: IntentionSource
    lifetime: IntentionLifetime
    source_name: str
    lifetime_name: str
    social_risk: float = 0.0

    @classmethod
    def generic(cls) -> MessageType:
        """Return the single type of the article's speech model."""
        return cls(
            GENERIC, "unspecified", AlwaysSource(), ConsultationLifetime(), "always", "consultation"
        )

    @classmethod
    def pretext(cls) -> MessageType:
        """Return the type of the pretexts: socio-emotional, without social risk (ADR-0035)."""
        return cls(
            PRETEXT,
            "socio_emotional",
            PretextSource(),
            UntilResolvedLifetime(),
            "alert_seen",
            "until_resolved",
        )


def check_types(types: Sequence[MessageType]) -> tuple[MessageType, ...]:
    """Return ``types`` in alphabetical order of codes, after checking them.

    Raises
    ------
    ValueError
        If there is no type, a code appears twice, a social risk is not in [0, 1], or a
        source always present has a lifetime longer than one consultation.
    """
    if not types:
        raise ValueError("At least one message type is needed.")
    ordered = tuple(sorted(types, key=lambda item: item.code))
    codes = [item.code for item in ordered]
    if len(set(codes)) != len(codes):
        raise ValueError(f"Message type codes must be unique, got {codes}.")
    for item in ordered:
        risk = item.social_risk
        if not (isinstance(risk, int | float) and math.isfinite(risk) and 0 <= risk <= 1):
            raise ValueError(
                f"Message type {item.code!r}: the social risk must be a number in [0, 1], "
                f"got {risk!r}."
            )
        if item.source.always_present() and not item.lifetime.lasts_one_consultation():
            raise ValueError(
                f"Message type {item.code!r}: a source always present needs the lifetime "
                "'consultation'."
            )
    return ordered


def problems_with_events(
    types: Sequence[MessageType], *, working: bool
) -> list[tuple[str, str, str]]:
    """Return what is wrong with the types whose intentions come from the work (ADR-0032).

    Parameters
    ----------
    types : sequence of MessageType
        Message types of the run.
    working : bool
        Whether the members have tasks.

    Returns
    -------
    list of (str, str, str)
        Code of the type, setting concerned (``source`` or ``lifetime``) and problem.
    """
    problems = []
    seen: dict[str, str] = {}
    for item in types:
        event = event_of(item.source)
        if isinstance(item.lifetime, UntilResolvedLifetime) and event not in _SETTLED_EVENTS:
            problems.append(
                (
                    item.code,
                    "lifetime",
                    f"nothing ever settles an intention of the source {item.source_name!r}: the "
                    "lifetime 'until_resolved' needs the source 'blocked' or 'request_read'; use "
                    "'hours'",
                )
            )
        if event is None:
            continue
        if event not in (*_SETTLED_EVENTS, TASK_FINISHED):
            problems.append((item.code, "source", f"unknown event of the work {event!r}"))
        elif not working:
            problems.append(
                (
                    item.code,
                    "source",
                    f"the source {item.source_name!r} needs tasks: set 'tasks' (for example "
                    "'tasks: competence_gap'), or use a source at a rate ('rate')",
                )
            )
        elif event in seen:
            problems.append(
                (
                    item.code,
                    "source",
                    f"the source {item.source_name!r} is already that of {seen[event]!r}: an "
                    "event of the work gives one type of message",
                )
            )
        seen.setdefault(event, item.code)
    return problems


def _always(parameters: AlwaysParameters) -> AlwaysSource:
    return AlwaysSource()


def _rate(parameters: RateParameters) -> RateSource:
    return RateSource(parameters.per_hour)


def _blocked(parameters: BlockedParameters) -> WorkEventSource:
    return WorkEventSource(BLOCKED)


def _request_read(parameters: RequestReadParameters) -> WorkEventSource:
    return WorkEventSource(REQUEST_READ)


def _task_finished(parameters: TaskFinishedParameters) -> WorkEventSource:
    return WorkEventSource(TASK_FINISHED)


def _consultation(parameters: ConsultationParameters) -> ConsultationLifetime:
    return ConsultationLifetime()


def _hours(parameters: HoursParameters) -> HoursLifetime:
    return HoursLifetime(parameters.hours)


def _until_resolved(parameters: UntilResolvedParameters) -> UntilResolvedLifetime:
    return UntilResolvedLifetime()


def register_intention_components(registry: Registry) -> None:
    """Add the extension points of intentions and their built-in components to ``registry``."""
    registry.add_extension_point(INTENTION_SOURCE)
    registry.register(INTENTION_SOURCE, Component("always", AlwaysParameters, _always))
    registry.register(INTENTION_SOURCE, Component("rate", RateParameters, _rate))
    registry.register(INTENTION_SOURCE, Component(BLOCKED, BlockedParameters, _blocked))
    registry.register(
        INTENTION_SOURCE, Component(REQUEST_READ, RequestReadParameters, _request_read)
    )
    registry.register(
        INTENTION_SOURCE, Component(TASK_FINISHED, TaskFinishedParameters, _task_finished)
    )
    registry.add_extension_point(INTENTION_LIFETIME)
    registry.register(
        INTENTION_LIFETIME, Component("consultation", ConsultationParameters, _consultation)
    )
    registry.register(INTENTION_LIFETIME, Component("hours", HoursParameters, _hours))
    registry.register(
        INTENTION_LIFETIME, Component("until_resolved", UntilResolvedParameters, _until_resolved)
    )
