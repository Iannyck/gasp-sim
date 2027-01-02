"""Tests of the work of a team, tick after tick (ADR-0031), without the rest of the model."""

from dataclasses import dataclass, replace

import numpy as np
import pytest

from gasp_sim.core.clock import TimeGrid
from gasp_sim.core.rng import RandomStreams
from gasp_sim.model.distributions import BetaDistribution, ConstantDistribution
from gasp_sim.model.model import STREAMS
from gasp_sim.model.observations import TaskEnded
from gasp_sim.model.tasks import (
    ByCompetence,
    CompetenceGapTasks,
    Individual,
    InOrder,
    TaskAssignment,
)
from gasp_sim.model.work import TeamWork

GRID = TimeGrid()  # 5-minute ticks: 12 per hour
LAW = BetaDistribution(0.5, 0.15)
HALF = ConstantDistribution(0.5)
#: Tasks of one hour at the level of every member: never blocked, never failed.
PLAIN = CompetenceGapTasks(HALF, HALF, base_hours=1.0, blocking=0.0, failure=0.0)


def team(tasks: CompetenceGapTasks, size: int = 2, seed: int = 1) -> TeamWork:
    return TeamWork(tasks, RandomStreams(seed=seed, specs=STREAMS), [0.5] * size, GRID)


def run(work: TeamWork, ticks: int) -> list[TaskEnded]:
    ended = [task for tick in range(ticks) for task in work.advance(tick)]
    return ended + work.report(ticks)


@dataclass(frozen=True, slots=True)
class Scripted(CompetenceGapTasks):
    """Every task blocks its member for ``solo`` hours."""

    solo: float = 0.5

    def solo_hours(self, uniform: float) -> float:
        return self.solo


def test_a_task_lasts_its_hours_and_the_next_one_follows() -> None:
    ended = run(team(PLAIN, size=1), 30)
    assert [(task.task, task.started_tick, task.tick, task.status) for task in ended] == [
        (0, 0, 11, "completed"),
        (1, 12, 23, "completed"),
        (2, 24, 30, "ongoing"),
    ]
    assert [task.worked_hours for task in ended] == [1.0, 1.0, 0.5]
    assert all(task.needed_hours == 1.0 and task.blocked_tick is None for task in ended)
    assert all(task.blocked_hours == 0 and task.gap == 0 for task in ended)


def test_a_blocked_member_makes_no_progress_until_they_find_the_way_out() -> None:
    tasks = Scripted(HALF, HALF, base_hours=1.0, blocking=1.0, failure=0.0)
    first = run(team(tasks, size=1), 40)[0]
    # One hour of work and half an hour blocked: 18 ticks, from tick 0 to tick 17.
    assert (first.started_tick, first.tick) == (0, 17)
    assert (first.worked_hours, first.blocked_hours) == (1.0, 0.5)
    assert first.blocked_tick is not None and 0 <= first.blocked_tick < 12


def test_a_member_still_blocked_at_the_end_is_reported_with_the_hours_lost() -> None:
    tasks = Scripted(HALF, HALF, base_hours=1.0, blocking=1.0, solo=100.0)
    (only,) = run(team(tasks, size=1), 48)
    assert only.status == "ongoing" and only.blocked_tick is not None
    assert only.worked_hours == GRID.ticks_to_hours(only.blocked_tick)
    assert only.worked_hours + only.blocked_hours == pytest.approx(4.0)


def test_every_hour_is_worked_or_blocked() -> None:
    ended = run(team(CompetenceGapTasks(LAW, LAW), size=8), 960)
    for agent in range(8):
        mine = [task for task in ended if task.agent == agent]
        hours = sum(task.worked_hours + task.blocked_hours for task in mine)
        assert hours == pytest.approx(80.0)
        assert [task.status for task in mine].count("ongoing") <= 1


def test_tasks_fail_as_often_as_their_probability() -> None:
    tasks = replace(PLAIN, failure=0.3)
    ended = [task for task in run(team(tasks, size=10), 12 * 300) if task.status != "ongoing"]
    assert len(ended) == 3000
    failed = sum(task.status == "failed" for task in ended) / len(ended)
    assert failed == pytest.approx(0.3, abs=0.03)


def test_diligence_changes_who_fails_only() -> None:
    def failures(diligence: float) -> list[TaskEnded]:
        tasks = CompetenceGapTasks(LAW, LAW, failure=0.3, diligence_weight=3.0)
        streams = RandomStreams(seed=3, specs=STREAMS)
        return run(TeamWork(tasks, streams, [diligence] * 8, GRID), 960)

    careless, careful = failures(0.1), failures(0.9)
    same = [replace(task, status="") for task in careless]
    assert same == [replace(task, status="") for task in careful]
    count = [[task.status for task in tasks].count("failed") for tasks in (careless, careful)]
    assert count[0] > count[1]


# --------------------------------------------------------------------------- whose tasks


def numbers(assignment: TaskAssignment, seed: int = 1) -> list[tuple[int, int]]:
    tasks = CompetenceGapTasks(LAW, LAW, assignment)
    return [(task.agent, task.task) for task in run(team(tasks, size=4, seed=seed), 960)]


