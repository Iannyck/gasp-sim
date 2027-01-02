"""The GASP model as run by the experiment layer: build, checks, tables, summaries (ADR-0017).

The model (:mod:`gasp_sim.model`) publishes observations and does not depend on the
recording layer (ADR-0015); this module declares how a GASP run is built from a loaded
configuration and what is recorded:

- observation tables (level ``full``): ``agents``, ``message_types``, ``consultations``,
  ``messages``, ``intentions``, ``climate``, ``proxy_states`` (empty without proxy),
  ``tasks`` (empty without tasks);
- summaries (both levels): ``windows`` (one row per time window), ``run`` (one row per
  run), ``agent_run`` (one row per member and run), ``types`` (one row per message type
  and run) and ``agents`` (one row per member, as at the start of the run: the columns of
  the table ``agents`` without the time, so that the traits of the members are kept at the
  level ``summary``, ADR-0026) and ``work`` (one row per member and run, no row without
  tasks, ADR-0031).

The *mean participation* of a period is the mean, over the updates of the climate of the
team during the period, of the participation used for the update (members who wrote during
the participation window, divided by the size of the team). With synchronous rhythms, a
participation window equal to the consultation period and 50 working hours, it is the
measure of the article: the mean over 100 cycles of the participating agents divided by
the agents (formula 2).

The columns about the proxy are empty without proxy (control condition), so that the
files of both conditions have the same columns and can be compared side by side.

The *metrics* compared between the conditions of an experiment (ADR-0024) are declared in
:data:`METRICS`; the summaries joined member by member by the analysis (ADR-0026) in
:data:`MEMBERS`.
"""

from __future__ import annotations

import dataclasses
import math
import typing
import warnings
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from gasp_sim.analysis.members import MemberSummaries
from gasp_sim.analysis.metrics import (
    Gini,
    Metric,
    PeriodChange,
    PeriodMean,
    Ratio,
    RowMean,
    RunValue,
    WeightedMean,
)
from gasp_sim.config.base import RESERVED_COMPONENT_KEY
from gasp_sim.config.loader import ConfigError, ConfigIssue, LoadedConfig
from gasp_sim.core.clock import DurationRoundingWarning
from gasp_sim.core.simulation import Simulation
from gasp_sim.experiment.definition import ModelDefinition
from gasp_sim.model.climate import CLIMATE_RULE
from gasp_sim.model.config import PLUGIN_GROUP, GaspConfig, default_registry
from gasp_sim.model.distributions import DISTRIBUTION
from gasp_sim.model.expression import EXPRESSION_PROBABILITY
from gasp_sim.model.intentions import (
    BLOCKED,
    EXPIRED,
    EXPRESSED,
    INTENTION_LIFETIME,
    INTENTION_SOURCE,
    PENDING,
    PRETEXT,
    REPLACED,
    REQUEST_READ,
    RESOLVED,
    MessageType,
    event_of,
    problems_with_events,
)
from gasp_sim.model.model import GaspModel, prelude_length
from gasp_sim.model.observations import (
    AgentDescribed,
    ClimateUpdated,
    Consulted,
    IntentionEnded,
    MessagePosted,
    MessageTypeDescribed,
    ProxyEvaluated,
    TaskEnded,
)
from gasp_sim.model.perception import CLIMATE_PERCEPTION
from gasp_sim.model.personality import PERSONALITY_MAPPER, ListedPersonality
from gasp_sim.model.policies import EXPRESSION_POLICY
from gasp_sim.model.proxy import AFFECTIVE_PROXY, CELEBRATING, WAITING
from gasp_sim.model.reactions import (
    AUTHOR,
    BYSTANDER,
    COURAGE,
    DISTRACTION,
    PRETEXT_REACTION,
    REINFORCEMENT,
)
from gasp_sim.model.reading import READING_HABIT
from gasp_sim.model.rhythms import WORK_RHYTHM
from gasp_sim.model.tasks import COMPLETED, FAILED, ONGOING, TASK_MODEL
from gasp_sim.recording.tables import ObservationTable, Period, SummaryTable

__all__ = [
    "GASP",
    "MEMBERS",
    "SUMMARIES",
    "TABLES",
    "AgentRow",
    "AgentRunRow",
    "AgentRunSummary",
    "AgentSummary",
    "ParticipationRow",
    "ParticipationSummary",
    "TypeRunRow",
    "TypeRunSummary",
    "WorkRow",
    "WorkSummary",
    "build_message_types",
    "build_model",
    "check_config",
    "check_help",
    "check_initial_intentions",
    "check_message_types",
    "check_personality",
    "check_reactions",
    "check_windows",
]


def build_model(loaded: LoadedConfig[GaspConfig]) -> GaspModel:
    """Build the GASP model described by a loaded configuration.

    Rounded durations are not warned about again: the loader already reported them.
    """
    config = loaded.config
    registry = loaded.registry
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DurationRoundingWarning)
        return GaspModel(
            team_size=config.team_size,
            seed=config.seed,
            safety=registry.create(DISTRIBUTION, config.psychological_safety),
            rhythm=registry.create(WORK_RHYTHM, config.rhythm),
            reading=registry.create(READING_HABIT, config.reading),
            perception=registry.create(CLIMATE_PERCEPTION, config.perception),
            climate_rule=registry.create(CLIMATE_RULE, config.climate_rule),
            expression=registry.create(EXPRESSION_PROBABILITY, config.expression),
            proxy=registry.create(AFFECTIVE_PROXY, config.proxy),
            personality=registry.create(PERSONALITY_MAPPER, config.personality),
            courage=registry.create(COURAGE, config.reactions.courage),
            reinforcement=registry.create(REINFORCEMENT, config.reactions.reinforcement),
            message_types=build_message_types(loaded),
            policy=registry.create(EXPRESSION_POLICY, config.expression_policy),
            initial_climate=config.initial_climate,
            initial_intentions=config.initial_intentions,
            participation_window_hours=config.participation_window_hours,
            grid=config.time.grid(),
            mode=config.random_stream_mode(),
            tasks=registry.create(TASK_MODEL, config.tasks),
            distraction=registry.create(DISTRACTION, config.reactions.distraction),
            pretext=registry.create(PRETEXT_REACTION, config.reactions.pretext),
        )


