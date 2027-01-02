"""Simulated work: tasks, competence, blocking and failure (``task_model``, ODD 2.3, 7.7).

The article has no tasks: everything here is a modelling assumption of this project
(ADR-0031). The module is switched off by default (``none``).

Each member works on one task at a time. What matters is the **gap** between the difficulty
of the task and the competence of the member, both in [0, 1]: positive when the task is too
hard for them. With the component ``competence_gap``:

- a task takes ``base_hours`` of work, multiplied by ``1 + slowdown * gap`` when the gap is
  unfavourable (positive);
- the member may become **blocked** once, at a point of the task drawn at random: the odds
  are those of ``blocking_probability`` (a task at the level of the member), multiplied by
  ``exp(blocking_gap_weight * gap)``;
- a blocked member makes no progress. Alone, they find the way out after a time drawn from
  an exponential law of mean ``solo_hours``;
- at the end, the task **fails** or is completed: the odds of failing are those of
  ``failure_probability``, multiplied by ``exp(failure_gap_weight * gap)`` and by
  ``exp(-diligence_weight * (diligence - 0.5))``. A failed task is not done again;
- an answer to a request for help ends the blockage earlier and lowers the risk of failure
  (``help``, :mod:`gasp_sim.model.helping`), if the message types of the run let blocked
  members ask (preset ``work``, ADR-0032).

Working on odds keeps every probability in [0, 1]; a probability of 0 or 1 stays what it is,
which switches blocking or failure off.

Which task comes next
---------------------
Extension point ``task_assignment``:

- ``in_order`` (default): one endless list for the team; a free member takes the next task;
- ``by_competence``: the same list; among the next ``tasks_considered`` tasks, a free member
  takes the hardest one within their competence, or the easiest if all are too hard;
- ``individual``: an endless list for each member. Members keep the same tasks in every
  condition, which makes the comparison of one member between conditions more precise.

Draws
-----
A list gives one seed per task, in order; the draws of a task (its difficulty and four
uniform draws: whether and where it blocks, how long alone, whether it fails) come from its
own generator. Task number *k* of a list is therefore the same in every condition of a
paired comparison, whoever takes it and whenever.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Annotated, Any, Protocol, runtime_checkable

import numpy as np
from pydantic import Field

from gasp_sim.config.base import ComponentParameters, Hours, Slot
from gasp_sim.model.distributions import DISTRIBUTION, Distribution
from gasp_sim.model.helping import HELP_MODEL, HelpModel, MoreCompetentHelp
from gasp_sim.registry import Component, ExtensionPoint, Registry

__all__ = [
    "COMPLETED",
    "FAILED",
    "ONGOING",
    "TASK_ASSIGNMENT",
    "TASK_MODEL",
    "ByCompetence",
    "ByCompetenceParameters",
    "CompetenceGapParameters",
    "CompetenceGapTasks",
    "InOrder",
    "InOrderParameters",
    "Individual",
    "IndividualParameters",
    "NoTasks",
    "NoTasksParameters",
    "Task",
    "TaskAssignment",
    "TaskList",
    "TaskModel",
    "register_task_components",
]

#: How a task ends (codes of the ``status`` column of the ``tasks`` table).
COMPLETED = "completed"
FAILED = "failed"
#: The member was still working on it at the end of the run.
ONGOING = "ongoing"


@dataclass(frozen=True, slots=True)
class Task:
    """A task of a list, with its draws.

    Attributes
    ----------
    number : int
        Number of the task in its list, from 0.
    difficulty : float
        Difficulty, in [0, 1].
    blocking, position, solo, failure : float
        Uniform draws in [0, 1): whether the member becomes blocked, at which point of the
        work, how long they stay so alone, and whether the task fails.
    """

    number: int
    difficulty: float
    blocking: float
    position: float
    solo: float
    failure: float


@runtime_checkable
class TaskAssignment(Protocol):
    """Which task a free member takes next (``task_assignment``)."""

    def shared(self) -> bool:
        """Whether the team has one list of tasks, or each member their own."""

    def considered(self) -> int:
        """Return how many of the next tasks of the list a member looks at."""

    def choose(self, difficulties: Sequence[float], *, competence: float) -> int:
        """Return the position of the task taken among those considered.

        Parameters
        ----------
        difficulties : sequence of float
            Difficulties of the next tasks, in the order of the list.
        competence : float
            Competence of the member.
        """


@runtime_checkable
class TaskModel(Protocol):
    """What tasks are made of and how a member gets through them (``task_model``)."""

    def active(self) -> bool:
        """Whether members have tasks at all; if not, nothing else is called."""

    def assignment(self) -> TaskAssignment:
        """Return the rule that gives the next task of a free member."""

    def draw_competence(self, rng: np.random.Generator) -> float:
        """Draw the competence of a member, in [0, 1]."""

    def draw_difficulty(self, rng: np.random.Generator) -> float:
        """Draw the difficulty of a task, in [0, 1]."""

    def work_hours(self, gap: float) -> float:
        """Return the hours of work a task needs; ``gap`` is difficulty minus competence."""

    def blocking_probability(self, gap: float) -> float:
        """Return the probability that the member becomes blocked during the task."""

    def solo_hours(self, uniform: float) -> float:
        """Return how long a blocked member needs to find the way out alone.

        ``uniform`` is a draw in [0, 1).
        """

    def failure_probability(self, gap: float, *, diligence: float) -> float:
        """Return the probability that the task fails at its end."""

    def help_model(self) -> HelpModel:
        """Return who can answer a request for help, and what it changes."""


#: Extension point of the rules that give the next task.
TASK_ASSIGNMENT: ExtensionPoint[TaskAssignment] = ExtensionPoint(
    "task_assignment",
    TaskAssignment,
    summary="Which task a free member takes next.",
)

#: Extension point of the models of work.
TASK_MODEL: ExtensionPoint[TaskModel] = ExtensionPoint(
    "task_model",
    TaskModel,
    summary="Simulated work of the members: tasks, blocking and failure.",
)


class TaskList:
    """An endless list of tasks, drawn in order as they are needed.

    Parameters
    ----------
    tasks : TaskModel
        Gives the difficulty of each task.
    rng : numpy.random.Generator
        Stream of the list: one seed per task, in order.
    """

    def __init__(self, tasks: TaskModel, rng: np.random.Generator) -> None:
        self._tasks = tasks
        self._rng = rng
        self._drawn = 0
        self._waiting: list[Task] = []

    def take(self, assignment: TaskAssignment, *, competence: float) -> Task:
        """Remove and return the task that a member of ``competence`` takes next."""
        considered = assignment.considered()
        if considered < 1:
            raise ValueError(f"The task assignment looks at {considered} tasks, expected >= 1.")
        while len(self._waiting) < considered:
            self._waiting.append(self._draw())
        difficulties = [task.difficulty for task in self._waiting[:considered]]
        position = assignment.choose(difficulties, competence=competence)
        if not 0 <= position < considered:
            raise ValueError(
                f"The task assignment chose position {position!r} among {considered} tasks."
            )
        return self._waiting.pop(position)

    def _draw(self) -> Task:
        seed = int(self._rng.integers(0, 2**63, dtype=np.int64))
        rng = np.random.Generator(np.random.PCG64DXSM(seed))
        # The uniform draws first: a law of difficulty may use any number of draws.
        blocking, position, solo, failure = (float(value) for value in rng.random(4))
        difficulty = self._tasks.draw_difficulty(rng)
        if not (math.isfinite(difficulty) and 0 <= difficulty <= 1):
            raise ValueError(f"The difficulty of a task must be in [0, 1], got {difficulty!r}.")
        task = Task(self._drawn, difficulty, blocking, position, solo, failure)
        self._drawn += 1
        return task


# --------------------------------------------------------------------------- assignment


class InOrderParameters(ComponentParameters):
    """One list for the team; a free member takes the next task."""


class ByCompetenceParameters(ComponentParameters):
    """One list for the team; a free member takes the next task that suits them best."""

    tasks_considered: int = Field(
        default=8,
        ge=1,
        description=(
            "Number of the next tasks the member looks at: they take the hardest one within "
            "their competence, or the easiest if all are too hard for them (1: the next "
            "task, as with 'in_order')."
        ),
    )


class IndividualParameters(ComponentParameters):
    """A list for each member, who gets the same tasks in every condition."""


@dataclass(frozen=True, slots=True)
class InOrder:
    """The next task of the list of the team."""

    def shared(self) -> bool:
        """Return true."""
        return True

    def considered(self) -> int:
        """Return 1."""
        return 1

    def choose(self, difficulties: Sequence[float], *, competence: float) -> int:
        """Return 0: the next task."""
        return 0


@dataclass(frozen=True, slots=True)
class ByCompetence:
    """The hardest of the next tasks within the competence of the member, or the easiest."""

    tasks_considered: int = 8

    def shared(self) -> bool:
        """Return true."""
        return True

    def considered(self) -> int:
        """Return the number of tasks looked at."""
        return self.tasks_considered

    def choose(self, difficulties: Sequence[float], *, competence: float) -> int:
        """Return the position of the task; the first one of the list if several are equal."""
        positions = range(len(difficulties))
        suitable = [position for position in positions if difficulties[position] <= competence]
        if suitable:
            return max(suitable, key=lambda position: difficulties[position])
        return min(positions, key=lambda position: difficulties[position])


@dataclass(frozen=True, slots=True)
class Individual:
    """The next task of the member's own list."""

    def shared(self) -> bool:
        """Return false."""
        return False

    def considered(self) -> int:
        """Return 1."""
        return 1

    def choose(self, difficulties: Sequence[float], *, competence: float) -> int:
        """Return 0: the next task."""
        return 0


