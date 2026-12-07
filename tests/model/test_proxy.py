"""Tests of the affective proxy, its triggers and its configuration (ADR-0019)."""

from collections.abc import Mapping
from dataclasses import dataclass, field

import pytest

from gasp_sim.api import ConfigError, TimeGrid, parse_config
from gasp_sim.model.config import GaspConfig, default_registry
from gasp_sim.model.proxy import (
    AFFECTIVE_PROXY,
    CELEBRATING,
    NAPPING,
    NO_SIGNAL,
    WAITING,
    AffectiveProxy,
    ChannelActivity,
    GaspProxy,
    NoProxy,
    ParticipationTrigger,
    ProxyState,
    ProxyTrigger,
    Signal,
    SilenceTrigger,
)

GRID = TimeGrid()  # 5-minute ticks


@dataclass
class Channel:
    """Activity of a channel: the tick of each message and its sender."""

    messages: list[tuple[int, int]] = field(default_factory=list)
    size: int = 4

    @property
    def team_size(self) -> int:
        return self.size

    def senders_since(self, tick: int) -> frozenset[int]:
        return frozenset(sender for at, sender in self.messages if at >= tick)


def test_protocols_are_satisfied() -> None:
    assert isinstance(Channel(), ChannelActivity)
    assert isinstance(ParticipationTrigger(0.5, 0.5), ProxyTrigger)
    assert isinstance(SilenceTrigger(1.0), ProxyTrigger)
    assert isinstance(GaspProxy(SilenceTrigger(1.0)), AffectiveProxy)
    assert isinstance(NoProxy(), AffectiveProxy)


# --------------------------------------------------------------------------- triggers


def test_participation_trigger_counts_the_senders_of_its_window() -> None:
    trigger = ParticipationTrigger(threshold=0.5, window_hours=0.5)
    assert trigger.window_ticks(GRID) == 6
    channel = Channel([(5, 0), (6, 1), (8, 1), (11, 2)])
    # At tick 12 the window is [6, 12): members 1 and 2 wrote, 2 of 4.
    assert trigger.participation(channel, tick=12, grid=GRID) == 0.5
    assert not trigger.fires(channel, tick=12, grid=GRID)
    assert trigger.recovered(channel, tick=12, grid=GRID)
    # At tick 14 the window is [8, 14): 1 and 2 again.
    assert trigger.participation(channel, tick=14, grid=GRID) == 0.5
    # At tick 17 the window is [11, 17): member 2 only, 1 of 4.
    assert trigger.fires(channel, tick=17, grid=GRID)
    assert not trigger.recovered(channel, tick=17, grid=GRID)


def test_participation_trigger_resumes_above_the_threshold_plus_the_margin() -> None:
    trigger = ParticipationTrigger(threshold=0.5, window_hours=0.5, resume_margin=0.25)
    half = Channel([(6, 0), (7, 1)])
    assert not trigger.fires(half, tick=12, grid=GRID)
    assert not trigger.recovered(half, tick=12, grid=GRID)
    three_quarters = Channel([(6, 0), (7, 1), (8, 2)])
    assert trigger.recovered(three_quarters, tick=12, grid=GRID)


def test_silence_trigger_fires_when_nobody_wrote_during_its_window() -> None:
    trigger = SilenceTrigger(silence_hours=1.0)
    assert trigger.window_ticks(GRID) == 12
    channel = Channel([(3, 0)])
    assert not trigger.fires(channel, tick=15, grid=GRID)  # window [3, 15)
    assert trigger.recovered(channel, tick=15, grid=GRID)
    assert trigger.fires(channel, tick=16, grid=GRID)  # window [4, 16)
    assert not trigger.recovered(channel, tick=16, grid=GRID)


# --------------------------------------------------------------------------- GASP


def napping() -> ProxyState:
    state = GaspProxy(SilenceTrigger(0.5)).initial_state()
    assert state is not None
    return state


def test_gasp_starts_napping_inactive_without_episode() -> None:
    assert napping() == ProxyState(NAPPING, NO_SIGNAL, None, None, 0, active=False)


def test_gasp_does_not_react_before_a_full_window() -> None:
    proxy = GaspProxy(SilenceTrigger(0.5))
    silent = Channel()
    state = proxy.evaluate(napping(), silent, tick=5, grid=GRID)
    assert (state.name, state.active) == (NAPPING, False)
    state = proxy.evaluate(state, silent, tick=6, grid=GRID)
    assert (state.name, state.active, state.signal) == (WAITING, True, Signal(True, False))


def test_gasp_does_not_react_before_start_after_hours() -> None:
    proxy = GaspProxy(SilenceTrigger(0.5), start_after_hours=1.0)
    state = proxy.evaluate(napping(), Channel(), tick=11, grid=GRID)
    assert (state.name, state.active) == (NAPPING, False)
    state = proxy.evaluate(state, Channel(), tick=12, grid=GRID)
    assert state.name == WAITING


