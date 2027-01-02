"""Tests of the components of work: durations, probabilities, next task (ADR-0031)."""

import math
from collections.abc import Sequence

import numpy as np
import pytest

from gasp_sim.api import GASP, ConfigError, parse_config
from gasp_sim.model.config import GaspConfig, default_registry
from gasp_sim.model.distributions import BetaDistribution, ConstantDistribution
from gasp_sim.model.tasks import (
    TASK_MODEL,
    ByCompetence,
    CompetenceGapTasks,
    Individual,
    InOrder,
    NoTasks,
    Task,
    TaskAssignment,
    TaskList,
    TaskModel,
)

LAW = BetaDistribution(0.5, 0.15)
TASKS = CompetenceGapTasks(LAW, LAW)


def rng(seed: int = 7) -> np.random.Generator:
    return np.random.default_rng(seed)


def take(tasks: TaskModel, assignment: TaskAssignment, competences: Sequence[float]) -> list[Task]:
    listed = TaskList(tasks, rng())
    return [listed.take(assignment, competence=competence) for competence in competences]


def test_protocols_are_satisfied() -> None:
    assert isinstance(TASKS, TaskModel) and isinstance(NoTasks(), TaskModel)
    for rule in (InOrder(), ByCompetence(), Individual()):
        assert isinstance(rule, TaskAssignment)
    assert TASKS.active() and not NoTasks().active()


def test_no_tasks_never_draws() -> None:
    stream = rng()
    none = NoTasks()
    assert (none.draw_competence(stream), none.draw_difficulty(stream)) == (0.5, 0.5)
    assert stream.bit_generator.state == rng().bit_generator.state
    assert none.work_hours(0.3) == none.blocking_probability(0.3) == none.solo_hours(0.5) == 0
    assert none.failure_probability(0.3, diligence=0.5) == 0
    assert none.assignment().shared()


# --------------------------------------------------------------------------- the gap


def test_only_an_unfavourable_gap_makes_a_task_longer() -> None:
    assert TASKS.work_hours(0.25) == 5.0
    assert TASKS.work_hours(0.0) == TASKS.work_hours(-0.4) == 4.0
    assert CompetenceGapTasks(LAW, LAW, slowdown=0.0).work_hours(0.9) == 4.0


def test_the_probabilities_are_those_of_the_documentation() -> None:
    assert TASKS.blocking_probability(0.0) == pytest.approx(0.27)
    assert TASKS.blocking_probability(0.3) == pytest.approx(0.69, abs=0.005)
    assert TASKS.blocking_probability(-0.3) == pytest.approx(0.06, abs=0.005)
    assert TASKS.failure_probability(0.0, diligence=0.5) == pytest.approx(0.05)
    assert TASKS.failure_probability(0.3, diligence=0.5) == pytest.approx(0.15, abs=0.005)


def test_diligence_divides_the_odds_of_failure() -> None:
    def odds(diligence: float) -> float:
        probability = TASKS.failure_probability(0.1, diligence=diligence)
        return probability / (1 - probability)

    assert odds(0.0) / odds(1.0) == pytest.approx(math.e)
    without = CompetenceGapTasks(LAW, LAW, diligence_weight=0.0)
    assert without.failure_probability(0.1, diligence=0.0) == without.failure_probability(
        0.1, diligence=1.0
    )


@pytest.mark.parametrize("sure", [0.0, 1.0])
def test_a_probability_of_0_or_1_does_not_depend_on_the_gap(sure: float) -> None:
    tasks = CompetenceGapTasks(LAW, LAW, blocking=sure, failure=sure)
    for gap in (-1.0, 0.0, 1.0):
        assert tasks.blocking_probability(gap) == sure
        assert tasks.failure_probability(gap, diligence=0.9) == sure


def test_the_time_to_find_the_way_out_alone_is_exponential() -> None:
    assert TASKS.solo_hours(0.0) == 0.0
    assert TASKS.solo_hours(0.5) == pytest.approx(4 * math.log(2))
    draws = [TASKS.solo_hours(float(value)) for value in rng().random(20_000)]
    assert np.mean(draws) == pytest.approx(4.0, abs=0.1)


# --------------------------------------------------------------------------- lists