# --------------------------------------------------------------------------- task models


class NoTasksParameters(ComponentParameters):
    """Members have no tasks (default)."""


class CompetenceGapParameters(ComponentParameters):
    """Tasks whose course depends on the gap between their difficulty and one's competence."""

    competence: Annotated[ComponentParameters, Slot(DISTRIBUTION, default="beta")] = Field(
        description="Distribution of the competence of the members."
    )
    difficulty: Annotated[ComponentParameters, Slot(DISTRIBUTION, default="beta")] = Field(
        description="Distribution of the difficulty of the tasks."
    )
    assignment: Annotated[ComponentParameters, Slot(TASK_ASSIGNMENT, default="in_order")] = Field(
        description="Which task a free member takes next."
    )
    base_hours: Annotated[Hours, Field(gt=0)] = Field(
        default=4.0,
        description="Working hours of a task that is not too hard for the member.",
    )
    slowdown: float = Field(
        default=1.0,
        ge=0,
        description=(
            "How much a task too hard for the member takes longer: its hours are multiplied "
            "by 1 + slowdown x (difficulty - competence)."
        ),
    )
    blocking_probability: float = Field(
        default=0.27,
        ge=0,
        le=1,
        description=(
            "Probability of becoming blocked during a task at the level of the member "
            "(difficulty equal to competence); 0: never blocked."
        ),
    )
    blocking_gap_weight: float = Field(
        default=6.0,
        ge=0,
        description=(
            "How much the gap between difficulty and competence counts for blocking: the "
            "odds are multiplied by exp(weight x gap)."
        ),
    )
    solo_hours: float = Field(
        default=4.0,
        gt=0,
        description=(
            "Mean working hours a blocked member needs to find the way out alone (exponential law)."
        ),
    )
    failure_probability: float = Field(
        default=0.05,
        ge=0,
        le=1,
        description=(
            "Probability that a task at the level of a member of average diligence fails; "
            "0: no failure."
        ),
    )
    failure_gap_weight: float = Field(
        default=4.0,
        ge=0,
        description=(
            "How much the gap between difficulty and competence counts for failure: the odds "
            "are multiplied by exp(weight x gap)."
        ),
    )
    diligence_weight: float = Field(
        default=1.0,
        ge=0,
        description=(
            "How much diligence protects from failure: the odds are divided by "
            "exp(weight x (diligence - 0.5))."
        ),
    )
    help: Annotated[ComponentParameters, Slot(HELP_MODEL, default="more_competent")] = Field(
        description=(
            "Help between members: who can answer, what it changes and what it costs. No "
            "effect unless a message type asks for help (source 'blocked', preset 'work')."
        )
    )