def build_message_types(loaded: LoadedConfig[GaspConfig]) -> list[MessageType]:
    """Build the message types of a loaded configuration, with their components."""
    registry = loaded.registry
    return [
        MessageType(
            code,
            parameters.domain,
            registry.create(INTENTION_SOURCE, parameters.source),
            registry.create(INTENTION_LIFETIME, parameters.lifetime),
            getattr(parameters.source, RESERVED_COMPONENT_KEY),
            getattr(parameters.lifetime, RESERVED_COMPONENT_KEY),
            parameters.social_risk,
        )
        for code, parameters in loaded.config.message_types.items()
    ]


def check_config(loaded: LoadedConfig[GaspConfig]) -> list[ConfigIssue]:
    """Check settings that are valid one by one but not together.

    Returns the warnings of :func:`check_windows` and :func:`check_help`; raises the errors of
    :func:`check_personality`, :func:`check_reactions` and :func:`check_message_types`.
    """
    check_personality(loaded)
    check_reactions(loaded)
    check_message_types(loaded)
    check_initial_intentions(loaded)
    return [*check_windows(loaded), *check_help(loaded)]


def check_help(loaded: LoadedConfig[GaspConfig]) -> list[ConfigIssue]:
    """Warn when members could answer requests for help that nobody can write (ADR-0032)."""
    events = {event_of(item.source): item.code for item in build_message_types(loaded)}
    if REQUEST_READ not in events or BLOCKED in events:
        return []
    code = str(events[REQUEST_READ])
    return [
        ConfigIssue(
            ("message_types", code, "source"),
            "no type of message asks for help (source 'blocked'), so there will never be a "
            "request to answer: no message of this type will be written",
        )
    ]


def check_initial_intentions(loaded: LoadedConfig[GaspConfig]) -> None:
    """Refuse a stationary start for intentions whose lifetime does not end (ADR-0025).

    Raises
    ------
    ConfigError
        If ``initial_intentions`` is ``stationary`` and the intentions of a type are still
        alive after the longest prelude.
    """
    config = loaded.config
    if config.initial_intentions != "stationary":
        return
    grid = config.time.grid()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DurationRoundingWarning)
        rhythm = loaded.registry.create(WORK_RHYTHM, config.rhythm)
        try:
            prelude_length(build_message_types(loaded), rhythm.period_ticks(grid), grid)
        except ValueError as error:
            issue = ConfigIssue(("initial_intentions",), str(error))
            raise ConfigError(loaded.origin, [issue], loaded.warnings) from None


def check_message_types(loaded: LoadedConfig[GaspConfig]) -> None:
    """Refuse sources and lifetimes of intentions that do not go together.

    An intention always present is there again at every consultation: a longer lifetime
    would have no clear effect, and could be taken for one (ADR-0021). Intentions that come
    from work need tasks, and only those of a request or an answer can wait until they are
    resolved (ADR-0032). The code ``pretext`` belongs to the reaction of that name when it is
    on (ADR-0035).

    Raises
    ------
    ConfigError
        If a type has a source always present and a lifetime other than one consultation, a
        source that needs tasks without tasks, the source of another type when only one can
        have it, a lifetime that never ends, or the code of the pretexts when they are on.
    """
    types = build_message_types(loaded)
    working = loaded.registry.create(TASK_MODEL, loaded.config.tasks).active()
    issues = [
        ConfigIssue(("message_types", code, setting), problem)
        for code, setting, problem in problems_with_events(types, working=working)
    ]
    pretext = loaded.registry.create(PRETEXT_REACTION, loaded.config.reactions.pretext)
    if pretext.active() and PRETEXT in loaded.config.message_types:
        issues.append(
            ConfigIssue(
                ("message_types", PRETEXT),
                "this code belongs to the messages of the reaction 'reactions.pretext', which is "
                "on: give another code to this type, or set 'reactions.pretext: none'",
            )
        )
    for message_type in types:
        if (
            message_type.source.always_present()
            and not message_type.lifetime.lasts_one_consultation()
        ):
            issues.append(
                ConfigIssue(
                    ("message_types", message_type.code, "lifetime"),
                    f"the source {message_type.source_name!r} gives an intention at every "
                    "consultation, so its lifetime has no effect: use 'lifetime: "
                    "consultation', or a source at a rate ('rate') for intentions that wait",
                )
            )
    if issues:
        raise ConfigError(loaded.origin, issues, loaded.warnings)


def check_personality(loaded: LoadedConfig[GaspConfig]) -> None:
    """Refuse a list of profiles that does not give one profile per member.

    Raises
    ------
    ConfigError
        If the personality ``listed`` has more or fewer profiles than the team has members.
    """
    config = loaded.config
    mapper = loaded.registry.create(PERSONALITY_MAPPER, config.personality)
    if isinstance(mapper, ListedPersonality) and len(mapper.profiles) != config.team_size:
        issue = ConfigIssue(
            ("personality", "profiles"),
            f"{len(mapper.profiles)} profiles for a team of {config.team_size} members: give "
            "one profile per member, in the order of the members",
        )
        raise ConfigError(loaded.origin, [issue], loaded.warnings)


