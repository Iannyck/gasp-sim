"""Tests of the help between members, and of what work gives them to say (ADR-0032)."""

from dataclasses import dataclass

import pytest

from gasp_sim.core.clock import TimeGrid
from gasp_sim.core.rng import RandomStreams
from gasp_sim.model.config import default_registry
from gasp_sim.model.distributions import ConstantDistribution
from gasp_sim.model.helping import HELP_MODEL, HelpModel, MoreCompetentHelp, MoreCompetentParameters
from gasp_sim.model.intentions import BLOCKED, REQUEST_READ, TASK_FINISHED
from gasp_sim.model.model import STREAMS
from gasp_sim.model.observations import TaskEnded
from gasp_sim.model.requests import ChannelMessage, TeamRequests
from gasp_sim.model.tasks import CompetenceGapTasks, Individual
from gasp_sim.model.work import TeamWork

GRID = TimeGrid()  # 5-minute ticks: 12 per hour
HALF = ConstantDistribution(0.5)


@dataclass(frozen=True, slots=True)
class Blocking(CompetenceGapTasks):
    """Every task blocks its member at once, for 100 hours."""

    def solo_hours(self, uniform: float) -> float:
        return 100.0


@dataclass(slots=True)
class Ladder:
    """Competences 0.2, 0.4, 0.6, 0.8: member 3 is the most competent."""

    drawn: int = 0

    def draw(self, rng: object) -> float:
        self.drawn += 1
        return 0.2 * self.drawn


def team(*, solo: float | None = None, hours: float = 0.25) -> tuple[TeamWork, TeamRequests]:
    """Four members of increasing competence, all blocked within their first hour."""
    kind = Blocking if solo is None else CompetenceGapTasks
    tasks = kind(
        Ladder(),
        HALF,
        Individual(),
        base_hours=1.0,
        slowdown=0.0,
        blocking=1.0,
        failure=0.0,
        mean_solo_hours=solo or 1.0,
        helping=MoreCompetentHelp(0.5, hours),
    )
    work = TeamWork(tasks, RandomStreams(seed=1, specs=STREAMS), [0.5] * 4, GRID)
    requests = TeamRequests(work, tasks.help_model())
    for tick in range(12):
        requests.finished(work.advance(tick))
    return work, requests


def ask(requests: TeamRequests, asker: int, message: int, tick: int = 12) -> ChannelMessage:
    blockage = requests.raise_matter(asker, BLOCKED)
    assert blockage is not None
    requests.asked(asker, blockage, message, tick)
    return ChannelMessage(message, asker, None)


# --------------------------------------------------------------------------- the component


def test_only_a_more_competent_colleague_can_answer() -> None:
    model = MoreCompetentHelp()
    assert isinstance(model, HelpModel)
    assert model.can_answer(helper=0.6, asker=0.5)
    assert not model.can_answer(helper=0.5, asker=0.5)
    assert not model.can_answer(helper=0.4, asker=0.5)


def test_an_answer_reduces_the_gap_by_a_share_of_the_difference_of_competence() -> None:
    model = MoreCompetentHelp(0.5)
    assert model.gap_after_help(0.3, helper=0.7, asker=0.3) == pytest.approx(0.1)
    assert MoreCompetentHelp(0.0).gap_after_help(0.3, helper=0.7, asker=0.3) == 0.3


def test_the_component_is_built_from_its_parameters() -> None:
    component = default_registry().component(HELP_MODEL, "more_competent")
    assert component.factory(MoreCompetentParameters()) == MoreCompetentHelp(0.5, 0.25)
    built = component.factory(MoreCompetentParameters(gap_reduction=1.0, helping_hours=0.5))
    assert built == MoreCompetentHelp(1.0, 0.5)


# --------------------------------------------------------------------------- what work gives to say


def test_a_blockage_gives_something_to_ask_once() -> None:
    work, requests = team()
    for agent in range(4):
        blockage = work.blockage(agent)
        assert blockage is not None
        assert requests.raise_matter(agent, BLOCKED) == blockage
        assert requests.raise_matter(agent, BLOCKED) is None
        assert not requests.settled(agent, BLOCKED, blockage)


def test_a_request_gives_something_to_say_to_more_competent_readers_only() -> None:
    _, requests = team()
    request = ask(requests, 1, 7)
    for reader in range(4):
        assert requests.raise_matter(reader, REQUEST_READ) is None  # not read yet
        requests.read(reader, [request])
        expected = 7 if reader in (2, 3) else None
        assert requests.raise_matter(reader, REQUEST_READ) == expected
        assert requests.raise_matter(reader, REQUEST_READ) is None


def test_requests_are_answered_oldest_first() -> None:
    _, requests = team()
    read = [ask(requests, 0, 3, tick=12), ask(requests, 1, 5, tick=18)]
    requests.read(3, read)
    requests.read(3, read)  # read again (long reading window): nothing new
    assert requests.raise_matter(3, REQUEST_READ) == 3
    assert requests.raise_matter(3, REQUEST_READ) == 5
    assert requests.raise_matter(3, REQUEST_READ) is None


