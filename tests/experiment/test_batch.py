"""Tests of experiments: batches of paired runs (ADR-0023)."""

import csv
import json
import tracemalloc
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

import gasp_sim.experiment.batch as batch
from examples.toy_chatter.config import ToyConfig, build, default_registry
from examples.toy_chatter.outputs import SUMMARIES, TABLES
from gasp_sim.api import ModelDefinition, RunFailedError
from gasp_sim.experiment.batch import (
    Experiment,
    ExperimentError,
    PlannedRun,
    RunOutcome,
    check_experiment,
    default_jobs,
    load_experiment,
    run_experiment,
)
from gasp_sim.experiment.gasp import GASP

TOY = ModelDefinition(
    name="toy chatter",
    schema=ToyConfig,
    registry=default_registry,
    build=lambda loaded: build(loaded).simulation,
    tables=TABLES,
    summaries=SUMMARIES,
    headline=(("run", "consultations"), ("run", "mean_participation")),
)
TOY_BASE = "seed: 42\nhours: 1\nn_agents: 3\n"
GASP_BASE = "preset: article\nseed: 42\nhours: 2\nteam_size: 3\n"
MOMENT = datetime(2026, 12, 9, 15, 30, tzinfo=UTC)


def clock() -> datetime:
    return MOMENT


def setup(
    tmp_path: Path, experiment: str, base: str = TOY_BASE, name: str = "experiment.yaml"
) -> Path:
    (tmp_path / "base.yaml").write_text(base, encoding="utf-8")
    path = tmp_path / name
    path.write_text(experiment, encoding="utf-8")
    return path


def load(tmp_path: Path, experiment: str, base: str = TOY_BASE) -> Experiment:
    return load_experiment(setup(tmp_path, experiment, base))


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


SIMPLE = "name: simple\nbase: base.yaml\nseeds: {first: 1, count: 2}\n"
PAIRED = (
    "name: paired\nbase: base.yaml\nseeds: [3, 5]\n"
    "conditions:\n  low: {speaking_rule: {type: constant, probability: 0.1}}\n"
    "  high: {speaking_rule: {type: constant, probability: 0.9}}\n"
)


# --------------------------------------------------------------------------- settings


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("base: base.yaml\nseeds: [1]\n", "name: required setting is missing"),
        ("name: Big\nbase: base.yaml\nseeds: [1]\n", "name: String should match pattern"),
        ("name: x\nbase: base.yaml\nseeds: [1]\nfoo: 1\n", "foo: unknown setting"),
        ("name: x\nbase: base.yaml\nseeds: []\n", "the list of seeds is empty"),
        ("name: x\nbase: base.yaml\nseeds: [-1]\n", "seeds must be at least 0"),
        ("name: x\nbase: base.yaml\nseeds: [1, 2, 1]\n", "seeds are repeated: [1]"),
        ("name: x\nbase: base.yaml\nseeds: {first: 1, count: 0}\n", "count"),
        ("name: x\nbase: base.yaml\nseeds: [1]\nconditions: {}\n", "give at least one condition"),
        (
            "name: x\nbase: base.yaml\nseeds: [1]\nconditions: {Gasp: {}}\n",
            "condition 'Gasp': a name starts with a lowercase letter",
        ),
        (
            "name: x\nbase: base.yaml\nseeds: [1]\nconditions: {a: {seed: 3}}\n",
            "condition 'a' cannot set seed",
        ),
        (
            "name: x\nbase: base.yaml\nseeds: [1]\ngrid: {'a..b': [1]}\n",
            "'a..b' is not a setting",
        ),
        (
            "name: x\nbase: base.yaml\nseeds: [1]\ngrid: {recording.level: [full]}\n",
            "vary recording",
        ),
        ("name: x\nbase: base.yaml\nseeds: [1]\ngrid: {a: []}\n", "'a' has no values"),
        (
            "name: x\nbase: base.yaml\nseeds: [1]\ngrid: {a: [1, 2, 1]}\n",
            "values are repeated: [1]",
        ),
        (
            "name: x\nbase: base.yaml\nseeds: [1]\ngrid: {a: [1], a.b: [2]}\n",
            "'a' and 'a.b' vary the same setting",
        ),
        (
            "name: x\nbase: base.yaml\nseeds: [1]\n"
            "conditions: {c: {a: {b: 1}}}\ngrid: {a.b: [2]}\n",
            "condition 'c' sets 'a.b', which the grid varies ('a.b')",
        ),
        (
            "name: x\nbase: base.yaml\nseeds: [1]\nconditions: {c: {a: 1}}\ngrid: {a.b: [2]}\n",
            "condition 'c' sets 'a', which the grid varies ('a.b')",
        ),
    ],
)
def test_invalid_experiment_files_are_reported(tmp_path: Path, text: str, message: str) -> None:
    with pytest.raises(ExperimentError, match="Invalid experiment") as error:
        load(tmp_path, text)
    assert message in str(error.value)