def check_reactions(loaded: LoadedConfig[GaspConfig]) -> None:
    """Refuse a reinforcement by the reward with a perception that keeps no impression.

    The reinforcement changes each member's impression of the climate; with the ``shared``
    perception there is none, and a weight above 0 would have no effect (ADR-0019).

    Raises
    ------
    ConfigError
        If the reinforcement is active and the perception keeps no impression.
    """
    config = loaded.config
    registry = loaded.registry
    reinforcement = registry.create(REINFORCEMENT, config.reactions.reinforcement)
    perception = registry.create(CLIMATE_PERCEPTION, config.perception)
    if reinforcement.active() and not perception.keeps_impression():
        issue = ConfigIssue(
            ("reactions", "reinforcement"),
            "the reinforcement changes the impression of each member, but the perception "
            f"{getattr(config.perception, RESERVED_COMPONENT_KEY)!r} keeps none: set 'weight' "
            "to 0, or use a perception with an impression of one's own (for example "
            "'individual_memory')",
        )
        raise ConfigError(loaded.origin, [issue], loaded.warnings)


def check_windows(loaded: LoadedConfig[GaspConfig]) -> list[ConfigIssue]:
    """Warn when a time window is shorter than the time between two consultations.

    Members would then often see an empty window, that is a participation of 0 (ODD
    appendix A, pitfall 9); a proxy would then often see a silence.
    """
    config = loaded.config
    grid = config.time.grid()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DurationRoundingWarning)
        period = loaded.registry.create(WORK_RHYTHM, config.rhythm).period_ticks(grid)
        empty = "that is a participation of 0"
        windows = [
            (
                ("participation_window_hours",),
                "the participation window",
                grid.hours_to_ticks(config.participation_window_hours),
                empty,
            ),
            (
                ("reading",),
                "the reading window",
                loaded.registry.create(READING_HABIT, config.reading).window_ticks(grid),
                empty,
            ),
            (
                ("proxy", "trigger"),
                "the window of the proxy",
                loaded.registry.create(AFFECTIVE_PROXY, config.proxy).window_ticks(grid),
                "and the proxy will see a silence that is only due to the rhythm",
            ),
        ]
    issues = []
    for location, what, ticks, consequence in windows:
        if ticks is not None and ticks < period:
            issues.append(
                ConfigIssue(
                    location,
                    f"{what} ({grid.ticks_to_hours(ticks):g} h) is shorter than the time "
                    f"between two consultations ({grid.ticks_to_hours(period):g} h): it will "
                    f"often be empty, {consequence}",
                )
            )
    return issues


# --------------------------------------------------------------------------- summaries


@dataclass(frozen=True, slots=True)
class ParticipationRow:
    """Participation and climate over a period (a time window or the whole run)."""

    consultations: int = field(
        metadata={"description": "Consultations during the period.", "unit": "consultation"}
    )
    messages: int = field(
        metadata={"description": "Messages written during the period.", "unit": "message"}
    )
    messages_per_agent: float = field(
        metadata={"description": "Messages divided by the size of the team.", "unit": "message"}
    )
    mean_participation: float | None = field(
        metadata={
            "description": (
                "Mean, over the updates of the climate during the period, of the members who "
                "wrote during the participation window divided by the size of the team; "
                "empty without update. With synchronous rhythms and a window equal to the "
                "consultation period, the measure of the article (formula 2)."
            ),
            "unit": "1",
        }
    )
    speech_per_consultation: float | None = field(
        metadata={
            "description": (
                "Share of the consultations at which the member spoke (speech per "
                "opportunity); empty without consultation."
            ),
            "unit": "1",
        }
    )
    mean_perceived_climate: float | None = field(
        metadata={
            "description": "Mean of the climate perceived at the consultations of the period.",
            "unit": "1",
        }
    )
    climate_at_end: float | None = field(
        metadata={
            "description": (
                "Climate of the team at the end of the period; empty before its first update."
            ),
            "unit": "1",
        }
    )
    mean_decision_climate: float | None = field(
        metadata={
            "description": (
                "Mean of the climate with which members decided at the consultations of the "
                "period (perceived climate, raised by courage when the alert is seen)."
            ),
            "unit": "1",
        }
    )
    consultations_with_alert: int | None = field(
        metadata={
            "description": (
                "Consultations at which the proxy gave its alert (exposure to the alert); "
                "empty without proxy."
            ),
            "unit": "consultation",
        }
    )
    consultations_with_reward: int | None = field(
        metadata={
            "description": (
                "Consultations at which the proxy gave its reward (exposure to the reward); "
                "empty without proxy."
            ),
            "unit": "consultation",
        }
    )
    speech_with_alert: float | None = field(
        metadata={
            "description": (
                "Share of the consultations with alert at which the member spoke; empty "
                "without such consultation. Descriptive only: the alert comes when the "
                "climate is already low; compare with the paired control condition."
            ),
            "unit": "1",
        }
    )
    episodes: int | None = field(
        metadata={
            "description": (
                "Episodes started during the period (alert after a time without alert); "
                "empty without proxy."
            ),
            "unit": "episode",
        }
    )
    waiting_share: float | None = field(
        metadata={
            "description": (
                "Share of the evaluations of the proxy during the period after which it was "
                "waiting (sad); empty without evaluation."
            ),
            "unit": "1",
        }
    )
    celebrating_share: float | None = field(
        metadata={
            "description": (
                "Share of the evaluations of the proxy during the period after which it was "
                "celebrating (happy); empty without evaluation."
            ),
            "unit": "1",
        }
    )
    mean_extraversion: float | None = field(
        metadata={
            "description": (
                "Mean extraversion of the members (composition of the team); empty without "
                "personality profile."
            ),
            "unit": "1",
        }
    )
    mean_agreeableness: float | None = field(
        metadata={
            "description": (
                "Mean agreeableness of the members (composition of the team); empty without "
                "personality profile."
            ),
            "unit": "1",
        }
    )
    mean_neuroticism: float | None = field(
        metadata={
            "description": (
                "Mean neuroticism of the members (composition of the team); empty without "
                "personality profile."
            ),
            "unit": "1",
        }
    )
    climate_updates: int = field(
        metadata={
            "description": (
                "Updates of the climate of the team during the period, over which the mean "
                "participation is taken; the weight of the period when periods are averaged."
            ),
            "unit": "update",
        }
    )


