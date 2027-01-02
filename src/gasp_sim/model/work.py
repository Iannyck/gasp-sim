"""How the members of a team get through their tasks, tick after tick (ODD 3 and 7.7).

What tasks are made of (durations, probabilities, choice of the next one) belongs to the
components of :mod:`gasp_sim.model.tasks`; this module keeps the state of the work of a
team and advances it. It knows nothing of the team channel: work does not change what
members say yet (ADR-0031).

At each tick, in this order:

1. the members without a task take one (several free members take their turn in a random
   order, see :meth:`TeamWork._in_turn`);
2. each member works for one tick, or stays blocked for one tick. A member blocked at tick
   *t* makes no progress from *t*, so that they can ask for help at a consultation of the
   same tick (ADR-0007). A task finished at tick *t* is reported at *t*, and the member
   takes the next one at *t* + 1.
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


@dataclass(slots=True)
class _Work:
    """The task of a member and how far they are, in ticks.

    ``block_at`` is the work done when the member becomes blocked (``None``: not, or no
    longer); ``solo`` the ticks they then need to find the way out alone.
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

    def advance(self, tick: int) -> list[TaskEnded]:
        """Let every member work for one tick; return the tasks that end."""
        free = [agent for agent, work in enumerate(self._current) if work is None]
        for agent in self._in_turn(free, tick):
            self._current[agent] = self._take(agent, tick)
        ended = []
        for agent, work in enumerate(self._current):
            assert work is not None  # every member has just been given a task
            if work.block_at == work.done:
                if work.blocked_at is None:
                    work.blocked_at = tick
                work.blocked += 1
                if work.blocked >= work.solo:
                    work.block_at = None
                continue
            work.done += 1
            if work.done >= work.needed:
                probability = _unit(
                    "probability that a task fails",
                    self._tasks.failure_probability(work.gap, diligence=self._diligence[agent]),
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

    def _in_turn(self, free: Sequence[int], tick: int) -> Sequence[int]:
        """Return the members free at the same tick in a random order.

        The order depends on the seed of the run and on the tick only, not on what happened
        before, so that it is the same in the conditions of a paired comparison.
        """
        if len(free) < 2 or not self._assignment.shared():
            return free
        rng = np.random.Generator(np.random.PCG64DXSM((self._order_seed, tick)))
        return [int(agent) for agent in rng.permutation(len(self._current)) if agent in free]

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
        )

    def _ticks(self, hours: float, what: str) -> int:
        """Return a duration in ticks, at least one, to the nearest tick (half up)."""
        if not (math.isfinite(hours) and hours >= 0):
            raise ValueError(f"The {what} of a task must be a number >= 0, got {hours!r}.")
        return max(1, math.floor(hours * 60 / self._grid.tick_minutes + 0.5))


def _unit(name: str, value: float) -> float:
    """Return ``value`` if it is a finite number in [0, 1]; raise otherwise."""
    if not (isinstance(value, int | float) and math.isfinite(value) and 0 <= value <= 1):
        raise ValueError(f"The {name} must be a number in [0, 1], got {value!r}.")
    return float(value)
