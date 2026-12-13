"""Tests of the command-line interface (ADR-0016)."""

import json
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

import gasp_sim
from examples.toy_chatter.config import ToyConfig, build, default_registry
from examples.toy_chatter.outputs import SUMMARIES, TABLES
from gasp_sim.api import (
    FunctionPhase,
    LoadedConfig,
    ModelDefinition,
    RandomStreams,
    Registry,
    RunSettings,
    Simulation,
    StepContext,
)
from gasp_sim.cli.main import app, make_app

TOY = ModelDefinition(
    name="toy chatter",
    schema=ToyConfig,
    registry=default_registry,
    build=lambda loaded: build(loaded).simulation,
    tables=TABLES,
    summaries=SUMMARIES,
    headline=(("run", "consultations"), ("run", "messages"), ("run", "mean_participation")),
)
CLI = make_app(lambda: TOY)
DEFAULT = Path("examples/toy_chatter/configs/default.yaml").resolve()


class Plain(RunSettings):
    """Settings of a model without components."""


def failing_simulation(loaded: LoadedConfig[Plain]) -> Simulation:
    def fail_at_three(context: StepContext) -> None:
        if context.tick == 3:
            raise ValueError("boom")

    return Simulation(
        phases=[FunctionPhase("fail", fail_at_three)],
        streams=RandomStreams(seed=loaded.config.seed, specs=()),
        grid=loaded.config.time.grid(),
    )


def invoke(arguments: list[str], application: typer.Typer = CLI) -> tuple[int, str, str]:
    result = CliRunner().invoke(application, arguments)
    return result.exit_code, result.stdout, result.stderr


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "run.yaml"
    path.write_text(text, encoding="utf-8")
    return path


# --------------------------------------------------------------------------- general


def test_version() -> None:
    assert invoke(["--version"]) == (0, f"gasp-sim {gasp_sim.__version__}\n", "")


def test_help_lists_the_commands() -> None:
    code, output, _ = invoke(["--help"])
    assert code == 0
    assert "validate" in output
    assert "run" in output
    assert "experiment" in output


@pytest.mark.parametrize(
    "arguments",
    [
        ["validate"],
        ["run"],
        ["frobnicate"],
        ["run", "--nope"],
        ["experiment"],
        ["experiment", "x.yaml", "--jobs", "0"],
    ],
)
def test_mistyped_commands_exit_with_status_2(arguments: list[str]) -> None:
    assert invoke(arguments)[0] == 2


def test_the_default_model_is_gasp(tmp_path: Path) -> None:
    path = write(tmp_path, "preset: article\nseed: 42\n")
    assert invoke(["validate", str(path)], app) == (0, f"{path}: valid configuration.\n", "")
    code, output, errors = invoke(
        ["run", str(path), "--output", str(tmp_path), "--run-id", "gasp"], app
    )
    assert (code, errors) == (0, "")
    lines = output.splitlines()
    assert lines[0] == f"results: {tmp_path / 'gasp'}"
    assert lines[1] == "  consultations: 800"
    assert lines[2].startswith("  messages: ")
    assert lines[3].startswith("  mean_participation: 0.")


def test_errors_of_the_model_checks_are_reported_by_validate(tmp_path: Path) -> None:
    text = "preset: article\nseed: 1\nreactions: {reinforcement: {type: climate, weight: 0.5}}\n"
    code, output, errors = invoke(["validate", str(write(tmp_path, text))], app)
    assert (code, output) == (1, "")
    assert "reactions → reinforcement: the reinforcement changes the impression" in errors


# --------------------------------------------------------------------------- validate


def test_validate_a_valid_file() -> None:
    assert invoke(["validate", str(DEFAULT)]) == (0, f"{DEFAULT}: valid configuration.\n", "")


def test_validate_prints_the_resolved_configuration_and_the_warnings(tmp_path: Path) -> None:
    code, output, errors = invoke(
        ["validate", str(write(tmp_path, "seed: 1\ndays: 1\nwindow_hours: 1.03\n")), "--resolved"]
    )
    assert code == 0
    assert output.startswith("# Resolved configuration")
    assert "speaking_rule:\n  type: feedback\n" in output
    assert errors.startswith("warning: window_hours: 1.03 h")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("seed: 1\n", "the length of the run is missing"),
        ("seed: 1\ndays: 1\nplugins: [missing.py]\n", "plugin file 'missing.py' not found"),
    ],
)
def test_validate_reports_invalid_files(tmp_path: Path, text: str, message: str) -> None:
    code, output, errors = invoke(["validate", str(write(tmp_path, text))])
    assert (code, output) == (1, "")
    assert errors.startswith("Invalid configuration")
    assert message in errors