def test_unreadable_files_are_reported(tmp_path: Path) -> None:
    with pytest.raises(ExperimentError, match="cannot read the file"):
        load_experiment(tmp_path / "missing.yaml")
    with pytest.raises(ExperimentError, match="is set twice"):
        load(tmp_path, "name: x\nname: y\n")
    (tmp_path / "e.yaml").write_text("name: x\nbase: nowhere.yaml\nseeds: [1]\n", encoding="utf-8")
    with pytest.raises(ExperimentError, match="base: cannot read"):
        load_experiment(tmp_path / "e.yaml")
    with pytest.raises(ExperimentError, match="Invalid configuration"):
        load(tmp_path, SIMPLE, base="a: [\n")


def test_the_seed_of_the_base_is_noted(tmp_path: Path) -> None:
    assert load(tmp_path, SIMPLE).base_seed == 42
    assert load(tmp_path, SIMPLE, base="hours: 1\n").base_seed is None


# --------------------------------------------------------------------------- the plan


def test_the_plan_orders_runs_by_cell_repetition_and_condition(tmp_path: Path) -> None:
    experiment = load(
        tmp_path, PAIRED.replace("seeds: [3, 5]", "seeds: [3, 5]\ngrid: {window_hours: [1.0, 2.0]}")
    )
    assert experiment.seeds == (3, 5)
    assert experiment.cells == ({"window_hours": 1.0}, {"window_hours": 2.0})
    assert [run.run_id for run in experiment.runs()[:4]] == [
        "low-c00-r000-seed3",
        "high-c00-r000-seed3",
        "low-c00-r001-seed5",
        "high-c00-r001-seed5",
    ]
    assert experiment.runs()[-1] == PlannedRun("high-c01-r001-seed5", 1, "high", 1, 5)
    assert experiment.describe_case(1, "low") == "condition 'low', cell 1 (window_hours=2.0)"


def test_without_conditions_nor_grid_there_is_one_case(tmp_path: Path) -> None:
    experiment = load(tmp_path, SIMPLE)
    assert experiment.cells == ({},)
    assert [run.run_id for run in experiment.runs()] == [
        "base-c00-r000-seed1",
        "base-c00-r001-seed2",
    ]
    assert experiment.describe_case(0, "base") == "condition 'base'"


def test_identifiers_widen_with_the_size_of_the_plan(tmp_path: Path) -> None:
    text = "name: x\nbase: base.yaml\nseeds: {first: 0, count: 1001}\ngrid: {n_agents: %s}\n"
    experiment = load(tmp_path, text % list(range(1, 102)))
    assert experiment.runs()[-1].run_id == "base-c100-r1000-seed1000"


def test_overrides_of_a_run(tmp_path: Path) -> None:
    text = PAIRED + "grid: {a.b: [1]}\nrecording: {window_hours: 2.0}\n"
    experiment = load(tmp_path, text)
    assert experiment.overrides(0, "high", 5) == (
        {"a.b": 1},
        {"speaking_rule": {"type": "constant", "probability": 0.9}},
        {"recording": {"level": "summary", "window_hours": 2.0}},
        {"seed": 5},
    )