@dataclass(frozen=True, slots=True)
class NoTasks:
    """No tasks: the members only communicate."""

    def active(self) -> bool:
        """Return false."""
        return False

    def assignment(self) -> TaskAssignment:
        """Return the default rule; never used."""
        return InOrder()

    def draw_competence(self, rng: np.random.Generator) -> float:
        """Return 0.5 without drawing; never used."""
        return 0.5

    def draw_difficulty(self, rng: np.random.Generator) -> float:
        """Return 0.5 without drawing; never used."""
        return 0.5

    def work_hours(self, gap: float) -> float:
        """Return 0; never used."""
        return 0.0

    def blocking_probability(self, gap: float) -> float:
        """Return 0; never used."""
        return 0.0

    def solo_hours(self, uniform: float) -> float:
        """Return 0; never used."""
        return 0.0

    def failure_probability(self, gap: float, *, diligence: float) -> float:
        """Return 0; never used."""
        return 0.0

    def help_model(self) -> HelpModel:
        """Return the default model; never used."""
        return MoreCompetentHelp()


@dataclass(frozen=True, slots=True)
class CompetenceGapTasks:
    """Tasks whose duration, blocking and failure depend on the gap (module docstring)."""

    competence: Distribution
    difficulty: Distribution
    rule: TaskAssignment = field(default_factory=InOrder)
    base_hours: float = 4.0
    slowdown: float = 1.0
    blocking: float = 0.27
    blocking_gap_weight: float = 6.0
    mean_solo_hours: float = 4.0
    failure: float = 0.05
    failure_gap_weight: float = 4.0
    diligence_weight: float = 1.0
    helping: HelpModel = field(default_factory=MoreCompetentHelp)

    def active(self) -> bool:
        """Return true."""
        return True

    def assignment(self) -> TaskAssignment:
        """Return the rule that gives the next task."""
        return self.rule

    def draw_competence(self, rng: np.random.Generator) -> float:
        """Draw the competence of a member."""
        return self.competence.draw(rng)

    def draw_difficulty(self, rng: np.random.Generator) -> float:
        """Draw the difficulty of a task."""
        return self.difficulty.draw(rng)

    def work_hours(self, gap: float) -> float:
        """Return ``base_hours * (1 + slowdown * max(0, gap))``."""
        return self.base_hours * (1 + self.slowdown * max(0.0, gap))

    def blocking_probability(self, gap: float) -> float:
        """Return the probability of becoming blocked during the task."""
        return _shifted(self.blocking, self.blocking_gap_weight * gap)

    def solo_hours(self, uniform: float) -> float:
        """Return a draw of the exponential law of mean ``mean_solo_hours``."""
        return -math.log1p(-uniform) * self.mean_solo_hours

    def failure_probability(self, gap: float, *, diligence: float) -> float:
        """Return the probability that the task fails at its end."""
        return _shifted(
            self.failure,
            self.failure_gap_weight * gap - self.diligence_weight * (diligence - 0.5),
        )

    def help_model(self) -> HelpModel:
        """Return the model of help."""
        return self.helping