class ParticipationSummary:
    """Aggregator of :class:`ParticipationRow`; counts are reset at the end of every period."""

    def __init__(self) -> None:
        self._team_size = 0
        self._climate: float | None = None
        self._proxy = False
        self._episode: int | None = None
        self._extraversion: list[float] = []
        self._agreeableness: list[float] = []
        self._neuroticism: list[float] = []
        self._reset()

    def _reset(self) -> None:
        self._consultations = 0
        self._spoke = 0
        self._messages = 0
        self._participations: list[float] = []
        self._perceived: list[float] = []
        self._decision: list[float] = []
        self._with_alert = 0
        self._spoke_with_alert = 0
        self._with_reward = 0
        self._episodes = 0
        self._states: list[str] = []

    def observe(self, observation: object) -> None:
        """Take one observation into account."""
        if isinstance(observation, AgentDescribed):
            self._team_size += 1
            if observation.extraversion is not None:
                self._extraversion.append(observation.extraversion)
            if observation.agreeableness is not None:
                self._agreeableness.append(observation.agreeableness)
            if observation.neuroticism is not None:
                self._neuroticism.append(observation.neuroticism)
        elif isinstance(observation, Consulted):
            self._consultations += 1
            self._spoke += observation.spoke
            self._perceived.append(observation.perceived_climate)
            self._decision.append(observation.decision_climate)
            if observation.alert_seen is not None:
                self._proxy = True
            if observation.alert_seen:
                self._with_alert += 1
                self._spoke_with_alert += observation.spoke
            if observation.reward_seen:
                self._with_reward += 1
        elif isinstance(observation, MessagePosted):
            self._messages += 1
        elif isinstance(observation, ClimateUpdated):
            self._participations.append(observation.participation)
            self._climate = observation.climate
        elif isinstance(observation, ProxyEvaluated):
            self._proxy = True
            self._states.append(observation.state)
            if observation.episode is not None and observation.episode != self._episode:
                self._episodes += 1
                self._episode = observation.episode

    def rows(self, period: Period) -> Iterator[ParticipationRow]:
        """Return the row of the period that has just ended, and start a new period."""
        yield ParticipationRow(
            consultations=self._consultations,
            messages=self._messages,
            messages_per_agent=self._messages / self._team_size if self._team_size else 0.0,
            mean_participation=_mean(self._participations),
            speech_per_consultation=(
                self._spoke / self._consultations if self._consultations else None
            ),
            mean_perceived_climate=_mean(self._perceived),
            climate_at_end=self._climate,
            mean_decision_climate=_mean(self._decision),
            consultations_with_alert=self._with_alert if self._proxy else None,
            consultations_with_reward=self._with_reward if self._proxy else None,
            speech_with_alert=(
                self._spoke_with_alert / self._with_alert if self._with_alert else None
            ),
            episodes=self._episodes if self._proxy else None,
            waiting_share=_share(self._states, WAITING),
            celebrating_share=_share(self._states, CELEBRATING),
            mean_extraversion=_mean(self._extraversion),
            mean_agreeableness=_mean(self._agreeableness),
            mean_neuroticism=_mean(self._neuroticism),
            climate_updates=len(self._participations),
        )
        self._reset()


@dataclass(frozen=True, slots=True)
class AgentRunRow:
    """Speech of one member over the whole run."""

    agent: int = field(metadata={"description": "Member of the team, from 0."})
    consultations: int = field(
        metadata={"description": "Consultations of the member.", "unit": "consultation"}
    )
    messages: int = field(
        metadata={"description": "Messages written by the member.", "unit": "message"}
    )
    speech_per_consultation: float | None = field(
        metadata={
            "description": (
                "Share of the member's consultations at which they spoke; empty without "
                "consultation."
            ),
            "unit": "1",
        }
    )
    consultations_with_alert: int | None = field(
        metadata={
            "description": (
                "Consultations of the member at which the proxy gave its alert; empty without "
                "proxy."
            ),
            "unit": "consultation",
        }
    )
    speech_with_alert: float | None = field(
        metadata={
            "description": (
                "Share of the member's consultations with alert at which they spoke; empty "
                "without such consultation. Descriptive only: the alert comes when the "
                "climate is already low; compare with the paired control condition."
            ),
            "unit": "1",
        }
    )
    rewards_as_author: int | None = field(
        metadata={
            "description": (
                "Episodes whose reward the member received as an author (having written "
                "since the start of the episode); empty without proxy."
            ),
            "unit": "episode",
        }
    )
    rewards_as_bystander: int | None = field(
        metadata={
            "description": (
                "Episodes whose reward the member received as a bystander; empty without proxy."
            ),
            "unit": "episode",
        }
    )