def test_validate_reports_missing_files(tmp_path: Path) -> None:
    code, _, errors = invoke(["validate", str(tmp_path / "none.yaml")])
    assert code == 1
    assert "cannot read the file" in errors


# --------------------------------------------------------------------------- run


def test_run_records_in_results_by_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    code, output, errors = invoke(["run", str(DEFAULT), "--run-id", "toy-1"])
    assert (code, errors) == (0, "")
    assert output == (
        f"results: {Path('results') / 'toy-1'}\n"
        "  consultations: 400\n"
        "  messages: 272\n"
        "  mean_participation: 0.68\n"
    )
    manifest = json.loads((tmp_path / "results" / "toy-1" / "manifest.json").read_text("utf-8"))
    assert manifest["status"] == "completed"


def test_run_in_another_directory_with_the_default_identifier(tmp_path: Path) -> None:
    code, output, _ = invoke(["run", str(DEFAULT), "--output", str(tmp_path / "out")])
    assert code == 0
    [directory] = (tmp_path / "out").iterdir()
    assert directory.name.endswith("-seed42")
    assert output.startswith(f"results: {directory}\n")


def test_run_stops_on_invalid_files_without_creating_anything(tmp_path: Path) -> None:
    code, _, errors = invoke(
        ["run", str(write(tmp_path, "seed: 1\n")), "--output", str(tmp_path / "out")]
    )
    assert code == 1
    assert "the length of the run is missing" in errors
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    ("run_id", "message"),
    [
        ("../escape", "error: Invalid run identifier"),
        ("taken", "error: the directory of the run already exists: "),
    ],
)
def test_run_reports_unusable_run_identifiers(tmp_path: Path, run_id: str, message: str) -> None:
    (tmp_path / "taken").mkdir()
    code, _, errors = invoke(["run", str(DEFAULT), "--output", str(tmp_path), "--run-id", run_id])
    assert code == 1
    assert errors.startswith(message)
    if run_id == "taken":
        assert str(tmp_path / "taken") in errors


def test_run_reports_failures_and_partial_results(tmp_path: Path) -> None:
    failing = make_app(
        lambda: ModelDefinition(
            name="failing", schema=Plain, registry=Registry, build=failing_simulation
        )
    )
    path = write(tmp_path, "seed: 1\ndays: 1\n")
    code, _, errors = invoke(
        ["run", str(path), "--output", str(tmp_path), "--run-id", "broken"], failing
    )
    assert code == 1
    assert errors == (
        f"error: The run failed: ValueError: boom\npartial results: {tmp_path / 'broken'}\n"
    )


def test_run_without_headline_values(tmp_path: Path) -> None:
    quiet = make_app(
        lambda: ModelDefinition(
            name="quiet", schema=Plain, registry=Registry, build=failing_simulation
        )
    )
    path = write(tmp_path, "seed: 1\nhours: 0.25\n")
    code, output, _ = invoke(["run", str(path), "--output", str(tmp_path), "--run-id", "q"], quiet)
    assert (code, output) == (0, f"results: {tmp_path / 'q'}\n")


def test_run_shows_missing_headline_values(tmp_path: Path) -> None:
    class Silent:
        def observe(self, observation: object) -> None: ...

        def rows(self, period: object) -> list[object]:
            return []

    summaries = tuple(
        type(summary)(summary.name, summary.row, Silent, per=summary.per, description="x")
        for summary in SUMMARIES
    )
    silent = make_app(
        lambda: ModelDefinition(
            name="toy",
            schema=ToyConfig,
            registry=default_registry,
            build=TOY.build,
            summaries=summaries,
            headline=(("run", "messages"),),
        )
    )
    path = write(tmp_path, "seed: 1\nhours: 1\n")
    code, output, _ = invoke(["run", str(path), "--output", str(tmp_path), "--run-id", "q"], silent)
    assert (code, output) == (0, f"results: {tmp_path / 'q'}\n  messages: (none)\n")


