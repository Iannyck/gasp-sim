"""How the members of a team get through their tasks, tick after tick (ODD 3 and 7.7).

What tasks are made of (durations, probabilities, choice of the next one) belongs to the
components of :mod:`gasp_sim.model.tasks`; this module keeps the state of the work of a
team and advances it (ADR-0031). It knows nothing of the team channel: what help changes is
told to it (:meth:`TeamWork.unblock`, :meth:`TeamWork.spend_helping`) by
:mod:`gasp_sim.model.requests` (ADR-0032). It knows nothing of the proxy either: the model
tells it which share of their time a member loses (:meth:`TeamWork.distract`, ADR-0034).

At each tick, in this order:

1. the members without a task take one (several free members take their turn in a random
   order, see :meth:`TeamWork._in_turn`);
2. each member is distracted, helps a colleague, works, or stays blocked for one tick. The
   time lost comes first, then the time spent helping: neither the work nor the search for a
   way out makes progress meanwhile. A lost share adds up, tick after tick, until it makes a
   whole tick: no random draw is needed. A member blocked at tick *t* makes no progress from
   *t*, so that they can ask for help at a consultation of the same tick (ADR-0007). A task
   finished at tick *t* is reported at *t*, and the member takes the next one at *t* + 1.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from gasp_sim.core.clock import TimeGrid
from gasp_sim.core.rng import RandomStreams
from gasp_sim.model.observations import TaskEnded
from gasp_sim.model.tasks import COMPLETED, FAILED, ONGOING, Task, TaskList, TaskModel

__all__ = ["TeamWork"]

#: A lost tick is counted when the shares add up to 1, give or take the rounding of their sum.
_WHOLE_TICK = 1 - 1e-9


@dataclass(slots=True)
class _Work:
    """The task of a member and how far they are, in ticks.

    ``block_at`` is the work done when the member becomes blocked (``None``: not, or no
    longer); ``solo`` the ticks they then need to find the way out alone; ``blockage`` the
    number of the blockage in the run. ``gap`` is the gap at the start; ``gap_after_help``
    the one that counts for failure once an answer has been read.
    """

    task: Task
    gap: float
    started: int
    needed: int
    block_at: int | None
    solo: int
    done: int = 0
    blocked_at: int | None = None
    blocked: int = 0
    blockage: int | None = None
    asked_at: int | None = None
    helped_at: int | None = None
    helper: int | None = None
    gap_after_help: float | None = None
    helping: int = 0
    distracted: int = 0


class TeamWork:
    """The work of a team during a run.

    Draws come from the streams ``competence`` (one value per member), ``team_tasks`` (the
    list of the team) or ``tasks`` (the list of each member), and ``task_order``.

    Parameters
    ----------
    tasks : TaskModel
        An active model of work.
    streams : RandomStreams
        Streams of the run.
    diligence : sequence of float
        Diligence of every member, in [0, 1].
    grid : TimeGrid
        Time grid of the run.
    """

    def __init__(
        self, tasks: TaskModel, streams: RandomStreams, diligence: Sequence[float], grid: TimeGrid
    ) -> None:
        self._tasks = tasks
        self._grid = grid
        self._diligence = tuple(diligence)
        members = range(len(self._diligence))
        #: Competence of every member, in [0, 1].
        self.competence = tuple(
            _unit("competence", tasks.draw_competence(streams.agent("competence", agent)))
            for agent in members
        )
        self._assignment = tasks.assignment()
        if self._assignment.shared():
            self._lists = [TaskList(tasks, streams.team("team_tasks"))] * len(members)
        else:
            self._lists = [TaskList(tasks, streams.agent("tasks", agent)) for agent in members]
        self._order_seed = int(streams.team("task_order").integers(0, 2**63, dtype=np.int64))
        self._current: list[_Work | None] = [None for _ in members]
        self._helping = [0 for _ in members]  # ticks still owed to colleagues
        self._lost_share = [0.0 for _ in members]  # share of the time lost to the proxy
        self._lost = [0.0 for _ in members]  # part of a tick lost so far, below 1
        self._blockages = 0

    def advance(self, tick: int) -> list[TaskEnded]:
        """Let every member work for one tick; return the tasks that end."""
        free = [agent for agent, work in enumerate(self._current) if work is None]
        for agent in self._in_turn(free, tick):
            self._current[agent] = self._take(agent, tick)
        ended = []
        for agent, work in enumerate(self._current):
            assert work is not None  # every member has just been given a task
            self._lost[agent] += self._lost_share[agent]
            if self._lost[agent] >= _WHOLE_TICK:
                self._lost[agent] = max(0.0, self._lost[agent] - 1)
                work.distracted += 1
                continue
            if self._helping[agent]:
                self._helping[agent] -= 1
                work.helping += 1
                continue
            if work.block_at == work.done:
                if work.blocked_at is None:
                    work.blocked_at = tick
                    work.blockage = self._blockages
                    self._blockages += 1
                work.blocked += 1
                if work.blocked >= work.solo:
                    work.block_at = None
                continue
            work.done += 1
            if work.done >= work.needed:
                probability = _unit(
                    "probability that a task fails",
                    self._tasks.failure_probability(
                        work.gap if work.gap_after_help is None else work.gap_after_help,
                        diligence=self._diligence[agent],
                    ),
                )
                failed = work.task.failure < probability
                ended.append(self._end(agent, work, tick, FAILED if failed else COMPLETED))
        return ended

    def report(self, tick: int) -> list[TaskEnded]:
        """Return the tasks still under way at the end of the run."""
        return [
            self._end(agent, work, tick, ONGOING)
            for agent, work in enumerate(self._current)
            if work is not None
        ]

    def distract(self, agent: int, share: float) -> None:
        """Make the member lose ``share`` of their time from the next tick, until told again."""
        self._lost_share[agent] = _unit("share of the time lost to the proxy", share)

    # ----------------------------------------------------------------- help

    def blockage(self, agent: int) -> int | None:
        """Return the number of the blockage that stops the member now, if any."""
        work = self._current[agent]
        return None if work is None or work.block_at is None else work.blockage

    def gap(self, agent: int) -> float:
        """Return the gap of the task under way, as it was at its start."""
        return self._blocked_work(agent).gap

    def ask(self, agent: int, tick: int) -> None:
        """Note that the blocked member asks for help at ``tick``."""
        self._blocked_work(agent).asked_at = tick

    def turn(self, agent: int, tick: int) -> int:
        """Return the rank of the member in a random order of the members at ``tick``.

        It tells which of the requests written at the same tick comes first, so that it does
        not depend on the numbers of the members.
        """
        return self._order(tick, 1).index(agent)

    def unblock(self, agent: int, *, helper: int, gap: float, tick: int) -> None:
        """End the blockage of the member, who has read the answer of ``helper``.

        Work goes on from the next tick, with the gap ``gap`` for the risk of failure.
        """
        if not math.isfinite(gap):
            raise ValueError(f"The gap after help must be a finite number, got {gap!r}.")
        work = self._blocked_work(agent)
        work.block_at = None
        work.helped_at = tick
        work.helper = helper
        work.gap_after_help = gap

    def spend_helping(self, agent: int, hours: float) -> None:
        """Take ``hours`` from the next hours of the member, who answers a colleague."""
        self._helping[agent] += self._ticks(hours, "hours of help", least=0)

    def _blocked_work(self, agent: int) -> _Work:
        work = self._current[agent]
        if work is None or self.blockage(agent) is None:
            raise ValueError(f"Member {agent} is not blocked.")
        return work

    # ----------------------------------------------------------------- tasks

    def _in_turn(self, free: Sequence[int], tick: int) -> Sequence[int]:
        """Return the members free at the same tick in a random order.

        The order depends on the seed of the run and on the tick only, not on what happened
        before, so that it is the same in the conditions of a paired comparison.
        """
        if len(free) < 2 or not self._assignment.shared():
            return free
        return [agent for agent in self._order(tick) if agent in free]

    def _order(self, *key: int) -> list[int]:
        """Return the members in a random order that depends on the seed and on ``key``."""
        rng = np.random.Generator(np.random.PCG64DXSM((self._order_seed, *key)))
        return [int(agent) for agent in rng.permutation(len(self._current))]

    def _take(self, agent: int, tick: int) -> _Work:
        """Give member ``agent`` their next task and work out its course."""
        competence = self.competence[agent]
        task = self._lists[agent].take(self._assignment, competence=competence)
        gap = task.difficulty - competence
        needed = self._ticks(self._tasks.work_hours(gap), "hours of work")
        blocks = task.blocking < _unit(
            "probability of becoming blocked", self._tasks.blocking_probability(gap)
        )
        return _Work(
            task,
            gap,
            tick,
            needed,
            block_at=int(task.position * needed) if blocks else None,
            solo=self._ticks(self._tasks.solo_hours(task.solo), "hours blocked") if blocks else 0,
        )

    def _end(self, agent: int, work: _Work, tick: int, status: str) -> TaskEnded:
        """Leave the member without a task and describe the one that ends."""
        self._current[agent] = None
        hours = self._grid.ticks_to_hours
        return TaskEnded(
            tick,
            agent,
            work.task.number,
            work.task.difficulty,
            work.gap,
            started_tick=work.started,
            status=status,
            needed_hours=hours(work.needed),
            worked_hours=hours(work.done),
            blocked_tick=work.blocked_at,
            blocked_hours=hours(work.blocked),
            asked_tick=work.asked_at,
            hours_to_request=(
                hours(work.asked_at - work.blocked_at)
                if work.asked_at is not None and work.blocked_at is not None
                else None
            ),
            helped_tick=work.helped_at,
            helper=work.helper,
            gap_after_help=work.gap_after_help,
            helping_hours=hours(work.helping),
            distracted_hours=hours(work.distracted),
        )

    def _ticks(self, hours: float, what: str, *, least: int = 1) -> int:
        """Return a duration in ticks, at least ``least``, to the nearest tick (half up)."""
        if not (math.isfinite(hours) and hours >= 0):
            raise ValueError(f"The {what} of a task must be a number >= 0, got {hours!r}.")
        return max(least, math.floor(hours * 60 / self._grid.tick_minutes + 0.5))


def _unit(name: str, value: float) -> float:
    """Return ``value`` if it is a finite number in [0, 1]; raise otherwise."""
    if not (isinstance(value, int | float) and math.isfinite(value) and 0 <= value <= 1):
        raise ValueError(f"The {name} must be a number in [0, 1], got {value!r}.")
    return float(value)