def test_requests_of_the_same_tick_are_answered_in_a_random_order() -> None:
    firsts = set()
    for tick in range(20):
        _, requests = team()
        requests.read(3, [ask(requests, 0, 3, tick), ask(requests, 1, 5, tick)])
        firsts.add(requests.raise_matter(3, REQUEST_READ))
    assert firsts == {3, 5}


def test_a_request_is_settled_for_those_who_read_an_answer() -> None:
    _, requests = team()
    requests.read(2, [ask(requests, 1, 7)])
    requests.read(3, [ChannelMessage(7, 1, None)])
    assert not requests.settled(2, REQUEST_READ, 7)
    requests.read(2, [ChannelMessage(8, 3, reply_to=7)])
    assert requests.settled(2, REQUEST_READ, 7)
    # Member 3 has not read that answer.
    assert not requests.settled(3, REQUEST_READ, 7)


def test_a_finished_task_is_news_once_and_the_last_one_counts() -> None:
    _, requests = team()
    assert requests.raise_matter(0, TASK_FINISHED) is None

    def ended(task: int) -> TaskEnded:
        return TaskEnded(
            9,
            0,
            task,
            0.5,
            0.0,
            0,
            "failed",
            1.0,
            1.0,
            None,
            0.0,
            None,
            None,
            None,
            None,
            None,
            0,
            0,
        )

    requests.finished([ended(4), ended(5)])
    assert requests.raise_matter(0, TASK_FINISHED) == 5
    assert requests.raise_matter(0, TASK_FINISHED) is None
    assert not requests.settled(0, TASK_FINISHED, 5)


# --------------------------------------------------------------------------- what help changes


def test_an_answer_ends_the_blockage_when_it_is_read() -> None:
    work, requests = team()
    request = ask(requests, 1, 7)
    requests.read(3, [request])
    requests.answered(3)
    requests.apply(12)
    assert work.blockage(1) is not None  # the answer is written, not read
    requests.read(1, [ChannelMessage(8, 3, reply_to=7)])
    blockage = work.blockage(1)
    assert blockage is not None  # nothing changes before the end of the tick
    requests.apply(18)
    assert work.blockage(1) is None
    assert requests.settled(1, BLOCKED, blockage)
    assert requests.settled(3, REQUEST_READ, 7)
    task = next(task for tick in range(19, 60) for task in work.advance(tick) if task.agent == 1)
    assert (task.asked_tick, task.helped_tick, task.helper) == (12, 18, 3)
    # Gap 0.1, minus half the difference between 0.8 and 0.4.
    assert task.gap == pytest.approx(0.1)
    assert task.gap_after_help == pytest.approx(-0.1)
    assert task.worked_hours == 1.0
    assert task.hours_to_request == GRID.ticks_to_hours(12 - (task.blocked_tick or 0))


def test_of_several_answers_the_most_helpful_counts() -> None:
    work, requests = team()
    ask(requests, 0, 1)
    answers = [ChannelMessage(number, sender, 1) for number, sender in ((2, 1), (3, 3), (4, 2))]
    requests.read(0, answers)
    requests.apply(18)
    (task,) = [task for task in work.report(19) if task.agent == 0]
    assert task.helper == 3


def test_an_answer_read_after_the_way_out_was_found_changes_nothing() -> None:
    work, requests = team(solo=2.0)
    request = ask(requests, 1, 7)
    requests.read(3, [request])
    tick = 13
    while work.blockage(1) is not None:
        work.advance(tick)
        tick += 1
    assert requests.settled(3, REQUEST_READ, 7)  # no need to answer any more
    requests.read(1, [ChannelMessage(8, 3, reply_to=7)])
    requests.apply(tick)
    mine = [task for task in work.report(tick) if task.agent == 1]
    assert [task.helped_tick for task in mine] == [None]


def test_a_second_answer_changes_nothing() -> None:
    work, requests = team()
    ask(requests, 1, 7)
    requests.read(1, [ChannelMessage(8, 3, reply_to=7)])
    requests.apply(18)
    requests.read(1, [ChannelMessage(9, 2, reply_to=7)])
    requests.apply(24)
    (task,) = [task for task in work.report(25) if task.agent == 1]
    assert (task.helper, task.helped_tick) == (3, 18)


def test_helping_takes_time_from_the_helper() -> None:
    for hours, ticks in ((0.0, 0), (0.25, 3), (1.0, 12)):
        work, requests = team(hours=hours)
        requests.answered(3)
        requests.apply(12)
        for tick in range(13, 40):
            work.advance(tick)
        (task,) = [task for task in work.report(40) if task.agent == 3]
        assert task.helping_hours == pytest.approx(ticks / 12)
        total = task.worked_hours + task.blocked_hours + task.helping_hours
        assert total == pytest.approx((12 + 27) / 12)


def test_only_a_blocked_member_can_be_helped() -> None:
    work, _ = team(solo=0.01)
    with pytest.raises(ValueError, match="Member 0 is not blocked"):
        work.unblock(0, helper=3, gap=0.0, tick=12)
    blocked, _ = team()
    with pytest.raises(ValueError, match="gap after help must be a finite number"):
        blocked.unblock(0, helper=3, gap=float("nan"), tick=12)