#: Row of the summary ``agents``: the fields of :class:`AgentDescribed` but ``tick`` (every
#: member is described at tick 0), with the same descriptions and units, so that the two
#: cannot differ (ADR-0026).
AgentRow: type = dataclasses.make_dataclass(
    "AgentRow",
    [
        (item.name, typing.get_type_hints(AgentDescribed)[item.name], field(metadata=item.metadata))
        for item in dataclasses.fields(AgentDescribed)
        if item.name != "tick"
    ],
    frozen=True,
    slots=True,
    module=__name__,
)
AgentRow.__doc__ = "One member of the team, as at the start of the run (summary ``agents``)."

_AGENT_FIELDS = tuple(item.name for item in dataclasses.fields(AgentRow))


class AgentSummary:
    """Aggregator of :data:`AgentRow`: one row per member, in order of members."""

    def __init__(self) -> None:
        self._rows: list[object] = []

    def observe(self, observation: object) -> None:
        """Take one observation into account."""
        if isinstance(observation, AgentDescribed):
            self._rows.append(
                AgentRow(**{name: getattr(observation, name) for name in _AGENT_FIELDS})
            )

    def rows(self, period: Period) -> Iterator[object]:
        """Return one row per member."""
        return iter(self._rows)


class AgentRunSummary:
    """Aggregator of :class:`AgentRunRow`: one row per member, in order of members."""

    def __init__(self) -> None:
        self._agents: list[int] = []
        self._consultations: dict[int, int] = {}
        self._spoke: dict[int, int] = {}
        self._messages: dict[int, int] = {}
        self._proxy = False
        self._with_alert: dict[int, int] = {}
        self._spoke_with_alert: dict[int, int] = {}
        self._roles: dict[tuple[int, str], int] = {}

    def observe(self, observation: object) -> None:
        """Take one observation into account."""
        if isinstance(observation, AgentDescribed):
            self._agents.append(observation.agent)
        elif isinstance(observation, Consulted):
            agent = observation.agent
            self._consultations[agent] = self._consultations.get(agent, 0) + 1
            self._spoke[agent] = self._spoke.get(agent, 0) + observation.spoke
            if observation.alert_seen is not None:
                self._proxy = True
            if observation.alert_seen:
                self._with_alert[agent] = self._with_alert.get(agent, 0) + 1
                self._spoke_with_alert[agent] = (
                    self._spoke_with_alert.get(agent, 0) + observation.spoke
                )
            if observation.reward_role is not None:
                key = (agent, observation.reward_role)
                self._roles[key] = self._roles.get(key, 0) + 1
        elif isinstance(observation, MessagePosted):
            sender = observation.sender
            self._messages[sender] = self._messages.get(sender, 0) + 1

    def rows(self, period: Period) -> Iterator[AgentRunRow]:
        """Return one row per member."""
        for agent in self._agents:
            consultations = self._consultations.get(agent, 0)
            spoke = self._spoke.get(agent, 0)
            with_alert = self._with_alert.get(agent, 0)
            yield AgentRunRow(
                agent=agent,
                consultations=consultations,
                messages=self._messages.get(agent, 0),
                speech_per_consultation=spoke / consultations if consultations else None,
                consultations_with_alert=with_alert if self._proxy else None,
                speech_with_alert=(
                    self._spoke_with_alert[agent] / with_alert if with_alert else None
                ),
                rewards_as_author=self._roles.get((agent, AUTHOR), 0) if self._proxy else None,
                rewards_as_bystander=(
                    self._roles.get((agent, BYSTANDER), 0) if self._proxy else None
                ),
            )


@dataclass(frozen=True, slots=True)
class TypeRunRow:
    """Intentions and silence of one message type over the whole run."""

    message_type: str = field(metadata={"description": "Code of the message type."})
    domain: str = field(metadata={"description": "Domain of the type."})
    intentions: int = field(
        metadata={
            "description": (
                "Intentions of this type that appeared during the run (expressed + expired + "
                "replaced + resolved + pending at the end)."
            ),
            "unit": "intention",
        }
    )
    expressed: int = field(metadata={"description": "Intentions expressed.", "unit": "intention"})
    expired: int = field(
        metadata={
            "description": "Intentions whose lifetime ran out before they were expressed.",
            "unit": "intention",
        }
    )
    replaced: int = field(
        metadata={
            "description": "Intentions replaced by a newer one of the same type.",
            "unit": "intention",
        }
    )
    pending_at_end: int = field(
        metadata={"description": "Intentions still pending at the end.", "unit": "intention"}
    )
    silence_share: float | None = field(
        metadata={
            "description": (
                "Share of the ended intentions that were not expressed: (expired + replaced + "
                "resolved) / (expressed + expired + replaced + resolved); empty if none ended. "
                "For answers to requests, 'resolved' includes those that a colleague made "
                "unnecessary."
            ),
            "unit": "1",
        }
    )
    mean_age_at_expression_hours: float | None = field(
        metadata={
            "description": (
                "Mean age of the intentions when expressed; empty if none was expressed."
            ),
            "unit": "hour",
        }
    )
    social_risk: float = field(
        metadata={"description": "Social risk of the messages of this type.", "unit": "1"}
    )
    decisions: int = field(
        metadata={
            "description": (
                "Decisions at which an intention of this type was pending (expressed or not): "
                "the occasions to express it. Expressed / decisions is its rate of expression "
                "per occasion."
            ),
            "unit": "decision",
        }
    )
    decisions_with_alert: int | None = field(
        metadata={
            "description": (
                "Among the decisions, those at which the member saw the alert of the proxy; "
                "empty without proxy. Descriptive only: the alert comes when the climate is "
                "already low, so the rates with and without alert do not measure its effect; "
                "compare with the paired control condition."
            ),
            "unit": "decision",
        }
    )
    expressed_with_alert: int | None = field(
        metadata={
            "description": (
                "Intentions expressed at a consultation where the member saw the alert; empty "
                "without proxy. Descriptive only (see 'decisions_with_alert')."
            ),
            "unit": "intention",
        }
    )
    expressed_without_alert: int | None = field(
        metadata={
            "description": (
                "Intentions expressed at a consultation without alert; empty without proxy. "
                "Descriptive only (see 'decisions_with_alert')."
            ),
            "unit": "intention",
        }
    )
    resolved: int = field(
        metadata={
            "description": (
                "Intentions that had no point any more before they were expressed: the member "
                "was no longer blocked, the request had been answered or settled, or (type "
                "'pretext') the dog was no longer sad."
            ),
            "unit": "intention",
        }
    )


