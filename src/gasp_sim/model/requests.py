"""What work gives members to say: blockages, requests for help, finished tasks (ODD 7.7).

This module links the work of a team (:mod:`gasp_sim.model.work`) to the team channel. It
keeps the requests for help of a run, who has read them and who has answered, and says what
each member could write about. It decides nothing about speech: whether a member *dares* to
ask or to answer is left to the expression policy, like any other intention (ADR-0032).

A *matter* is what an intention is about, as a number: a blockage, the message of a request,
or a task just finished. Each matter gives one intention at most to a member.

- ``blocked``: the member is blocked. Settled when they no longer are.
- ``request_read``: the member has read a request they are able to answer; if there are
  several, the oldest first (in a random order if written at the same tick). Settled when
  the member has read an answer to it, or when the one who asked is no longer blocked. That
  a colleague has found the way out alone is assumed to be known to everyone [modelling
  assumption]; without it, members would answer requests that no longer need it.
- ``task_finished``: the member has finished a task, completed or failed, since their last
  consultation. Nothing settles it.

Members only know what they read: reading habits decide which requests and answers they see.
Within a tick, all members consult from the same frozen state (ADR-0007): the answers read
and the time spent helping change the work once all consultations of the tick are over
(:meth:`TeamRequests.apply`), so that the order of the members has no effect.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from gasp_sim.model.helping import HelpModel
from gasp_sim.model.intentions import BLOCKED, REQUEST_READ, TASK_FINISHED
from gasp_sim.model.observations import TaskEnded
from gasp_sim.model.work import TeamWork

__all__ = ["ChannelMessage", "TeamRequests"]


@dataclass(frozen=True, slots=True)
class ChannelMessage:
    """What a member sees of a message: its number, its sender and what it answers."""

    number: int
    sender: int
    reply_to: int | None


@dataclass(frozen=True, slots=True)
class _Request:
    """A request for help: who asked, about which blockage, and its place among requests."""

    asker: int
    blockage: int
    place: tuple[int, int]


@dataclass(slots=True)
class _Reader:
    """What a member knows of the requests of their colleagues, and what they raised."""

    unsettled: list[int] = field(default_factory=list)  # requests read, oldest first
    answered: set[int] = field(default_factory=set)  # requests with an answer they read
    raised: set[tuple[str, int]] = field(default_factory=set)  # matters already raised
    finished: int | None = None


class TeamRequests:
    """The requests for help of a run, and what work gives each member to say.

    Parameters
    ----------
    work : TeamWork
        Work of the team.
    help_model : HelpModel
        Who can answer, what it changes and what it costs.
    """

    def __init__(self, work: TeamWork, help_model: HelpModel) -> None:
        self._work = work
        self._help = help_model
        self._requests: dict[int, _Request] = {}
        self._readers = [_Reader() for _ in work.competence]
        self._received: dict[int, list[int]] = {}  # asker -> helpers whose answer they read
        self._helping: list[int] = []

    # ------------------------------------------------------------- what members perceive

    def finished(self, ended: Iterable[TaskEnded]) -> None:
        """Take note of the tasks that ended at this tick."""
        for task in ended:
            self._readers[task.agent].finished = task.task

    def read(self, agent: int, messages: Iterable[ChannelMessage]) -> None:
        """Member ``agent`` reads messages: requests they can answer, answers."""
        reader = self._readers[agent]
        for message in messages:
            if message.sender == agent:
                continue
            request = self._requests.get(message.number)
            if request is not None:
                if message.number not in reader.unsettled and self._can_answer(agent, request):
                    reader.unsettled.append(message.number)
            elif message.reply_to is not None:
                asked = self._requests[message.reply_to]
                if asked.asker != agent:
                    reader.answered.add(message.reply_to)
                elif self._work.blockage(agent) == asked.blockage:
                    self._received.setdefault(agent, []).append(message.sender)
        reader.unsettled = sorted(
            (
                number
                for number in reader.unsettled
                if not self.settled(agent, REQUEST_READ, number)
            ),
            key=lambda number: self._requests[number].place,
        )

    # ------------------------------------------------------------- what they could say

    def raise_matter(self, agent: int, event: str) -> int | None:
        """Return a matter of ``event`` not raised yet by the member, and mark it raised."""
        reader = self._readers[agent]
        if event == TASK_FINISHED:
            matter, reader.finished = reader.finished, None
            return matter
        found: Iterable[int]
        if event == BLOCKED:
            blockage = self._work.blockage(agent)
            found = () if blockage is None else (blockage,)
        else:
            found = reader.unsettled
        for matter in found:
            if (event, matter) not in reader.raised:
                reader.raised.add((event, matter))
                return matter
        return None

    def settled(self, agent: int, event: str, matter: int) -> bool:
        """Whether there is no longer any point in the member writing about ``matter``."""
        if event == BLOCKED:
            return self._work.blockage(agent) != matter
        if event == REQUEST_READ:
            request = self._requests[matter]
            return (
                matter in self._readers[agent].answered
                or self._work.blockage(request.asker) != request.blockage
            )
        return False

    # ------------------------------------------------------------- what they do say

    def asked(self, agent: int, blockage: int, message: int, tick: int) -> None:
        """Member ``agent`` asks for help with ``message``, about their ``blockage``."""
        self._requests[message] = _Request(agent, blockage, (tick, self._work.turn(agent, tick)))
        self._work.ask(agent, tick)

    def answered(self, agent: int) -> None:
        """Member ``agent`` answers a request: it will take them some time."""
        self._helping.append(agent)

    def apply(self, tick: int) -> None:
        """Let the answers read and written at this tick change the work."""
        competence = self._work.competence
        for asker, helpers in sorted(self._received.items()):
            gap = self._work.gap(asker)
            # If several answers are read at once, the one that helps most counts.
            after, helper = min(
                (
                    self._help.gap_after_help(
                        gap, helper=competence[helper], asker=competence[asker]
                    ),
                    helper,
                )
                for helper in helpers
            )
            self._work.unblock(asker, helper=helper, gap=after, tick=tick)
        for agent in self._helping:
            self._work.spend_helping(agent, self._help.helping_hours())
        self._received.clear()
        self._helping.clear()

    def _can_answer(self, agent: int, request: _Request) -> bool:
        competence = self._work.competence
        return self._help.can_answer(helper=competence[agent], asker=competence[request.asker])