def test_task_number_k_is_the_same_whoever_takes_it() -> None:
    first = take(TASKS, InOrder(), [0.2] * 6)
    second = take(TASKS, InOrder(), [0.9, 0.1, 0.5, 0.3, 0.8, 0.4])
    assert first == second
    assert [task.number for task in first] == list(range(6))
    # By competence, the tasks are taken in another order, but they are the same tasks.
    chosen = take(TASKS, ByCompetence(3), [0.2, 0.9, 0.5])
    same = {task.number: task for task in take(TASKS, InOrder(), [0.5] * 12)}
    assert all(same[task.number] == task for task in chosen)


def test_the_law_of_difficulty_does_not_change_the_other_draws() -> None:
    constant = CompetenceGapTasks(LAW, ConstantDistribution(0.4))
    for one, other in zip(
        take(TASKS, InOrder(), [0.5] * 5), take(constant, InOrder(), [0.5] * 5), strict=True
    ):
        assert other.difficulty == 0.4
        assert (one.blocking, one.position, one.solo, one.failure) == (
            other.blocking,
            other.position,
            other.solo,
            other.failure,
        )


def test_by_competence_takes_the_hardest_task_within_reach_or_the_easiest() -> None:
    rule = ByCompetence(4)
    assert rule.choose([0.7, 0.3, 0.5, 0.6], competence=0.55) == 2
    assert rule.choose([0.7, 0.3, 0.5, 0.6], competence=0.6) == 3
    assert rule.choose([0.7, 0.3, 0.5, 0.6], competence=0.1) == 1
    assert rule.choose([0.4, 0.4, 0.4, 0.4], competence=0.5) == 0
    assert rule.considered() == 4 and rule.shared()
    assert take(TASKS, ByCompetence(1), [0.5] * 5) == take(TASKS, InOrder(), [0.5] * 5)


def test_individual_has_one_list_per_member() -> None:
    assert not Individual().shared()
    assert Individual().considered() == 1
    assert Individual().choose([0.5], competence=0.5) == 0


class _Wrong(InOrder):
    """An assignment that breaks its contract."""

    def __init__(self, considered: int, position: int) -> None:
        object.__setattr__(self, "wrong", (considered, position))

    __slots__ = ("wrong",)

    def considered(self) -> int:
        return int(self.wrong[0])

    def choose(self, difficulties: Sequence[float], *, competence: float) -> int:
        return int(self.wrong[1])


@pytest.mark.parametrize(
    ("considered", "position", "message"),
    [(0, 0, "looks at 0 tasks"), (2, 2, "chose position 2 among 2"), (2, -1, "chose position -1")],
)
def test_an_assignment_that_breaks_its_contract_is_an_error(
    considered: int, position: int, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        take(TASKS, _Wrong(considered, position), [0.5])


def test_a_difficulty_out_of_range_is_an_error() -> None:
    with pytest.raises(ValueError, match=r"difficulty of a task must be in \[0, 1\]"):
        take(CompetenceGapTasks(LAW, ConstantDistribution(1.5)), InOrder(), [0.5])


# --------------------------------------------------------------------------- configuration


def built(text: str) -> TaskModel:
    loaded = parse_config(f"seed: 1\ndays: 1\n{text}", GaspConfig, default_registry())
    return loaded.registry.create(TASK_MODEL, loaded.config.tasks)


def test_tasks_are_off_by_default_and_built_from_their_configuration() -> None:
    assert built("") == NoTasks()
    assert built("preset: article\n") == NoTasks()
    assert built("tasks: competence_gap\n") == TASKS
    assert built(
        "tasks: {type: competence_gap, competence: {type: constant, value: 0.7}, "
        "assignment: {type: by_competence, tasks_considered: 3}, base_hours: 2.0, "
        "slowdown: 0.5, blocking_probability: 0.1, blocking_gap_weight: 1.0, solo_hours: 3.0, "
        "failure_probability: 0.2, failure_gap_weight: 2.0, diligence_weight: 3.0}\n"
    ) == CompetenceGapTasks(
        ConstantDistribution(0.7), LAW, ByCompetence(3), 2.0, 0.5, 0.1, 1.0, 3.0, 0.2, 2.0, 3.0
    )
    assert built("tasks: {type: competence_gap, assignment: individual}\n") == CompetenceGapTasks(
        LAW, LAW, Individual()
    )


@pytest.mark.parametrize(
    "setting",
    ["base_hours: 0", "solo_hours: 0", "blocking_probability: 1.2", "slowdown: -1", "speed: 2"],
)
def test_invalid_settings_are_refused(setting: str) -> None:
    with pytest.raises(ConfigError, match="tasks"):
        GASP.parse(f"seed: 1\ndays: 1\ntasks: {{type: competence_gap, {setting}}}\n")
