"""The GASP model: team, team channel, climate, proxy and decisions to speak (ODD 2 to 7).

At each consultation a member's intentions expire or appear (what they have to say,
:mod:`gasp_sim.model.intentions`); the member reads messages of the team channel (reading
habit), perceives a climate (climate perception), reacts to the signal of the affective
proxy, and expresses some of their intentions (expression policy) with a probability that
depends on their psychological safety and on the climate with which they decide
(expression probability). After the consultations of a tick, the climate of the team is
updated from the participation in the channel (climate rule).

Order within a tick (ODD section 3): at the first tick of a day, the consultations of the
day are scheduled; then the proxy, if it is evaluated at this tick, looks at the messages
written before the tick and updates its state and signal; then, with tasks, every member
works (:mod:`gasp_sim.model.work`, ADR-0031); then the members who consult decide, all
from what was visible before the tick (synchronous perception); their messages become
visible from the next tick; finally the climate of the team is updated.

Within a consultation (ADR-0019, ADR-0021, ADR-0032): the member reads, since a request for
help may give them something to say (:mod:`gasp_sim.model.requests`); intentions that have
no point any more end, others expire, new ones appear; then perception, reinforcement by
the reward (once per episode), courage from the alert, and the decision; intentions not
expressed then pass an occasion, and expire if their lifetime is over. With tasks, the
signal seen also decides which share of their time at work the member loses until their next
consultation (distraction, ADR-0034). The probability of
expressing an intention depends on the social risk of its type and on the member's fear of
isolation (ADR-0022); the probability *of speaking*, used by policies that first decide
whether to speak, is the one of a message of risk 0. When the run is finished
(``Simulation.finish``), intentions still pending are reported.

The model is built from components; :mod:`gasp_sim.model.config` builds it from a
configuration file.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from gasp_sim.core.clock import TimeGrid
from gasp_sim.core.context import StepContext
from gasp_sim.core.deferred import DeferredLog
from gasp_sim.core.phases import FunctionPhase
from gasp_sim.core.rng import RandomStreams, StreamMode, StreamScope, StreamSpec
from gasp_sim.core.simulation import Simulation
from gasp_sim.model._time import ticks_of
from gasp_sim.model.climate import ClimateRule
from gasp_sim.model.distributions import Distribution
from gasp_sim.model.expression import ExpressionProbability, SpeakerView
from gasp_sim.model.intentions import (
    BLOCKED,
    EXPIRED,
    EXPRESSED,
    GENERIC,
    PENDING,
    PRETEXT,
    REPLACED,
    REQUEST_READ,
    RESOLVED,
    TASK_FINISHED,
    MessageType,
    check_types,
    event_of,
    problems_with_events,
)
from gasp_sim.model.observations import (
    AgentDescribed,
    ClimateUpdated,
    Consulted,
    IntentionEnded,
    MessagePosted,
    MessageTypeDescribed,
    ProxyEvaluated,
)
from gasp_sim.model.perception import ClimatePerception
from gasp_sim.model.personality import FixedPersonality, PersonalityMapper
from gasp_sim.model.policies import Candidate, ExpressionPolicy, Independent
from gasp_sim.model.proxy import AffectiveProxy, NoProxy, ProxyState
from gasp_sim.model.reactions import (
    AUTHOR,
    BYSTANDER,
    ClimateCourage,
    ClimateReinforcement,
    Courage,
    Distraction,
    NoPretext,
    Pretext,
    Reinforcement,
    ShareDistraction,
)
from gasp_sim.model.reading import ReadingHabit
from gasp_sim.model.requests import ChannelMessage, TeamRequests
from gasp_sim.model.rhythms import WorkRhythm
from gasp_sim.model.tasks import TaskModel
from gasp_sim.model.work import TeamWork

__all__ = [
    "GENERIC",
    "INITIAL_INTENTIONS",
    "STREAMS",
    "Consultation",
    "GaspModel",
    "Message",
    "prelude_length",
]

#: Random streams of the model (ADR-0002, ADR-0010). Identifiers are permanent: never
#: change or reuse one. Reserved for later steps: 0 ``init`` (team), 1 ``proxy`` (team,
#: for proxies that draw). Nothing is drawn from the streams of work (4, 10, 11 and 12)
#: without tasks, nor from ``pretext`` without pretexts.
STREAMS = (
    StreamSpec("rhythm", 2, StreamScope.AGENT),
    StreamSpec("speech", 3, StreamScope.AGENT),
    StreamSpec("tasks", 4, StreamScope.AGENT),
    StreamSpec("traits", 5, StreamScope.AGENT),
    StreamSpec("perception", 6, StreamScope.AGENT),
    StreamSpec("personality", 7, StreamScope.AGENT),
    StreamSpec("intentions", 8, StreamScope.AGENT),
    StreamSpec("initial_intentions", 9, StreamScope.AGENT),
    StreamSpec("competence", 10, StreamScope.AGENT),
    StreamSpec("team_tasks", 11, StreamScope.TEAM),
    StreamSpec("task_order", 12, StreamScope.TEAM),
    StreamSpec("pretext", 13, StreamScope.AGENT),
)

#: Starts of the intentions: none pending (``empty``), or the stationary state of the
#: process of intentions (``stationary``, ADR-0025).
INITIAL_INTENTIONS = ("empty", "stationary")

#: Longest prelude of the stationary start, in consultations: a lifetime that never ends
#: within it has no stationary state to start from.
_PRELUDE_LIMIT = 1000


@dataclass(frozen=True, slots=True)
class Consultation:
    """Scheduled event: ``agent`` consults the team channel."""

    agent: int


@dataclass(frozen=True, slots=True)
class Message:
    """A message of the team channel; it has no text, its type stands for its content.

    ``reply_to`` is the number of the request for help it answers, if it answers one.
    """

    number: int
    sender: int
    message_type: str
    reply_to: int | None = None


@dataclass(slots=True)
class _Intention:
    """A pending intention of a member.

    ``decisions`` counts the decisions of the run at which it was pending; ``before``
    those of the prelude of a stationary start (ADR-0025), which count for its lifetime
    but are not reported as occasions of the run. ``matter`` is what it is about, when it
    comes from an event of the work (:mod:`gasp_sim.model.requests`).
    """

    number: int
    created: int
    decisions: int = 0
    alert_decisions: int = 0
    before: int = 0
    matter: int | None = None


@dataclass(slots=True)
class _Member:
    """State of a member during a run."""

    safety: float
    impression: float | None
    proxy_sensitivity: float
    reward_sensitivity: float
    speak_propensity: float
    fear_of_isolation: float
    profile: Mapping[str, float]
    previous: int | None = None
    intentions_since: int | None = None
    last_spoke: int | None = None
    rewarded_episode: int | None = None
    pretext_episode: int | None = None
    pending: dict[str, _Intention] = field(default_factory=dict)
    diligence: float = 0.5


@dataclass(frozen=True, slots=True)
class _ChannelActivity:
    """What the proxy perceives of the team channel: who wrote, and when."""

    channel: DeferredLog[Message]
    team_size: int

    def senders_since(self, tick: int) -> frozenset[int]:
        """Return the members who wrote a visible message at or after ``tick``."""
        return frozenset(entry.item.sender for entry in self.channel.visible_since(tick))


class GaspModel:
    """The GASP model: its state, its phases and the simulation that runs them.

    Parameters
    ----------
    team_size : int
        Number of members.
    seed : int
        Seed of the run.
    safety : Distribution
        Distribution of psychological safety.
    rhythm : WorkRhythm
        Consultation rhythm of the members.
    reading : ReadingHabit
        Reading habit of the members.
    perception : ClimatePerception
        Perception of the climate.
    climate_rule : ClimateRule
        Update rule of the climate of the team (and, by default, of impressions).
    expression : ExpressionProbability
        Probability of speaking.
    proxy : AffectiveProxy, optional
        The affective proxy (default: none, the control condition).
    personality : PersonalityMapper, optional
        Traits of the members (default: every sensitivity at 1, neutral propensity).
    courage : Courage, optional
        Reaction to the alert of the proxy (default: decision climate raised by 0.2).
    reinforcement : Reinforcement, optional
        Reaction to the reward of the proxy (default: none).
    message_types : sequence of MessageType, optional
        Message types and the sources and lifetimes of their intentions (default: the
        single type ``generic`` of the article, always present for one consultation).
    policy : ExpressionPolicy, optional
        Which pending intentions a member expresses (default: ``independent``).
    initial_climate : float, optional
        Climate of the team before the first update (default 0.5, neutral).
    participation_window_hours : float, optional
        Window over which the participation of the team is measured (default 0.5).
    grid : TimeGrid, optional
        Time grid (default: 5-minute ticks, 8-hour days).
    mode : StreamMode, optional
        Random-stream mode (default named; single is for verification only).
    initial_intentions : {"empty", "stationary"}, optional
        Intentions pending at the start (default ``empty``: none). With ``stationary``,
        each member starts in the stationary state of the process of intentions, given the
        probabilities of expression of that member at the start, in a neutral climate,
        without alert (ADR-0025, ODD 5).
    tasks : TaskModel, optional
        Simulated work of the members (default: no tasks).
    distraction : Distraction, optional
        Time at work that the signal of the proxy costs (default: 5 % for a member of
        sensitivity 1); no effect without tasks.
    pretext : Pretext, optional
        What the alert of the proxy gives to say (default: nothing). If active, the type
        ``pretext`` is added after the declared message types.

    Raises
    ------
    ValueError
        If the team has fewer than two members, a value is out of range, the
        reinforcement is active with a perception that keeps no impression, the message
        types are invalid (none, a code twice, a source always present that lives longer
        than one consultation; intentions that come from work without tasks), or a
        stationary start is asked for intentions whose lifetime does not end.
    """

    def __init__(
        self,
        *,
        team_size: int,
        seed: int,
        safety: Distribution,
        rhythm: WorkRhythm,
        reading: ReadingHabit,
        perception: ClimatePerception,
        climate_rule: ClimateRule,
        expression: ExpressionProbability,
        proxy: AffectiveProxy | None = None,
        personality: PersonalityMapper | None = None,
        courage: Courage | None = None,
        reinforcement: Reinforcement | None = None,
        message_types: Sequence[MessageType] | None = None,
        policy: ExpressionPolicy | None = None,
        initial_climate: float = 0.5,
        participation_window_hours: float = 0.5,
        grid: TimeGrid | None = None,
        mode: StreamMode = StreamMode.NAMED,
        initial_intentions: str = "empty",
        tasks: TaskModel | None = None,
        distraction: Distraction | None = None,
        pretext: Pretext | None = None,
    ) -> None:
        if team_size < 2:
            raise ValueError(f"team_size must be at least 2, got {team_size}.")
        if initial_intentions not in INITIAL_INTENTIONS:
            raise ValueError(
                f"initial_intentions must be one of {', '.join(INITIAL_INTENTIONS)}, "
                f"got {initial_intentions!r}."
            )
        _check_unit("initial_climate", initial_climate)
        reinforcement = reinforcement if reinforcement is not None else ClimateReinforcement()
        if reinforcement.active() and not perception.keeps_impression():
            raise ValueError(
                "The reinforcement by the reward of the proxy changes the impression of each "
                "member, but the perception keeps none (for example 'shared'): set its weight "
                "to 0 or use a perception with an impression of one's own "
                "('individual_memory')."
            )
        self.team_size = team_size
        self.grid = grid if grid is not None else TimeGrid()
        self.rhythm = rhythm
        self.reading = reading
        self.perception = perception
        self.climate_rule = climate_rule
        self.expression = expression
        self.proxy = proxy if proxy is not None else NoProxy()
        self.courage = courage if courage is not None else ClimateCourage(0.2)
        self.reinforcement = reinforcement
        self.distraction = distraction if distraction is not None else ShareDistraction()
        self.pretext = pretext if pretext is not None else NoPretext()
        self._declared = check_types(
            message_types if message_types is not None else (MessageType.generic(),)
        )
        self._pretexts = self.pretext.active()
        if self._pretexts and any(item.code == PRETEXT for item in self._declared):
            raise ValueError(
                f"The message type {PRETEXT!r} belongs to the reaction of that name: give another "
                "code to the declared one."
            )
        # Last, so that the decisions on the declared types keep their draws.
        self.message_types = (
            (*self._declared, MessageType.pretext()) if self._pretexts else self._declared
        )
        self.policy = policy if policy is not None else Independent()
        personality = personality if personality is not None else FixedPersonality()
        self._speech_draws = _draws(self.policy.draws(len(self._declared)), "policy")
        # What the policy needs for one more type comes from the stream of the pretexts.
        self._pretext_draws = _draws(
            _draws(self.policy.draws(len(self.message_types)), "policy") - self._speech_draws,
            "policy, for one more message type,",
        )
        self.streams = RandomStreams(seed=seed, specs=STREAMS, mode=mode)
        self.window = ticks_of(participation_window_hours, self.grid)
        if self.window < 1:
            raise ValueError("participation_window_hours must be at least one tick.")
        self.climate = initial_climate
        self.channel = DeferredLog[Message]("team_channel")
        self.proxy_state: ProxyState | None = self.proxy.initial_state()
        self._activity = _ChannelActivity(self.channel, team_size)
        self._proxy_period = self.proxy.period_ticks(self.grid)
        if self._proxy_period < 1:
            raise ValueError("The evaluation period of the proxy must be at least one tick.")
        self._messages = 0
        self._intentions = 0
        self._last_update: int | None = None
        self._members = [
            self._new_member(agent, safety, perception, personality) for agent in range(team_size)
        ]
        if initial_intentions == "stationary":
            self._start_stationary()
        self._work = (
            TeamWork(tasks, self.streams, [member.diligence for member in self._members], self.grid)
            if tasks is not None and tasks.active()
            else None
        )
        working = self._work is not None
        for code, _, problem in problems_with_events(self._declared, working=working):
            raise ValueError(f"Message type {code!r}: {problem}.")
        self._events = {
            message_type.code: event
            for message_type in self.message_types
            if (event := event_of(message_type.source)) is not None
        }
        self._requests = (
            TeamRequests(self._work, tasks.help_model())
            if self._events and self._work is not None and tasks is not None
            else None
        )
        self.simulation = Simulation(
            phases=[
                FunctionPhase("proxy", self._evaluate_proxy),
                *([FunctionPhase("work", self._advance_work)] if working else []),
                FunctionPhase("consultations", self._consult),
                FunctionPhase("climate", self._update_climate),
            ],
            day_start_phases=[FunctionPhase("start_day", self._start_day)],
            end_phases=[
                FunctionPhase("report_pending", self._report_pending),
                *([FunctionPhase("report_work", self._report_work)] if working else []),
            ],
            streams=self.streams,
            grid=self.grid,
            logs=[self.channel],
        )

    def _new_member(
        self,
        agent: int,
        safety: Distribution,
        perception: ClimatePerception,
        personality: PersonalityMapper,
    ) -> _Member:
        """Draw the state of member ``agent`` at the start of the run."""
        traits = personality.traits(agent, self.streams.agent("personality", agent))
        return _Member(
            safety=_check_unit(
                "psychological safety", safety.draw(self.streams.agent("traits", agent))
            ),
            impression=perception.initial_impression(self.streams.agent("perception", agent)),
            proxy_sensitivity=_check_unit("proxy sensitivity", traits.proxy_sensitivity),
            reward_sensitivity=_check_unit("reward sensitivity", traits.reward_sensitivity),
            speak_propensity=_check_unit("propensity to speak", traits.speak_propensity),
            fear_of_isolation=_check_unit("fear of isolation", traits.fear_of_isolation),
            profile={name: _check_unit(name, value) for name, value in traits.profile.items()},
            diligence=_check_unit("diligence", traits.work_diligence),
        )

    def _start_stationary(self) -> None:
        """Give every member the intentions of the stationary state (ADR-0025).

        The process of intentions is run before the start, consultation after
        consultation, every ``period_ticks`` of the rhythm, with the same sources, lifetimes
        and expression policy as during the run, and with the probabilities of expression
        of the member at the start, in a neutral climate (0.5), without alert. It runs for
        as many consultations as the longest lifetime lasts, so that what is pending at the
        start no longer depends on the (empty) state it began from: a draw from the
        stationary state, ages included. Nothing of this prelude is written; the intentions
        still pending at its end are pending at the start, created before tick 0. Draws come
        from the stream ``initial_intentions``, a fixed number per member.
        """
        period = self.rhythm.period_ticks(self.grid)
        if period < 1:
            raise ValueError("The period of the rhythm must be at least one tick.")
        consultations = prelude_length(self._declared, period, self.grid)
        types = self._declared  # no alert before the start, so no pretext either
        for agent, member in enumerate(self._members):
            stream = self.streams.agent("initial_intentions", agent)
            probabilities = self._probabilities(
                agent, member, 0.5, member.fear_of_isolation, alert=False
            )
            pending: dict[str, tuple[int, int]] = {}  # code -> (created tick, decisions)
            for step in range(consultations):
                tick = (step - consultations) * period
                for message_type in types:
                    found = pending.get(message_type.code)
                    if found is not None and not message_type.lifetime.alive(
                        age_ticks=tick - found[0], decisions=found[1], grid=self.grid
                    ):
                        del pending[message_type.code]
                elapsed = self.grid.ticks_to_hours(period)
                for message_type in types:
                    source = message_type.source
                    uniforms = tuple(
                        stream.random() for _ in range(_draws(source.draws(), "source"))
                    )
                    if source.always_present() or source.appears(uniforms, elapsed_hours=elapsed):
                        pending[message_type.code] = (tick, 0)
                candidates = [
                    Candidate(message_type.code in pending, probabilities[message_type.social_risk])
                    for message_type in types
                ]
                uniforms = tuple(
                    stream.random() for _ in range(_draws(self.policy.draws(len(types)), "policy"))
                )
                decision = self.policy.decide(
                    candidates, uniforms, speak_probability=probabilities[0.0]
                )
                for position in sorted(set(decision.expressed)):
                    pending.pop(types[position].code, None)
                for message_type in types:
                    found = pending.get(message_type.code)
                    if found is None:
                        continue
                    created, decisions = found[0], found[1] + 1
                    if message_type.lifetime.alive(
                        age_ticks=tick - created, decisions=decisions, grid=self.grid
                    ):
                        pending[message_type.code] = (created, decisions)
                    else:
                        del pending[message_type.code]
            for message_type in types:
                if message_type.code in pending:
                    created, decisions = pending[message_type.code]
                    member.pending[message_type.code] = _Intention(
                        self._intentions, created, before=decisions
                    )
                    self._intentions += 1
            # The next intentions may appear in the time since the last consultation of
            # the prelude, one period before the start.
            member.intentions_since = -period

    # ----------------------------------------------------------------- phases

    def _start_day(self, context: StepContext) -> None:
        """Describe the members (first tick only) and schedule the day's consultations."""
        if context.tick == 0:
            for agent, member in enumerate(self._members):
                context.publish(
                    AgentDescribed(
                        0,
                        agent,
                        member.safety,
                        member.impression,
                        extraversion=member.profile.get("extraversion"),
                        agreeableness=member.profile.get("agreeableness"),
                        speak_propensity=member.speak_propensity,
                        proxy_sensitivity=member.proxy_sensitivity,
                        reward_sensitivity=member.reward_sensitivity,
                        neuroticism=member.profile.get("neuroticism"),
                        fear_of_isolation=member.fear_of_isolation,
                        conscientiousness=member.profile.get("conscientiousness"),
                        work_diligence=member.diligence,
                        competence=self._work.competence[agent] if self._work else None,
                    )
                )
            for message_type in self.message_types:
                context.publish(
                    MessageTypeDescribed(
                        0,
                        message_type.code,
                        message_type.domain,
                        message_type.source_name,
                        message_type.lifetime_name,
                        message_type.social_risk,
                    )
                )
        for agent in range(self.team_size):
            ticks = self.rhythm.consultations_of_day(
                agent, self.grid, self.streams.agent("rhythm", agent)
            )
            for tick_of_day in ticks:
                if not 0 <= tick_of_day < self.grid.ticks_per_day:
                    raise ValueError(
                        f"The work rhythm gave tick {tick_of_day!r} for member {agent}; "
                        f"expected a tick of the day in [0, {self.grid.ticks_per_day})."
                    )
                context.schedule(Consultation(agent), at=context.tick + tick_of_day)

    def _evaluate_proxy(self, context: StepContext) -> None:
        """At its evaluation ticks, the proxy looks at the messages written before the tick."""
        state = self.proxy_state
        tick = context.tick
        if state is None or tick % self._proxy_period:
            return
        state = self.proxy.evaluate(state, self._activity, tick=tick, grid=self.grid)
        self.proxy_state = state
        context.publish(
            ProxyEvaluated(
                tick,
                state.name,
                state.signal.alert,
                state.signal.reward,
                state.episode,
                state.active,
            )
        )

    def _advance_work(self, context: StepContext) -> None:
        """Every member works for one tick, before the consultations (ADR-0007)."""
        assert self._work is not None
        ended = self._work.advance(context.tick)
        if self._requests is not None:
            self._requests.finished(ended)
        for task in ended:
            context.publish(task)

    def _report_work(self, context: StepContext) -> None:
        """End phase: report the tasks still under way at the end of the run."""
        assert self._work is not None
        for ended in self._work.report(context.tick):
            context.publish(ended)

    def _consult(self, context: StepContext) -> None:
        """Each consulting member reads, perceives, reacts to the proxy and decides."""
        tick = context.tick
        visible = self.channel.visible
        state = self.proxy_state
        alert = state is not None and state.signal.alert
        reward = state is not None and state.signal.reward
        for event in context.events_of_type(Consultation):
            agent = event.agent
            member = self._members[agent]
            reading = self.reading.read(
                visible, tick=tick, previous=member.previous, grid=self.grid
            )
            if self._requests is not None:
                self._requests.read(
                    agent,
                    (
                        ChannelMessage(entry.item.number, entry.item.sender, entry.item.reply_to)
                        for entry in reading.entries
                    ),
                )
                self._resolve(context, agent, member)
            self._expire(context, agent, member)
            self._generate(context, agent, member)
            extra = self._find_pretext(context, agent, member, alert=alert)
            others = {entry.item.sender for entry in reading.entries} - {agent}
            observed = len(others) / (self.team_size - 1) if reading.start_tick < tick else None
            elapsed = (
                self.grid.ticks_to_hours(tick - member.previous)
                if member.previous is not None
                else None
            )
            perceived = self.perception.perceive(
                member.impression,
                team_climate=self.climate,
                observed=observed,
                elapsed_hours=elapsed,
                rule=self.climate_rule,
            )
            perceived_climate = _check_unit("perceived climate", perceived.climate)
            impression = perceived.impression
            role = None
            if state is not None and reward and member.rewarded_episode != state.episode:
                # Reinforcement: once per episode, before the decision (ADR-0019).
                author = member.last_spoke is not None and (
                    state.episode_start is not None and member.last_spoke >= state.episode_start
                )
                role = AUTHOR if author else BYSTANDER
                member.rewarded_episode = state.episode
                if impression is not None:
                    reinforced = _check_unit(
                        "reinforced impression",
                        self.reinforcement.reinforce(
                            impression, author=author, sensitivity=member.reward_sensitivity
                        ),
                    )
                    # The perceived climate rises by as much as the impression.
                    perceived_climate = _check_unit(
                        "perceived climate", perceived_climate + (reinforced - impression)
                    )
                    impression = reinforced
            decision_climate = _check_unit(
                "decision climate",
                self.courage.decision_climate(
                    perceived_climate, alert=alert, sensitivity=member.proxy_sensitivity
                ),
            )
            decision_fear = _check_unit(
                "decision fear of isolation",
                self.courage.fear_of_isolation(
                    member.fear_of_isolation, alert=alert, sensitivity=member.proxy_sensitivity
                ),
            )
            types = self.message_types
            probabilities = self._probabilities(
                agent, member, decision_climate, decision_fear, alert=alert
            )
            # The probability of speaking, whatever the type: the one of a message of risk 0.
            probability = probabilities[0.0]
            candidates = [
                Candidate(
                    message_type.code in member.pending, probabilities[message_type.social_risk]
                )
                for message_type in types
            ]
            stream = context.streams.agent("speech", agent)
            uniforms = tuple(stream.random() for _ in range(self._speech_draws))
            decision = self.policy.decide(
                candidates, (*uniforms, *extra), speak_probability=probability
            )
            expressed = sorted(set(decision.expressed))
            if any(not candidates[position].pending for position in expressed):
                raise ValueError(
                    "The expression policy expressed a type without pending intention, at "
                    f"positions {expressed}."
                )
            if alert:
                for intention in member.pending.values():
                    intention.alert_decisions += 1
            context.publish(
                Consulted(
                    tick,
                    agent,
                    messages_read=len(reading.entries),
                    read_minutes=(tick - reading.start_tick) * self.grid.tick_minutes,
                    observed_participation=observed,
                    perceived_climate=perceived_climate,
                    alert_seen=alert if state is not None else None,
                    reward_seen=reward if state is not None else None,
                    reward_role=role,
                    decision_climate=decision_climate,
                    decision_fear=decision_fear,
                    probability=probability,
                    spoke=bool(expressed),
                    pending_intentions=len(member.pending),
                    messages_sent=len(expressed),
                    gate_passed=decision.gate_passed,
                )
            )
            for position in expressed:
                self._express(context, agent, member, types[position], alert=alert)
            self._pass_occasion(context, agent, member)
            if expressed:
                member.last_spoke = tick
            member.impression = impression
            member.previous = tick
            if self._work is not None:
                self._work.distract(
                    agent,
                    self.distraction.lost_share(
                        alert=alert,
                        reward=reward,
                        proxy_sensitivity=member.proxy_sensitivity,
                        reward_sensitivity=member.reward_sensitivity,
                    ),
                )
        if self._requests is not None:
            self._requests.apply(tick)

    def _probabilities(
        self,
        agent: int,
        member: _Member,
        decision_climate: float,
        decision_fear: float,
        *,
        alert: bool,
    ) -> dict[float, float]:
        """Return the probability of expressing a message, by social risk.

        One entry for risk 0 (the probability of speaking) and one per risk of a type.
        """
        probabilities: dict[float, float] = {}
        for risk in (0.0, *(message_type.social_risk for message_type in self.message_types)):
            if risk in probabilities:
                continue
            speaker = SpeakerView(
                member.safety,
                decision_climate,
                member.speak_propensity,
                decision_fear,
                risk,
            )
            probabilities[risk] = _check_unit(
                f"probability of speaking of member {agent}",
                self.courage.probability(
                    self.expression.probability(speaker),
                    alert=alert,
                    sensitivity=member.proxy_sensitivity,
                ),
            )
        return probabilities

    # ----------------------------------------------------------------- intentions

    def _find_pretext(
        self, context: StepContext, agent: int, member: _Member, *, alert: bool
    ) -> tuple[float, ...]:
        """Let the sad dog give something to say, once per episode (ADR-0035).

        Returns the draws that the expression policy needs for the type ``pretext``. They come
        from the stream ``pretext``, as does the one of the reaction: the same number at
        every consultation, used or not, so that pretexts shift no other draw.
        """
        if not self._pretexts:
            return ()
        stream = context.streams.agent("pretext", agent)
        found, *extra = (stream.random() for _ in range(1 + self._pretext_draws))
        state = self.proxy_state
        episode = state.episode if state is not None and alert else None
        if PRETEXT in member.pending and episode != member.pretext_episode:
            # The dog the member had in mind is no longer sad.
            self._end(context, agent, member, self.message_types[-1], RESOLVED)
        if episode is not None and episode != member.pretext_episode:
            member.pretext_episode = episode
            if self.pretext.appears(found, sensitivity=member.proxy_sensitivity):
                member.pending[PRETEXT] = _Intention(self._intentions, context.tick)
                self._intentions += 1
        return tuple(extra)

    def _resolve(self, context: StepContext, agent: int, member: _Member) -> None:
        """End the pending intentions that have no point any more (ADR-0032)."""
        assert self._requests is not None
        for message_type in self.message_types:
            event = self._events.get(message_type.code)
            intention = member.pending.get(message_type.code)
            if event is None or intention is None or intention.matter is None:
                continue
            if self._requests.settled(agent, event, intention.matter):
                self._end(context, agent, member, message_type, RESOLVED)

    def _expire(self, context: StepContext, agent: int, member: _Member) -> None:
        """End the pending intentions whose lifetime has run out since the last decision."""
        for message_type in self.message_types:
            intention = member.pending.get(message_type.code)
            if intention is not None and not message_type.lifetime.alive(
                age_ticks=context.tick - intention.created,
                decisions=intention.decisions + intention.before,
                grid=self.grid,
            ):
                self._end(context, agent, member, message_type, EXPIRED)

    def _generate(self, context: StepContext, agent: int, member: _Member) -> None:
        """Let each type give a new intention, in alphabetical order; one replaces another."""
        tick = context.tick
        if member.previous is not None:
            since = member.previous
        elif member.intentions_since is not None:
            since = member.intentions_since
        else:
            since = 0
        elapsed = self.grid.ticks_to_hours(tick - since)
        stream = context.streams.agent("intentions", agent)
        for message_type in self.message_types:
            source = message_type.source
            uniforms = tuple(stream.random() for _ in range(_draws(source.draws(), "source")))
            matter = self._raise_matter(agent, member, message_type)
            if (
                matter is not None
                or source.always_present()
                or source.appears(uniforms, elapsed_hours=elapsed)
            ):
                if message_type.code in member.pending:
                    self._end(context, agent, member, message_type, REPLACED)
                member.pending[message_type.code] = _Intention(
                    self._intentions, tick, matter=matter
                )
                self._intentions += 1

    def _raise_matter(self, agent: int, member: _Member, message_type: MessageType) -> int | None:
        """Return what the work of the team gives the member to say with this type, if any.

        A member asks, or answers, about one thing at a time: another request waits until
        the pending intention ends. News of a finished task replaces older news.
        """
        event = self._events.get(message_type.code)
        if event is None or self._requests is None:
            return None
        if event != TASK_FINISHED and message_type.code in member.pending:
            return None
        return self._requests.raise_matter(agent, event)

    def _express(
        self,
        context: StepContext,
        agent: int,
        member: _Member,
        message_type: MessageType,
        *,
        alert: bool,
    ) -> None:
        """Write the message of the pending intention of ``message_type``."""
        tick = context.tick
        intention = member.pending[message_type.code]
        age = self.grid.ticks_to_hours(tick - intention.created)
        event = self._events.get(message_type.code)
        reply_to = intention.matter if event == REQUEST_READ else None
        message = Message(self._messages, agent, message_type.code, reply_to)
        self._messages += 1
        self.channel.append(message)
        if self._requests is not None and intention.matter is not None:
            if event == BLOCKED:
                self._requests.asked(agent, intention.matter, message.number, tick)
            elif event == REQUEST_READ:
                self._requests.answered(agent)
        context.publish(
            MessagePosted(
                tick,
                message.number,
                agent,
                message_type.code,
                intention.number,
                age,
                reply_to=reply_to,
            )
        )
        self._end(
            context, agent, member, message_type, EXPRESSED, message=message.number, alert=alert
        )

    def _pass_occasion(self, context: StepContext, agent: int, member: _Member) -> None:
        """Intentions not expressed have let an occasion pass; end those that cannot wait."""
        for message_type in self.message_types:
            intention = member.pending.get(message_type.code)
            if intention is None:
                continue
            intention.decisions += 1
            if not message_type.lifetime.alive(
                age_ticks=context.tick - intention.created,
                decisions=intention.decisions + intention.before,
                grid=self.grid,
            ):
                self._end(context, agent, member, message_type, EXPIRED)

    def _end(
        self,
        context: StepContext,
        agent: int,
        member: _Member,
        message_type: MessageType,
        status: str,
        *,
        message: int | None = None,
        alert: bool | None = None,
    ) -> None:
        """Remove a pending intention and publish how it ended.

        ``alert`` tells whether the alert was seen at the consultation where it was
        expressed; ``None`` if it was not expressed.
        """
        intention = member.pending.pop(message_type.code)
        proxy = self.proxy_state is not None
        context.publish(
            IntentionEnded(
                context.tick,
                intention.number,
                agent,
                message_type.code,
                message_type.domain,
                created_tick=intention.created,
                status=status,
                age_hours=self.grid.ticks_to_hours(context.tick - intention.created),
                missed_occasions=intention.decisions,
                message=message,
                alert_decisions=intention.alert_decisions if proxy else None,
                expressed_with_alert=alert if proxy else None,
            )
        )

    def _report_pending(self, context: StepContext) -> None:
        """End phase: report the intentions still pending at the end of the run."""
        for agent, member in enumerate(self._members):
            for message_type in self.message_types:
                if message_type.code in member.pending:
                    self._end(context, agent, member, message_type, PENDING)

    def _update_climate(self, context: StepContext) -> None:
        """After consultations, update the climate of the team from its participation."""
        if not context.events_of_type(Consultation):
            return
        tick = context.tick
        recent = self.channel.visible_since(tick - self.window + 1)
        writers = {entry.item.sender for entry in (*recent, *self.channel.staged)}
        participation = len(writers) / self.team_size
        # The first update covers the participation window; later ones, the time since
        # the previous update.
        elapsed = self.window if self._last_update is None else tick - self._last_update
        climate = self.climate_rule.update(
            self.climate, participation, self.grid.ticks_to_hours(elapsed)
        )
        self.climate = _check_unit("climate", climate)
        self._last_update = tick
        context.publish(ClimateUpdated(tick, participation, self.climate))