def _shifted(probability: float, log_odds: float) -> float:
    """Return ``probability`` with its log-odds moved by ``log_odds``; 0 and 1 stay.

    Examples
    --------
    >>> _shifted(0.5, 0.0)
    0.5
    >>> _shifted(0.0, 10.0)
    0.0
    """
    if probability in (0.0, 1.0):
        return probability
    return 1 / (1 + (1 - probability) / probability * math.exp(-log_odds))


def _none(parameters: NoTasksParameters) -> NoTasks:
    return NoTasks()


def _competence_gap(
    parameters: CompetenceGapParameters, components: Mapping[str, Any]
) -> CompetenceGapTasks:
    return CompetenceGapTasks(
        components["competence"],
        components["difficulty"],
        components["assignment"],
        parameters.base_hours,
        parameters.slowdown,
        parameters.blocking_probability,
        parameters.blocking_gap_weight,
        parameters.solo_hours,
        parameters.failure_probability,
        parameters.failure_gap_weight,
        parameters.diligence_weight,
        components["help"],
    )


def _in_order(parameters: InOrderParameters) -> InOrder:
    return InOrder()


def _by_competence(parameters: ByCompetenceParameters) -> ByCompetence:
    return ByCompetence(parameters.tasks_considered)


def _individual(parameters: IndividualParameters) -> Individual:
    return Individual()


def register_task_components(registry: Registry) -> None:
    """Add the extension points of work and their built-in components to ``registry``.

    The distributions and the models of help must be registered first.
    """
    registry.add_extension_point(TASK_ASSIGNMENT)
    registry.register(TASK_ASSIGNMENT, Component("in_order", InOrderParameters, _in_order))
    registry.register(
        TASK_ASSIGNMENT, Component("by_competence", ByCompetenceParameters, _by_competence)
    )
    registry.register(TASK_ASSIGNMENT, Component("individual", IndividualParameters, _individual))
    registry.add_extension_point(TASK_MODEL)
    registry.register(TASK_MODEL, Component("none", NoTasksParameters, _none))
    registry.register(
        TASK_MODEL, Component("competence_gap", CompetenceGapParameters, _competence_gap)
    )