class TypeRunSummary:
    """Aggregator of :class:`TypeRunRow`: one row per message type, in alphabetical order."""

    def __init__(self) -> None:
        self._domains: dict[str, str] = {}
        self._risks: dict[str, float] = {}
        self._counts: dict[tuple[str, str], int] = {}
        self._ages: dict[str, list[float]] = {}
        self._decisions: dict[str, int] = {}
        self._alert_decisions: dict[str, int] = {}
        self._with_alert: dict[str, int] = {}
        self._proxy = False

    def observe(self, observation: object) -> None:
        """Take one observation into account."""
        if isinstance(observation, MessageTypeDescribed):
            self._domains[observation.message_type] = observation.domain
            self._risks[observation.message_type] = observation.social_risk
        elif isinstance(observation, ProxyEvaluated):
            self._proxy = True
        elif isinstance(observation, IntentionEnded):
            code = observation.message_type
            key = (code, observation.status)
            self._counts[key] = self._counts.get(key, 0) + 1
            expressed = observation.status == EXPRESSED
            # The decision at which it was expressed is not a missed occasion.
            self._decisions[code] = (
                self._decisions.get(code, 0) + observation.missed_occasions + expressed
            )
            if observation.alert_decisions is not None:
                self._alert_decisions[code] = (
                    self._alert_decisions.get(code, 0) + observation.alert_decisions
                )
            if expressed:
                self._ages.setdefault(code, []).append(observation.age_hours)
                self._with_alert[code] = self._with_alert.get(code, 0) + bool(
                    observation.expressed_with_alert
                )

    def rows(self, period: Period) -> Iterator[TypeRunRow]:
        """Return one row per message type."""
        for code in sorted(self._domains):
            expressed, expired, replaced, resolved, pending = (
                self._counts.get((code, status), 0)
                for status in (EXPRESSED, EXPIRED, REPLACED, RESOLVED, PENDING)
            )
            ended = expressed + expired + replaced + resolved
            with_alert = self._with_alert.get(code, 0)
            yield TypeRunRow(
                message_type=code,
                domain=self._domains[code],
                intentions=ended + pending,
                expressed=expressed,
                expired=expired,
                replaced=replaced,
                pending_at_end=pending,
                silence_share=(ended - expressed) / ended if ended else None,
                mean_age_at_expression_hours=_mean(self._ages.get(code, [])),
                social_risk=self._risks[code],
                decisions=self._decisions.get(code, 0),
                decisions_with_alert=(self._alert_decisions.get(code, 0) if self._proxy else None),
                expressed_with_alert=with_alert if self._proxy else None,
                expressed_without_alert=expressed - with_alert if self._proxy else None,
                resolved=resolved,
            )


@dataclass(frozen=True, slots=True)
class WorkRow:
    """Work of one member over the whole run."""

    agent: int = field(metadata={"description": "Member of the team, from 0."})
    completed: int = field(metadata={"description": "Tasks completed.", "unit": "task"})
    failed: int = field(metadata={"description": "Tasks that failed at their end.", "unit": "task"})
    ongoing: int = field(
        metadata={
            "description": "Tasks still under way at the end of the run (at most 1).",
            "unit": "task",
        }
    )
    blockages: int = field(
        metadata={"description": "Tasks during which the member became blocked.", "unit": "task"}
    )
    worked_hours: float = field(
        metadata={"description": "Hours of work done on the tasks.", "unit": "hour"}
    )
    blocked_hours: float = field(
        metadata={"description": "Hours during which the member was blocked.", "unit": "hour"}
    )
    mean_gap: float | None = field(
        metadata={
            "description": (
                "Mean, over the tasks of the member, of difficulty minus competence "
                "(positive: too hard for them)."
            ),
            "unit": "1",
        }
    )
    requests: int = field(
        metadata={
            "description": "Blockages for which the member asked for help.",
            "unit": "request",
        }
    )
    mean_hours_to_request: float | None = field(
        metadata={
            "description": (
                "Mean time from the blockage to the request, for the blockages with a request; "
                "empty without request. Blockages without request are left out: read it beside "
                "'requests' and 'blockages'."
            ),
            "unit": "hour",
        }
    )
    helped: int = field(
        metadata={
            "description": "Blockages ended by the answer of a colleague.",
            "unit": "task",
        }
    )
    answers: int = field(
        metadata={
            "description": "Answers of the member to requests for help, useful or not.",
            "unit": "message",
        }
    )
    helping_hours: float = field(
        metadata={"description": "Hours spent answering colleagues.", "unit": "hour"}
    )
    distracted_hours: float = field(
        metadata={"description": "Hours lost to the proxy (distraction).", "unit": "hour"}
    )