def test_every_case_is_checked(tmp_path: Path) -> None:
    text = PAIRED.replace("probability: 0.9", "probability: 1.9")
    with pytest.raises(ExperimentError) as error:
        check_experiment(TOY, load(tmp_path, text))
    report = str(error.value)
    assert "Invalid experiment" in report and "(1 error)" in report
    assert "[condition 'high']" in report and "must be at most 1" in report


def test_warnings_are_given_once_with_the_cases_concerned(tmp_path: Path) -> None:
    text = SIMPLE + "grid: {window_hours: [1.0, 0.51]}\n"
    warnings = check_experiment(TOY, load(tmp_path, text))
    assert len(warnings) == 1 and warnings[0].endswith("(1 of 2 cases)")
    everywhere = check_experiment(
        TOY, load(tmp_path, SIMPLE, base=TOY_BASE + "window_hours: 0.51\n")
    )
    assert len(everywhere) == 1 and "cases)" not in everywhere[0]


# --------------------------------------------------------------------------- running


def test_an_experiment_records_every_run(tmp_path: Path) -> None:
    experiment = load(tmp_path, PAIRED)
    seen: list[RunOutcome] = []
    result = run_experiment(
        TOY, experiment, tmp_path / "out", jobs=1, on_run=seen.append, clock=clock
    )
    assert result.path == tmp_path / "out" / f"paired-{MOMENT.astimezone():%Y%m%d-%H%M%S}"
    assert result.status == "completed" and result.failed == 0 and result.previous == 0
    assert [outcome.run.run_id for outcome in seen] == [run.run_id for run in experiment.runs()]
    path = result.path
    assert (path / "experiment.yaml").read_text(encoding="utf-8") == experiment.text
    assert (path / "base.yaml").read_text(encoding="utf-8") == TOY_BASE
    table = rows(path / "runs.csv")
    assert list(table[0]) == [
        "run_id",
        "cell",
        "condition",
        "repetition",
        "seed",
        "status",
        "error",
        "consultations",
        "mean_participation",
    ]
    assert [(row["condition"], row["seed"], row["status"]) for row in table] == [
        ("low", "3", "completed"),
        ("high", "3", "completed"),
        ("low", "5", "completed"),
        ("high", "5", "completed"),
    ]
    summary = rows(path / "summary" / "run.csv")
    assert [row["run_id"] for row in summary] == [row["run_id"] for row in table]
    assert [row["mean_participation"] for row in summary] == [
        row["mean_participation"] for row in table
    ]
    assert (path / "runs" / table[0]["run_id"] / "summary" / "run.csv").exists()
    assert not (path / "runs" / table[0]["run_id"] / "tables").exists()  # level summary
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "completed"
    assert manifest["model"] == "toy chatter"
    assert manifest["plan"]["seeds"] == [3, 5] and manifest["plan"]["runs"] == 4
    assert manifest["execution"]["completed"] == 4
    assert manifest["sources"]["base_seed_replaced"] == 42


def test_the_recording_level_can_be_chosen(tmp_path: Path) -> None:
    text = SIMPLE.replace("count: 2", "count: 1") + "recording: {level: full}\n"
    experiment = load(tmp_path, text)
    result = run_experiment(TOY, experiment, tmp_path / "out", jobs=1)
    assert (result.path / "runs" / "base-c00-r000-seed1" / "tables").is_dir()