@pytest.mark.parametrize("assignment", [InOrder(), ByCompetence()])
def test_a_task_of_the_team_is_taken_once(assignment: TaskAssignment) -> None:
    taken = [task for _, task in numbers(assignment)]
    assert len(set(taken)) == len(taken)
    if assignment == InOrder():
        assert sorted(taken) == list(range(len(taken)))


def test_individual_gives_each_member_their_own_numbering() -> None:
    found = numbers(Individual())
    for agent in range(4):
        mine = [task for member, task in found if member == agent]
        assert mine == list(range(len(mine)))


def test_members_free_together_take_their_turn_in_a_random_order() -> None:
    # Everybody is free at tick 0: the first task does not always go to member 0.
    firsts = {
        next(agent for agent, task in numbers(InOrder(), seed) if task == 0) for seed in range(30)
    }
    assert firsts == {0, 1, 2, 3}


def test_the_order_depends_on_the_tick_and_not_on_what_happened_before() -> None:
    one, other = team(PLAIN, size=6), team(PLAIN, size=6)
    other._in_turn(range(6), 3)
    other._in_turn([1, 4], 7)
    assert one._in_turn(range(6), 24) == other._in_turn(range(6), 24)
    everyone = one._in_turn(range(6), 24)
    assert one._in_turn([0, 2, 5], 24) == [agent for agent in everyone if agent in (0, 2, 5)]


def test_by_competence_gives_fewer_tasks_out_of_reach() -> None:
    def mean_gap(assignment: TaskAssignment) -> float:
        gaps = [
            max(0.0, task.gap)
            for seed in range(10)
            for task in run(team(CompetenceGapTasks(LAW, LAW, assignment), 8, seed), 960)
        ]
        return float(np.mean(gaps))

    assert mean_gap(ByCompetence()) < mean_gap(InOrder())


# --------------------------------------------------------------------------- errors


@dataclass(frozen=True, slots=True)
class Wrong(CompetenceGapTasks):
    """A model of work that gives an impossible duration."""

    def work_hours(self, gap: float) -> float:
        return float("nan")


def test_impossible_values_of_a_component_are_errors() -> None:
    with pytest.raises(ValueError, match="hours of work of a task"):
        run(team(Wrong(LAW, LAW)), 1)
    with pytest.raises(ValueError, match="competence must be a number in"):
        team(CompetenceGapTasks(ConstantDistribution(2.0), LAW))
    with pytest.raises(ValueError, match="becoming blocked must be a number in"):
        run(team(CompetenceGapTasks(HALF, HALF, blocking=1.0 + 1e-9)), 1)


# --------------------------------------------------------------------------- distraction


@pytest.mark.parametrize("share", [0.05, 0.1, 0.25, 1 / 3, 0.5])
def test_a_lost_share_adds_up_to_whole_ticks(share: float) -> None:
    work = team(PLAIN, size=2)
    work.distract(0, share)
    ended = run(work, 960)
    lost = [sum(task.distracted_hours for task in ended if task.agent == agent) for agent in (0, 1)]
    assert lost == [pytest.approx(GRID.ticks_to_hours(int(960 * share + 1e-6))), 0.0]
    worked = [sum(task.worked_hours for task in ended if task.agent == agent) for agent in (0, 1)]
    assert worked[0] == pytest.approx(80 - lost[0]) and worked[1] == pytest.approx(80)


def test_a_member_who_loses_all_their_time_does_nothing_until_it_ends() -> None:
    work = team(PLAIN, size=1)
    work.distract(0, 1.0)
    assert [work.advance(tick) for tick in range(10)] == [[]] * 10
    work.distract(0, 0.0)
    (first, *_) = [task for tick in range(10, 30) for task in work.advance(tick)]
    # One hour of work, after ten ticks lost.
    assert (first.tick, first.worked_hours) == (21, 1.0)
    assert first.distracted_hours == pytest.approx(10 / 12)


def test_distraction_also_slows_the_help_and_the_search_for_a_way_out() -> None:
    tasks = Scripted(HALF, HALF, base_hours=1.0, blocking=1.0, failure=0.0)
    quiet, distracted = team(tasks, size=1), team(tasks, size=1)
    distracted.distract(0, 0.5)
    for work in (quiet, distracted):
        work.spend_helping(0, 0.5)
    before, after = run(quiet, 100)[0], run(distracted, 100)[0]
    assert before.helping_hours == after.helping_hours == 0.5
    assert before.blocked_hours == after.blocked_hours == 0.5
    assert before.worked_hours == after.worked_hours == 1.0
    # Two hours without the dog; one tick in two is lost with it.
    assert (before.tick, before.distracted_hours) == (23, 0.0)
    assert (after.tick, after.distracted_hours) == (46, pytest.approx(23 / 12))


@pytest.mark.parametrize("share", [-0.1, 1.5, float("nan")])
def test_a_lost_share_out_of_range_is_an_error(share: float) -> None:
    with pytest.raises(ValueError, match="share of the time lost to the proxy"):
        team(PLAIN).distract(0, share)