class WorkSummary:
    """Aggregator of :class:`WorkRow`: one row per member; no row without tasks."""

    def __init__(self) -> None:
        self._tasks: dict[int, list[TaskEnded]] = {}
        self._answers: dict[int, int] = {}

    def observe(self, observation: object) -> None:
        """Take one observation into account."""
        if isinstance(observation, AgentDescribed) and observation.competence is not None:
            self._tasks[observation.agent] = []
        elif isinstance(observation, TaskEnded):
            self._tasks[observation.agent].append(observation)
        elif isinstance(observation, MessagePosted) and observation.reply_to is not None:
            self._answers[observation.sender] = self._answers.get(observation.sender, 0) + 1

    def rows(self, period: Period) -> Iterator[WorkRow]:
        """Return one row per member."""
        for agent, tasks in self._tasks.items():
            statuses = [task.status for task in tasks]
            delays = [task.hours_to_request for task in tasks if task.hours_to_request is not None]
            yield WorkRow(
                agent=agent,
                completed=statuses.count(COMPLETED),
                failed=statuses.count(FAILED),
                ongoing=statuses.count(ONGOING),
                blockages=sum(task.blocked_tick is not None for task in tasks),
                worked_hours=math.fsum(task.worked_hours for task in tasks),
                blocked_hours=math.fsum(task.blocked_hours for task in tasks),
                mean_gap=_mean([task.gap for task in tasks]),
                requests=len(delays),
                mean_hours_to_request=_mean(delays),
                helped=sum(task.helped_tick is not None for task in tasks),
                answers=self._answers.get(agent, 0),
                helping_hours=math.fsum(task.helping_hours for task in tasks),
                distracted_hours=math.fsum(task.distracted_hours for task in tasks),
            )


def _mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _share(states: Sequence[str], state: str) -> float | None:
    return states.count(state) / len(states) if states else None


#: Observation tables of the GASP model.
TABLES = (
    ObservationTable("agents", AgentDescribed, "One row per member of the team."),
    ObservationTable("message_types", MessageTypeDescribed, "One row per message type of the run."),
    ObservationTable("consultations", Consulted, "One row per consultation of the channel."),
    ObservationTable("messages", MessagePosted, "One row per message of the team channel."),
    ObservationTable(
        "intentions",
        IntentionEnded,
        "One row per intention, when it ends (expressed, expired, replaced) or, if still "
        "pending, at the end of the run.",
    ),
    ObservationTable("climate", ClimateUpdated, "One row per update of the climate."),
    ObservationTable(
        "proxy_states",
        ProxyEvaluated,
        "One row per evaluation of the proxy; empty without proxy.",
    ),
    ObservationTable(
        "tasks",
        TaskEnded,
        "One row per task, when it is completed or fails or, if still under way, at the end "
        "of the run; empty without tasks.",
    ),
)

#: Summary tables of the GASP model.
SUMMARIES = (
    SummaryTable(
        "windows",
        ParticipationRow,
        ParticipationSummary,
        per="window",
        description="Participation and climate in each time window.",
    ),
    SummaryTable(
        "run",
        ParticipationRow,
        ParticipationSummary,
        per="run",
        description="Participation and climate over the whole run.",
    ),
    SummaryTable(
        "agent_run",
        AgentRunRow,
        AgentRunSummary,
        per="run",
        description="Speech of each member over the whole run.",
    ),
    SummaryTable(
        "types",
        TypeRunRow,
        TypeRunSummary,
        per="run",
        description="Intentions and silence of each message type over the whole run.",
    ),
    SummaryTable(
        "agents",
        AgentRow,
        AgentSummary,
        per="run",
        description=(
            "One row per member of the team, as at the start of the run: the table 'agents' "
            "without the time, kept at both levels."
        ),
    ),
    SummaryTable(
        "work",
        WorkRow,
        WorkSummary,
        per="run",
        description="Work of each member over the whole run; empty without tasks.",
    ),
)

#: Summaries of the members of a GASP run, joined by the analysis (ADR-0026): their traits
#: (summary ``agents``), then their speech (summary ``agent_run``); speech per consultation
#: and messages are compared member by member between conditions, and between groups of
#: members (ADR-0027), speech per consultation also in log-odds. With tasks, their work
#: (summary ``work``) is joined too, and the tasks completed and the hours blocked are
#: compared (ADR-0033).
MEMBERS = MemberSummaries(
    traits="agents",
    results=("agent_run", "work"),
    compared=("speech_per_consultation", "messages", "completed", "blocked_hours"),
    proportions=("speech_per_consultation",),
)


def _build(loaded: LoadedConfig[Any]) -> Simulation:
    return build_model(loaded).simulation