def test_grid_values_of_any_shape_are_written(tmp_path: Path) -> None:
    text = SIMPLE.replace("count: 2", "count: 1") + (
        "grid:\n  speaking_rule: [constant, {type: feedback, feedback: 0.1}]\n"
        "  window_hours: [1.0]\n"
    )
    result = run_experiment(TOY, load(tmp_path, text), tmp_path / "out", jobs=1)
    table = rows(result.path / "runs.csv")
    assert [row["speaking_rule"] for row in table] == [
        "constant",
        "{type: feedback, feedback: 0.1}",
    ]
    manifest = json.loads((result.path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["plan"]["grid"]["speaking_rule"][1] == {"type": "feedback", "feedback": 0.1}


def test_runs_are_paired_and_identical_with_several_processes(tmp_path: Path) -> None:
    text = (
        "name: pairs\nbase: base.yaml\nseeds: [1, 2]\n"
        "conditions:\n  control: {proxy: none}\n  gasp: {reactions: {courage: {weight: 0.0}}}\n"
        "grid:\n  preset: [[article, single_type], [article, two_stage]]\n"
    )
    experiment = load(tmp_path, text, base=GASP_BASE)
    one = run_experiment(GASP, experiment, tmp_path / "one", jobs=1)
    two = run_experiment(GASP, experiment, tmp_path / "two", jobs=2)
    for name in ("runs.csv", "summary/run.csv", "summary/types.csv", "summary/windows.csv"):
        assert (one.path / name).read_bytes() == (two.path / name).read_bytes()
    table = rows(one.path / "runs.csv")
    assert table[0]["preset"] == "[article, single_type]"
    # Without courage, the proxy changes nothing: both conditions give the same runs.
    by_run = {row["run_id"]: row for row in rows(one.path / "summary" / "run.csv")}
    for control, gasp in zip(table[::2], table[1::2], strict=True):
        assert control["seed"] == gasp["seed"]
        assert by_run[control["run_id"]]["messages"] == by_run[gasp["run_id"]]["messages"]


def test_failed_runs_do_not_stop_the_experiment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = batch.run_single

    def flaky(definition: Any, loaded: Any, output: Path, *, run_id: str) -> Any:
        if run_id.startswith("high-c00-r000"):
            cause = ValueError("boom")
            raise RunFailedError(Path(output) / run_id, cause) from cause
        if run_id.startswith("low-c00-r001"):
            raise OSError("disk full")
        return real(definition, loaded, output, run_id=run_id)

    monkeypatch.setattr(batch, "run_single", flaky)
    result = run_experiment(TOY, load(tmp_path, PAIRED), tmp_path / "out", jobs=1)
    assert result.status == "completed_with_failures" and result.failed == 2
    table = rows(result.path / "runs.csv")
    assert [row["error"] for row in table] == ["", "ValueError: boom", "OSError: disk full", ""]
    assert table[1]["consultations"] == ""
    summary = rows(result.path / "summary" / "run.csv")
    assert [row["run_id"] for row in summary] == [table[0]["run_id"], table[3]["run_id"]]
    manifest = json.loads((result.path / "manifest.json").read_text(encoding="utf-8"))
    assert (manifest["status"], manifest["execution"]["failed"]) == ("completed_with_failures", 2)


def test_when_every_run_fails_there_is_no_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*arguments: Any, **keywords: Any) -> Any:
        raise OSError("no")

    monkeypatch.setattr(batch, "run_single", broken)
    result = run_experiment(TOY, load(tmp_path, SIMPLE), tmp_path / "out", jobs=1)
    assert result.failed == 2 and not (result.path / "summary").exists()


def test_a_definition_that_cannot_be_sent_needs_one_process(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="cannot be sent to other processes"):
        run_experiment(TOY, load(tmp_path, SIMPLE), tmp_path / "out", jobs=2)
    assert not (tmp_path / "out").exists()


def test_an_interrupted_experiment_is_marked_so(tmp_path: Path) -> None:
    def stop(outcome: RunOutcome) -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_experiment(
            TOY, load(tmp_path, SIMPLE), tmp_path / "out", jobs=1, on_run=stop, clock=clock
        )
    [path] = (tmp_path / "out").iterdir()
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "interrupted"


def test_an_experiment_is_resumed(tmp_path: Path) -> None:
    experiment = load(tmp_path, PAIRED)
    first = run_experiment(TOY, experiment, tmp_path / "out", jobs=1)
    runs = first.path / "runs"
    before = (first.path / "runs.csv").read_bytes()
    summaries = {path.name: path.read_bytes() for path in (first.path / "summary").iterdir()}
    # One run was still running, another left an unreadable manifest, a third a list.
    for run_id, text in (
        ("low-c00-r000-seed3", '{"status": "running"}'),
        ("high-c00-r000-seed3", "{"),
        ("low-c00-r001-seed5", "[]"),
    ):
        (runs / run_id / "manifest.json").write_text(text, encoding="utf-8")
    seen: list[RunOutcome] = []
    second = run_experiment(
        TOY, experiment, "ignored", jobs=1, resume=first.path, on_run=seen.append
    )
    assert second.path == first.path and second.previous == 1 and second.failed == 0
    assert [outcome.previous for outcome in seen] == [True, False, False, False]
    assert (first.path / "runs.csv").read_bytes() == before
    assert {
        path.name: path.read_bytes() for path in (first.path / "summary").iterdir()
    } == summaries
    aside = sorted(path.name for path in (runs / "_incomplete").iterdir())
    assert aside == ["high-c00-r000-seed3-1", "low-c00-r000-seed3-1", "low-c00-r001-seed5-1"]
    # Interrupted again: the directory moved aside gets the next number.
    (runs / "low-c00-r000-seed3" / "manifest.json").write_text("{}", encoding="utf-8")
    run_experiment(TOY, experiment, "ignored", jobs=1, resume=first.path)
    assert (runs / "_incomplete" / "low-c00-r000-seed3-2").is_dir()
    manifest = json.loads((first.path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["execution"]["resumed"] and manifest["execution"]["previously_completed"] == 3


def test_a_completed_run_without_summaries_is_kept_with_empty_values(tmp_path: Path) -> None:
    experiment = load(tmp_path, SIMPLE)
    first = run_experiment(TOY, experiment, tmp_path / "out", jobs=1)
    directory = first.path / "runs" / "base-c00-r000-seed1"
    summary = directory / "summary"
    (summary / "run.csv").rename(summary / "run.csv.old")  # a missing file
    (summary / "windows.csv").write_text("", encoding="utf-8")  # an empty one
    second = run_experiment(TOY, experiment, "ignored", jobs=1, resume=first.path)
    assert second.outcomes[0].headline == ("", "")
    assert [row["run_id"] for row in rows(first.path / "summary" / "run.csv")] == [
        "base-c00-r001-seed2"
    ]


def outcome(number: int, status: str = "completed") -> RunOutcome:
    run = PlannedRun(f"r{number}", 0, "base", number, number)
    return RunOutcome(run, status, None, ())  # type: ignore[arg-type]


def record(runs: Path, number: int, name: str, text: str) -> None:
    directory = runs / f"r{number}" / "summary"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{name}.csv").write_text(text, encoding="utf-8", newline="")


def test_summaries_are_the_files_of_the_runs_one_after_the_other(tmp_path: Path) -> None:
    runs, directory = tmp_path / "runs", tmp_path / "summary"
    # Quotes, commas, line breaks, accents, empty values and tables of any length, in the
    # order of the plan and not of the identifiers.
    record(runs, 2, "run", 'run_id,text\nr2,"a, ""b"""\nr2,"two\nlines"\n')
    record(runs, 0, "run", "run_id,text\n")  # a header without rows
    record(runs, 1, "run", "run_id,text\nr1,\u00e9t\u00e9\nr1,\n")
    record(runs, 3, "run", "")  # an empty file
    record(runs, 4, "run", "run_id,text\nr4,failed\n")
    record(runs, 5, "run", "run_id,text\nr5,last\n")
    outcomes = [outcome(3), outcome(2), outcome(0), outcome(4, "failed"), outcome(1), outcome(5)]
    batch._write_summaries(directory, runs, TOY, outcomes)
    assert (directory / "run.csv").read_bytes().decode() == (
        'run_id,text\nr2,"a, ""b"""\nr2,"two\nlines"\nr1,\u00e9t\u00e9\nr1,\nr5,last\n'
    )
    # A summary that no run has gives no file, and nothing temporary is left.
    assert [path.name for path in directory.iterdir()] == ["run.csv"]


def test_summaries_are_never_gathered_in_memory(tmp_path: Path) -> None:
    # 200 runs of 1000 rows: gathered, the rows take about 200 MB; one run at a time, less
    # than 3 MB. The limit is far from both.
    runs, directory = tmp_path / "runs", tmp_path / "summary"
    line = ",".join(f"0.{number:06d}" for number in range(10))
    header = ",".join(f"c{number}" for number in range(10))
    for number in range(200):
        record(runs, number, "windows", f"{header}\n" + f"{line}\n" * 1000)
    outcomes = [outcome(number) for number in range(200)]
    tracemalloc.start()
    try:
        batch._write_summaries(directory, runs, TOY, outcomes)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert (directory / "windows.csv").stat().st_size == len(header) + 1 + 200_000 * (len(line) + 1)
    assert peak < 10_000_000


def test_a_table_that_cannot_be_written_leaves_the_previous_one(tmp_path: Path) -> None:
    def broken() -> Iterator[list[str]]:
        yield ["1"]
        raise OSError("disk full")

    path = tmp_path / "run.csv"
    batch._write_csv(path, ["a"], [["0"]])
    with pytest.raises(OSError, match="disk full"):
        batch._write_csv(path, ["a"], broken())
    assert path.read_bytes() == b"a\n0\n"
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("missing", ["experiment.yaml", "base.yaml"])
def test_only_the_same_experiment_can_be_resumed(tmp_path: Path, missing: str) -> None:
    experiment = load(tmp_path, SIMPLE)
    result = run_experiment(TOY, experiment, tmp_path / "out", jobs=1)
    (result.path / missing).write_text("changed", encoding="utf-8")
    with pytest.raises(ExperimentError, match=f"its {missing} is missing or differs"):
        run_experiment(TOY, experiment, "ignored", jobs=1, resume=result.path)
    with pytest.raises(ExperimentError, match="cannot resume"):
        run_experiment(TOY, experiment, "ignored", jobs=1, resume=tmp_path / "nowhere")


def test_invalid_cases_stop_the_experiment_before_anything_is_written(tmp_path: Path) -> None:
    text = PAIRED.replace("probability: 0.9", "probability: 1.9")
    with pytest.raises(ExperimentError):
        run_experiment(TOY, load(tmp_path, text), tmp_path / "out", jobs=1)
    assert not (tmp_path / "out").exists()


def test_the_number_of_processes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="at least 1, got 0"):
        run_experiment(TOY, load(tmp_path, SIMPLE), tmp_path / "out", jobs=0)
    # raising=False: os.process_cpu_count only exists since Python 3.13.
    monkeypatch.setattr(batch.os, "process_cpu_count", lambda: 8, raising=False)
    assert default_jobs() == 7
    monkeypatch.setattr(batch.os, "process_cpu_count", lambda: None, raising=False)
    assert default_jobs() == 1


def test_the_number_of_processes_on_python_3_12(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(batch.os, "process_cpu_count", raising=False)
    monkeypatch.setattr(batch.os, "cpu_count", lambda: 4)
    assert default_jobs() == 3


def test_the_number_of_processes_is_limited_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(batch.os, "process_cpu_count", lambda: 128, raising=False)
    monkeypatch.setattr(batch.sys, "platform", "linux")
    assert default_jobs() == 127
    monkeypatch.setattr(batch.sys, "platform", "win32")
    assert default_jobs() == batch.WINDOWS_MAX_PROCESSES == 61
    monkeypatch.setattr(batch.os, "process_cpu_count", lambda: 8, raising=False)
    assert default_jobs() == 7


def test_a_pool_never_gets_more_processes_than_windows_allows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workers: list[int] = []

    class Pool:
        """Records the number of processes asked for and runs the tasks here."""

        def __init__(self, max_workers: int, mp_context: object) -> None:
            workers.append(max_workers)

        def __enter__(self) -> "Pool":
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def map(self, function: Any, tasks: Any, chunksize: int) -> Any:
            return map(function, tasks)

    monkeypatch.setattr(batch, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(batch, "_execute", lambda task: task)
    tasks: Any = list(range(100))
    monkeypatch.setattr(batch.sys, "platform", "win32")
    assert list(batch._execute_all(tasks, 80)) == tasks
    monkeypatch.setattr(batch.sys, "platform", "darwin")
    assert list(batch._execute_all(tasks, 80)) == tasks
    assert workers == [61, 80]