def test_gasp_goes_through_an_episode() -> None:
    proxy = GaspProxy(SilenceTrigger(0.5), celebrating_hours=0.25)
    channel = Channel()
    state = proxy.evaluate(napping(), channel, tick=6, grid=GRID)
    assert (state.name, state.episode, state.episode_start, state.entered) == (WAITING, 0, 6, 6)
    state = proxy.evaluate(state, channel, tick=7, grid=GRID)
    assert (state.name, state.entered) == (WAITING, 6)
    channel.messages.append((7, 2))
    state = proxy.evaluate(state, channel, tick=8, grid=GRID)
    assert (state.name, state.signal, state.episode, state.entered) == (
        CELEBRATING,
        Signal(False, True),
        0,
        8,
    )
    assert state.episode_start == 6
    state = proxy.evaluate(state, channel, tick=10, grid=GRID)
    assert state.name == CELEBRATING  # 0.25 h = 3 ticks, from tick 8
    state = proxy.evaluate(state, channel, tick=11, grid=GRID)
    assert (state.name, state.signal, state.episode, state.entered) == (NAPPING, NO_SIGNAL, 0, 11)
    state = proxy.evaluate(state, channel, tick=12, grid=GRID)
    assert state.name == NAPPING
    state = proxy.evaluate(state, channel, tick=13, grid=GRID)
    assert state.name == NAPPING  # the message of tick 7 is still in the window [7, 13)
    state = proxy.evaluate(state, channel, tick=14, grid=GRID)
    assert (state.name, state.episode, state.episode_start) == (WAITING, 1, 14)


def test_gasp_goes_back_to_waiting_when_the_silence_comes_back_while_celebrating() -> None:
    proxy = GaspProxy(ParticipationTrigger(0.5, 0.5), celebrating_hours=1.0)
    channel = Channel([(6, 0), (6, 1)])
    state = ProxyState(CELEBRATING, Signal(False, True), 3, 2, 10, active=True)
    assert proxy.evaluate(state, channel, tick=12, grid=GRID).name == CELEBRATING
    state = proxy.evaluate(state, channel, tick=13, grid=GRID)
    assert (state.name, state.episode, state.episode_start, state.entered) == (WAITING, 4, 13, 13)


def test_gasp_evaluation_period() -> None:
    grid = TimeGrid()
    assert GaspProxy(SilenceTrigger(1.0)).period_ticks(grid) == 1
    assert GaspProxy(SilenceTrigger(1.0), evaluation_period_hours=0.5).period_ticks(grid) == 6
    assert GaspProxy(SilenceTrigger(1.0)).window_ticks(grid) == 12


def test_no_proxy_has_no_state() -> None:
    proxy = NoProxy()
    assert proxy.initial_state() is None
    assert proxy.period_ticks(GRID) == 1
    assert proxy.window_ticks(GRID) is None
    assert proxy.evaluate(napping(), Channel(), tick=3, grid=GRID) == napping()


# --------------------------------------------------------------------------- configuration


def proxy_of(text: str) -> Mapping[str, object]:
    loaded = parse_config("seed: 1\ndays: 1\n" + text, GaspConfig, default_registry())
    resolved: Mapping[str, object] = loaded.resolved()["proxy"]
    return resolved


def test_short_forms_of_the_proxy_and_its_trigger() -> None:
    assert proxy_of("proxy: none\n") == {"type": "none"}
    assert proxy_of("proxy: {type: gasp, trigger: participation}\n") == {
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
    }


def test_the_proxy_is_built_from_its_configuration() -> None:
    registry = default_registry()
    text = (
        "seed: 1\ndays: 1\nproxy:\n  type: gasp\n  trigger: {type: silence, silence_hours: 1}\n"
        "  celebrating_hours: 1\n  evaluation_period_hours: 0.25\n  start_after_hours: 2\n"
    )
    loaded = parse_config(text, GaspConfig, registry)
    proxy = registry.create(AFFECTIVE_PROXY, loaded.config.proxy)
    assert proxy == GaspProxy(SilenceTrigger(1.0), 1.0, 0.25, 2.0)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            "proxy:\n  type: gasp\n"
            "  trigger: {type: participation, threshold: 0.8, resume_margin: 0.3}\n",
            r"trigger: threshold \+ resume_margin must be at most 1",
        ),
        (
            "proxy: {type: gasp, trigger: {type: silence, silence_hours: 0.1}}\n",
            "must be a whole number of 5-minute ticks",
        ),
        ("proxy: {type: gasp, celebrating_hours: 0}\n", "must be greater than 0"),
        (
            "proxy: {type: gasp, evaluation_period_hours: 0.01}\n",
            "must be a whole number of 5-minute ticks",
        ),
        ("proxy: {type: gasp, start_after_hours: -1}\n", "must be at least 0"),
        ("proxy: {type: none, trigger: silence}\n", "unknown setting"),
        ("proxy: {trigger: silence}\n", "missing 'type': choose an affective_proxy among"),
    ],
)
def test_invalid_proxies(text: str, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        proxy_of(text)