#: Metrics of the GASP model compared between the conditions of an experiment (ADR-0024).
#: The four first are computed per time window and can exclude a warm-up; the others are
#: computed over the whole run. The exposure to the proxy has no value without proxy
#: (ADR-0027). Those about work come last; without tasks, they are left out (ADR-0033).
METRICS: tuple[Metric, ...] = (
    PeriodMean(
        "participation",
        "Mean participation: members who wrote during the participation window divided by "
        "the size of the team, averaged over the updates of the climate (the measure of "
        "the article in its setting).",
        column="mean_participation",
        weight="climate_updates",
        proportion=True,
    ),
    PeriodMean(
        "speech_per_consultation",
        "Share of the consultations at which the member spoke (speech per opportunity).",
        column="speech_per_consultation",
        weight="consultations",
        proportion=True,
    ),
    PeriodMean(
        "messages_per_member",
        "Messages written, divided by the size of the team.",
        column="messages_per_agent",
        weight=None,
    ),
    PeriodChange(
        "participation_decline",
        "Participation of the first time window minus that of the last fifth of the "
        "windows, after the warm-up (positive: participation declines; criterion (i) of "
        "the comparison with the article). With windows of one cycle of consultations, the "
        "first cycle against the last fifth of the run. A measure built for this project.",
        column="mean_participation",
        weight="climate_updates",
    ),
    PeriodMean(
        "perceived_climate",
        "Mean of the climate perceived at the consultations.",
        column="mean_perceived_climate",
        weight="consultations",
    ),
    WeightedMean(
        "mean_risk_of_messages",
        "Mean social risk of the messages expressed (each message counts once): whether "
        "members say riskier things, read beside the number of messages. A measure built "
        "for this project.",
        summary="types",
        value="social_risk",
        weight="expressed",
    ),
    Ratio(
        "expression_rate",
        "Intentions expressed divided by the decisions where they were pending (expression "
        "per opportunity), per message type.",
        summary="types",
        numerator=("expressed",),
        denominator=("decisions",),
        group="message_type",
        position="social_risk",
    ),
    Ratio(
        "silence_share",
        "Intentions not expressed (expired, replaced or resolved) divided by the intentions "
        "ended, per message type. For answers to requests for help, it includes those that a "
        "colleague made unnecessary.",
        summary="types",
        numerator=("expired", "replaced", "resolved"),
        denominator=("expressed", "expired", "replaced", "resolved"),
        group="message_type",
        position="social_risk",
        optional=("resolved",),
    ),
    Gini(
        "speech_gini",
        "Gini coefficient of the messages written by the members (inequality of speech).",
        summary="agent_run",
        column="messages",
    ),
    Gini(
        "speech_gini_per_consultation",
        "Gini coefficient of the speech per consultation of the members (inequality of "
        "speech per opportunity, which does not depend on how often members consult).",
        summary="agent_run",
        column="speech_per_consultation",
    ),
    Ratio(
        "alert_exposure",
        "Consultations at which the proxy gave its alert, divided by the consultations "
        "(exposure of the team to the alert, over the whole run); no value without proxy. "
        "Descriptive: compare it between cells in the same condition, not with the "
        "control condition (ADR-0027).",
        summary="run",
        numerator=("consultations_with_alert",),
        denominator=("consultations",),
        empty="no_value",
    ),
    RunValue(
        "waiting_share",
        "Share of the evaluations of the proxy after which it was waiting (sad), over the "
        "whole run; no value without proxy. Descriptive: compare it between cells in the "
        "same condition, not with the control condition (ADR-0027).",
        summary="run",
        column="waiting_share",
        proportion=True,
    ),
    RowMean(
        "tasks_completed_per_member",
        "Tasks completed by a member over the whole run, mean of the members.",
        summary="work",
        column="completed",
    ),
    Ratio(
        "task_failure_share",
        "Tasks that failed divided by the tasks that ended (completed or failed).",
        summary="work",
        numerator=("failed",),
        denominator=("completed", "failed"),
    ),
    Ratio(
        "blocked_time_share",
        "Hours during which members were blocked divided by their hours (worked, blocked, "
        "spent helping or lost to the proxy).",
        summary="work",
        numerator=("blocked_hours",),
        denominator=("worked_hours", "blocked_hours", "helping_hours", "distracted_hours"),
        optional=("distracted_hours",),
    ),
    Ratio(
        "help_request_share",
        "Blockages for which the member asked for help divided by the blockages; 0 when the "
        "message types of the run do not let blocked members ask (without the preset 'work').",
        summary="work",
        numerator=("requests",),
        denominator=("blockages",),
    ),
    WeightedMean(
        "hours_to_help_request",
        "Mean working hours from a blockage to the request for help, over the blockages with "
        "a request. Those without request are left out, so it can rise when members who "
        "stayed silent start to ask late: read it beside help_request_share.",
        summary="work",
        value="mean_hours_to_request",
        weight="requests",
    ),
    Ratio(
        "distracted_time_share",
        "Hours that members lost to the proxy divided by their hours (worked, blocked, spent "
        "helping or lost); 0 without proxy. What the dog costs in time, set by the shares of "
        "the distraction: read it beside tasks_completed_per_member, the balance of its cost "
        "and of its help.",
        summary="work",
        numerator=("distracted_hours",),
        denominator=("worked_hours", "blocked_hours", "helping_hours", "distracted_hours"),
        optional=("distracted_hours",),
    ),
)


#: The GASP model, as run by ``gasp-sim run``.
GASP: ModelDefinition[GaspConfig] = ModelDefinition(
    name="GASP",
    schema=GaspConfig,
    registry=default_registry,
    build=_build,
    plugin_group=PLUGIN_GROUP,
    tables=TABLES,
    summaries=SUMMARIES,
    headline=(
        ("run", "consultations"),
        ("run", "messages"),
        ("run", "mean_participation"),
    ),
    checks=check_config,
    metrics=METRICS,
    primary_metric="participation",
    cell_metrics=("participation", "participation_decline"),
    members=MEMBERS,
)