def prelude_length(message_types: Sequence[MessageType], period: int, grid: TimeGrid) -> int:
    """Return the consultations of the prelude of a stationary start (ADR-0025).

    Enough for the longest lifetime to end: an intention created at the first consultation
    of the prelude is gone at its end, so that what is pending no longer depends on the
    empty state the prelude began from. Types whose intentions last one consultation need
    none, nor do those whose intentions come from work, which has not begun.

    Raises
    ------
    ValueError
        If the intentions of a type are still alive after :data:`_PRELUDE_LIMIT`
        consultations: there is no stationary state to start from.
    """
    longest = 0
    for message_type in message_types:
        if (
            message_type.lifetime.lasts_one_consultation()
            or event_of(message_type.source) is not None
        ):
            continue
        for count in range(1, _PRELUDE_LIMIT + 1):
            if not message_type.lifetime.alive(
                age_ticks=count * period, decisions=count, grid=grid
            ):
                longest = max(longest, count)
                break
        else:
            raise ValueError(
                f"a stationary start needs intentions that end: those of type "
                f"{message_type.code!r} are still alive after {_PRELUDE_LIMIT} consultations"
            )
    return longest


def _draws(count: int, what: str) -> int:
    """Return ``count`` if it is a valid number of draws; raise otherwise."""
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        raise ValueError(f"The {what} must declare a whole number of draws >= 0, got {count!r}.")
    return count


def _check_unit(name: str, value: float) -> float:
    """Return ``value`` if it is a finite number in [0, 1]; raise otherwise."""
    if not (isinstance(value, int | float) and math.isfinite(value) and 0 <= value <= 1):
        raise ValueError(f"The {name} must be a number in [0, 1], got {value!r}.")
    return float(value)
