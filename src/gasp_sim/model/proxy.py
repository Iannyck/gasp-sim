"""The affective proxy and its triggers (extension points ``affective_proxy``, ``proxy_trigger``).

The proxy is an agent apart, unique and replaceable: one proxy per run, chosen in the
configuration (ODD 2.2, ADR-0005). It neither sends nor receives messages: it observes the
activity of the team channel (who wrote, and when; never what) and shows a state, which
it translates into a **signal** to which the members react (ADR-0005, ADR-0019).

GASP, the virtual dog of the article, has three states [article]:

- ``napping`` (neutral): the team communicates; the dog sleeps and does not distract;
- ``waiting`` (sad): the team has been silent for too long; the dog asks for care;
- ``celebrating`` (happy): communication resumes after ``waiting``; the dog rewards it.

Its signal has two values [modelling assumption, ADR-0005]: ``alert`` in ``waiting``, which
acts before speaking (members find the courage to speak), and ``reward`` in
``celebrating``, which acts after speaking (it reinforces those who spoke).

When the dog is sad
-------------------
What counts as "silent for too long" is the **trigger**, a component inside the proxy
(ADR-0018). Two triggers are offered [modelling assumption]:

- ``participation``: the share of members who wrote during the last ``window_hours`` is
  below ``threshold``; the reading of the article ("when participation levels fell below
  predefined thresholds, the pet transitioned into a sad emotional state");
- ``silence`` (default): nobody wrote during the last ``silence_hours``; the reading of the
  description of the artefact ("inactivity exceeds a predefined threshold").

The choice of the trigger sets the regime of the proxy: a silence trigger fires only when
the channel is truly quiet, whereas a participation trigger whose threshold is above the
usual participation keeps the dog sad most of the time. The default silence of 0.5 hour is
a whole cycle of consultations without any message; in a team of 8 that consults every 30
minutes, a silence of 2 hours practically never happens (ADR-0019).

Transitions of GASP
-------------------
At each of its evaluations, the proxy looks at the activity *before* the current tick
(ODD 3: the proxy is evaluated before the consultations), then:

- ``napping`` → ``waiting`` when the trigger fires; this starts a new **episode**;
- ``waiting`` → ``celebrating`` when the trigger says that activity has resumed;
- ``celebrating`` → ``waiting`` when the trigger fires again (a new episode);
- ``celebrating`` → ``napping`` after ``celebrating_hours``.

The proxy starts in ``napping`` [modelling assumption]. It does not react before it has
observed a full window of its trigger: at the start of a run the channel is empty, and a
proxy that reacted at once would only show the start of the run. It does not react before
``start_after_hours`` either, which also allows a proxy introduced during a run. Until
then it stays in ``napping`` and gives no signal.

The state of the proxy is kept by the model and passed to the component, which holds no
state of its own.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated, Any, Protocol, Self, runtime_checkable

from pydantic import Field, model_validator

from gasp_sim.config.base import ComponentParameters, ExactHours, Slot
from gasp_sim.core.clock import TimeGrid
from gasp_sim.model._time import ticks_of
from gasp_sim.registry import Component, ExtensionPoint, Registry

__all__ = [
    "AFFECTIVE_PROXY",
    "CELEBRATING",
    "NAPPING",
    "NO_SIGNAL",
    "PROXY_TRIGGER",
    "WAITING",
    "AffectiveProxy",
    "ChannelActivity",
    "GaspParameters",
    "GaspProxy",
    "NoProxy",
    "NoProxyParameters",
    "ParticipationTrigger",
    "ParticipationTriggerParameters",
    "ProxyState",
    "ProxyTrigger",
    "Signal",
    "SilenceTrigger",
    "SilenceTriggerParameters",
    "register_proxies",
]

#: States of GASP (lower-case codes, as in configuration files and output tables).
NAPPING = "napping"
WAITING = "waiting"
CELEBRATING = "celebrating"


@dataclass(frozen=True, slots=True)
class Signal:
    """What the state of the proxy communicates to the members (ADR-0005).

    Attributes
    ----------
    alert : bool
        The proxy asks for attention; acts before speaking (courage).
    reward : bool
        The proxy rewards the resumption of communication; acts after speaking
        (reinforcement).
    """

    alert: bool
    reward: bool


#: The signal of a proxy that shows nothing in particular.
NO_SIGNAL = Signal(alert=False, reward=False)


@dataclass(frozen=True, slots=True)
class ProxyState:
    """State of a proxy during a run, kept by the model.

    Attributes
    ----------
    name : str
        Name of the state, declared by the proxy (for GASP: ``napping``, ``waiting``,
        ``celebrating``).
    signal : Signal
        Signal given in this state.
    episode : int or None
        Number of the current episode, from 0: an episode starts each time the proxy gives
        an alert after giving none. ``None`` before the first one.
    episode_start : int or None
        Tick at which the current episode started. A member who wrote at or after it
        helped to end the silence (author of the resumption).
    entered : int
        Tick at which the proxy entered this state.
    active : bool
        Whether the proxy could react at its last evaluation (false before it has observed
        a full window, or before ``start_after_hours``).
    """

    name: str
    signal: Signal
    episode: int | None = None
    episode_start: int | None = None
    entered: int = 0
    active: bool = False


@runtime_checkable
class ChannelActivity(Protocol):
    """What a proxy perceives of the team channel: who wrote, and when; never what."""

    @property
    def team_size(self) -> int:
        """Number of members of the team."""

    def senders_since(self, tick: int) -> frozenset[int]:
        """Return the members who wrote a message visible now, at or after ``tick``."""


@runtime_checkable
class ProxyTrigger(Protocol):
    """Says when the team has been silent for too long, and when it speaks again."""

    def window_ticks(self, grid: TimeGrid) -> int:
        """Return the time the trigger looks back, in ticks (at least one).

        The proxy does not react before it has observed a full window.
        """

    def fires(self, activity: ChannelActivity, *, tick: int, grid: TimeGrid) -> bool:
        """Return whether the team has been silent for too long, seen at ``tick``."""

    def recovered(self, activity: ChannelActivity, *, tick: int, grid: TimeGrid) -> bool:
        """Return whether communication has resumed, seen at ``tick``."""


@runtime_checkable
class AffectiveProxy(Protocol):
    """An affective proxy: observes the channel and gives a signal (``affective_proxy``)."""

    def initial_state(self) -> ProxyState | None:
        """Return the state at the start of the run; ``None`` if there is no proxy."""

    def period_ticks(self, grid: TimeGrid) -> int:
        """Return the time between two evaluations, in ticks (at least one).

        Evaluations happen at the ticks that are multiples of the period, continuously
        from one day to the next.
        """

    def window_ticks(self, grid: TimeGrid) -> int | None:
        """Return the time the proxy looks back, in ticks, if any.

        Used to warn when it is shorter than the time between two consultations.
        """

    def evaluate(
        self, state: ProxyState, activity: ChannelActivity, *, tick: int, grid: TimeGrid
    ) -> ProxyState:
        """Return the state of the proxy at ``tick``, from its previous state.

        ``activity`` holds the messages written before ``tick`` only.
        """


#: Extension point of the affective proxies.
AFFECTIVE_PROXY: ExtensionPoint[AffectiveProxy] = ExtensionPoint(
    "affective_proxy",
    AffectiveProxy,
    summary="The affective proxy of the team ('none': control condition).",
)

#: Extension point of the triggers of a proxy.
PROXY_TRIGGER: ExtensionPoint[ProxyTrigger] = ExtensionPoint(
    "proxy_trigger",
    ProxyTrigger,
    summary="When the team has been silent for too long, and when it speaks again.",
)


# --------------------------------------------------------------------------- triggers


class ParticipationTriggerParameters(ComponentParameters):
    """Fires when the share of members who wrote recently is below a threshold."""

    threshold: float = Field(
        default=0.5,
        ge=0,
        le=1,
        description=(
            "The trigger fires when the members who wrote during the window, divided by the "
            "size of the team, are fewer than this."
        ),
    )
    window_hours: Annotated[ExactHours, Field(gt=0)] = Field(
        default=0.5,
        description="Window over which the participation is measured, in working hours.",
    )
    resume_margin: float = Field(
        default=0.0,
        ge=0,
        le=1,
        description=(
            "Communication has resumed when the participation reaches the threshold plus "
            "this margin (0: as soon as it reaches the threshold)."
        ),
    )

    @model_validator(mode="after")
    def _check_reachable(self) -> Self:
        if self.threshold + self.resume_margin > 1:
            raise ValueError(
                "threshold + resume_margin must be at most 1, or communication could never "
                f"resume (got {self.threshold:g} + {self.resume_margin:g})"
            )
        return self


class SilenceTriggerParameters(ComponentParameters):
    """Fires when nobody wrote for some time."""

    silence_hours: Annotated[ExactHours, Field(gt=0)] = Field(
        default=0.5,
        description=(
            "The trigger fires when nobody wrote during this time, in working hours; "
            "communication has resumed as soon as someone writes."
        ),
    )


@dataclass(frozen=True, slots=True)
class ParticipationTrigger:
    """Fires below a participation threshold; communication resumes above it (+ margin)."""

    threshold: float
    window_hours: float
    resume_margin: float = 0.0

    def window_ticks(self, grid: TimeGrid) -> int:
        """Return the window, in ticks."""
        return ticks_of(self.window_hours, grid)

    def participation(self, activity: ChannelActivity, *, tick: int, grid: TimeGrid) -> float:
        """Return the members who wrote during the window before ``tick``, over the team."""
        start = tick - self.window_ticks(grid)
        return len(activity.senders_since(start)) / activity.team_size

    def fires(self, activity: ChannelActivity, *, tick: int, grid: TimeGrid) -> bool:
        """Return whether the participation is below the threshold."""
        return self.participation(activity, tick=tick, grid=grid) < self.threshold

    def recovered(self, activity: ChannelActivity, *, tick: int, grid: TimeGrid) -> bool:
        """Return whether the participation reaches the threshold plus the margin."""
        participation = self.participation(activity, tick=tick, grid=grid)
        return participation >= self.threshold + self.resume_margin


@dataclass(frozen=True, slots=True)
class SilenceTrigger:
    """Fires when nobody wrote during ``silence_hours``; resumes as soon as someone writes."""

    silence_hours: float

    def window_ticks(self, grid: TimeGrid) -> int:
        """Return the silence window, in ticks."""
        return ticks_of(self.silence_hours, grid)

    def fires(self, activity: ChannelActivity, *, tick: int, grid: TimeGrid) -> bool:
        """Return whether nobody wrote during the window before ``tick``."""
        return not activity.senders_since(tick - self.window_ticks(grid))

    def recovered(self, activity: ChannelActivity, *, tick: int, grid: TimeGrid) -> bool:
        """Return whether someone wrote during the window before ``tick``."""
        return not self.fires(activity, tick=tick, grid=grid)


# --------------------------------------------------------------------------- proxies


class GaspParameters(ComponentParameters):
    """GASP, the virtual dog of the article: napping, waiting (sad) or celebrating (happy)."""

    trigger: Annotated[ComponentParameters, Slot(PROXY_TRIGGER, default="silence")] = Field(
        description="When the dog becomes sad, and when communication has resumed."
    )
    celebrating_hours: Annotated[ExactHours, Field(gt=0)] = Field(
        default=0.5,
        description="How long the dog celebrates once communication resumes, in working hours.",
    )
    evaluation_period_hours: Annotated[ExactHours, Field(gt=0)] | None = Field(
        default=None,
        description=(
            "Time between two evaluations of the proxy, in working hours (the real artefact "
            "synchronises periodically); empty: at every tick."
        ),
    )
    start_after_hours: ExactHours = Field(
        default=0.0,
        description=(
            "The proxy stays napping, without signal, until this time, in working hours from "
            "the start of the run (0: as soon as it has observed a full window)."
        ),
    )


class NoProxyParameters(ComponentParameters):
    """No proxy: the control condition."""


@dataclass(frozen=True, slots=True)
class GaspProxy:
    """GASP: a state machine with three states, moved by its trigger."""

    trigger: ProxyTrigger
    celebrating_hours: float = 0.5
    evaluation_period_hours: float | None = None
    start_after_hours: float = 0.0

    def initial_state(self) -> ProxyState | None:
        """Return ``napping``, inactive, before any episode."""
        return ProxyState(NAPPING, NO_SIGNAL)

    def period_ticks(self, grid: TimeGrid) -> int:
        """Return the evaluation period, in ticks (every tick by default)."""
        if self.evaluation_period_hours is None:
            return 1
        return ticks_of(self.evaluation_period_hours, grid)

    def window_ticks(self, grid: TimeGrid) -> int | None:
        """Return the window of the trigger, in ticks."""
        return self.trigger.window_ticks(grid)

    def evaluate(
        self, state: ProxyState, activity: ChannelActivity, *, tick: int, grid: TimeGrid
    ) -> ProxyState:
        """Return the next state (see the module documentation)."""
        start = max(self.trigger.window_ticks(grid), ticks_of(self.start_after_hours, grid))
        if tick < start:
            return dataclasses.replace(state, active=False)
        fires = self.trigger.fires(activity, tick=tick, grid=grid)
        if state.name == WAITING:
            if self.trigger.recovered(activity, tick=tick, grid=grid):
                return self._enter(CELEBRATING, state, tick)
        elif fires:
            # From napping, or from celebrating when the silence comes back.
            episode = 0 if state.episode is None else state.episode + 1
            return ProxyState(WAITING, _SIGNALS[WAITING], episode, tick, tick, active=True)
        elif state.name == CELEBRATING and tick - state.entered >= ticks_of(
            self.celebrating_hours, grid
        ):
            return self._enter(NAPPING, state, tick)
        return dataclasses.replace(state, active=True)

    @staticmethod
    def _enter(name: str, state: ProxyState, tick: int) -> ProxyState:
        """Enter state ``name`` within the current episode."""
        return dataclasses.replace(
            state, name=name, signal=_SIGNALS[name], entered=tick, active=True
        )


_SIGNALS: Mapping[str, Signal] = {
    NAPPING: NO_SIGNAL,
    WAITING: Signal(alert=True, reward=False),
    CELEBRATING: Signal(alert=False, reward=True),
}


@dataclass(frozen=True, slots=True)
class NoProxy:
    """No proxy: no state, no signal, no evaluation."""

    def initial_state(self) -> ProxyState | None:
        """Return ``None``: there is no proxy."""
        return None

    def period_ticks(self, grid: TimeGrid) -> int:
        """Return 1 (never used: there is nothing to evaluate)."""
        return 1

    def window_ticks(self, grid: TimeGrid) -> int | None:
        """Return ``None``."""
        return None

    def evaluate(
        self, state: ProxyState, activity: ChannelActivity, *, tick: int, grid: TimeGrid
    ) -> ProxyState:
        """Return ``state`` unchanged."""
        return state


def _participation(parameters: ParticipationTriggerParameters) -> ParticipationTrigger:
    return ParticipationTrigger(
        parameters.threshold, parameters.window_hours, parameters.resume_margin
    )


def _silence(parameters: SilenceTriggerParameters) -> SilenceTrigger:
    return SilenceTrigger(parameters.silence_hours)


def _gasp(parameters: GaspParameters, components: Mapping[str, Any]) -> GaspProxy:
    return GaspProxy(
        components["trigger"],
        parameters.celebrating_hours,
        parameters.evaluation_period_hours,
        parameters.start_after_hours,
    )


def _none(parameters: NoProxyParameters) -> NoProxy:
    return NoProxy()


def register_proxies(registry: Registry) -> None:
    """Add the extension points of proxies and triggers, and their components, to ``registry``."""
    registry.add_extension_point(PROXY_TRIGGER)
    registry.register(
        PROXY_TRIGGER,
        Component("participation", ParticipationTriggerParameters, _participation),
    )
    registry.register(PROXY_TRIGGER, Component("silence", SilenceTriggerParameters, _silence))
    registry.add_extension_point(AFFECTIVE_PROXY)
    registry.register(AFFECTIVE_PROXY, Component("gasp", GaspParameters, _gasp))
    registry.register(AFFECTIVE_PROXY, Component("none", NoProxyParameters, _none))