# --------------------------------------------------------------------------- experiment


def experiment_file(tmp_path: Path, text: str, base: str = "seed: 7\nhours: 1\n") -> Path:
    (tmp_path / "base.yaml").write_text(base, encoding="utf-8")
    path = tmp_path / "experiment.yaml"
    path.write_text(text, encoding="utf-8")
    return path


EXPERIMENT = (
    "name: demo\nbase: base.yaml\nseeds: [1, 2]\n"
    "conditions:\n  quiet: {speaking_rule: {type: constant, probability: 0.1}}\n"
    "  loud: {speaking_rule: {type: constant, probability: 0.9}}\n"
)


def test_experiment_dry_run_shows_the_plan_and_runs_nothing(tmp_path: Path) -> None:
    path = experiment_file(tmp_path, EXPERIMENT + "grid: {window_hours: [1.0, 0.51]}\n")
    code, output, errors = invoke(
        ["experiment", str(path), "--dry-run", "--output", str(tmp_path / "out")]
    )
    assert code == 0
    assert output.splitlines() == [
        f"{path}: 8 runs = 2 cells x 2 conditions x 2 seeds",
        "note: seed 7 of base.yaml is replaced by the seeds of the experiment",
        "valid experiment; nothing was run (--dry-run).",
    ]
    assert errors.startswith("warning: window_hours: ") and "(2 of 4 cases)" in errors
    assert not (tmp_path / "out").exists()


def test_experiment_runs_and_reports_each_run(tmp_path: Path) -> None:
    path = experiment_file(tmp_path, EXPERIMENT, base="hours: 1\n")
    out = tmp_path / "out"
    code, output, errors = invoke(["experiment", str(path), "--output", str(out), "--jobs", "1"])
    assert (code, errors) == (0, "")
    lines = output.splitlines()
    assert lines[0] == f"{path}: 4 runs = 1 cell x 2 conditions x 2 seeds"
    assert lines[1] == "processes: 1"
    assert lines[2] == "[1/4] quiet-c00-r000-seed1: completed"
    [directory] = out.iterdir()
    assert lines[-2] == f"results: {directory}"
    assert lines[-1] == "  runs: 4 completed (0 before resuming), 0 failed"
    code, output, _ = invoke(["experiment", str(path), "--resume", str(directory), "--jobs", "1"])
    assert code == 0
    assert "[1/4] quiet-c00-r000-seed1: already completed" in output
    assert "  runs: 4 completed (4 before resuming), 0 failed" in output


def test_experiment_uses_the_default_number_of_processes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("gasp_sim.cli.main.default_jobs", lambda: 1)
    path = experiment_file(tmp_path, EXPERIMENT)
    code, output, _ = invoke(["experiment", str(path), "--output", str(tmp_path / "out")])
    assert code == 0 and "processes: 1" in output


def test_experiment_reports_failed_runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*arguments: object, **keywords: object) -> object:
        raise OSError("disk full")

    monkeypatch.setattr("gasp_sim.experiment.batch.run_single", broken)
    path = experiment_file(tmp_path, EXPERIMENT)
    code, output, errors = invoke(
        ["experiment", str(path), "--output", str(tmp_path / "out"), "--jobs", "1"]
    )
    assert code == 1
    assert "[1/4] quiet-c00-r000-seed1: failed (OSError: disk full)" in errors
    assert "  runs: 0 completed (0 before resuming), 4 failed" in output


def test_experiment_reports_invalid_experiments(tmp_path: Path) -> None:
    path = experiment_file(tmp_path, EXPERIMENT.replace("0.9", "1.9"))
    code, output, errors = invoke(["experiment", str(path)])
    assert (code, output) == (1, "")
    assert errors.startswith(f"Invalid experiment {path}")


def test_experiment_reports_a_directory_that_cannot_be_resumed(tmp_path: Path) -> None:
    path = experiment_file(tmp_path, EXPERIMENT)
    code, _, errors = invoke(
        ["experiment", str(path), "--resume", str(tmp_path / "elsewhere"), "--jobs", "1"]
    )
    assert code == 1 and "cannot resume" in errors
