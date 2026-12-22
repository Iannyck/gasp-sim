"""The command gasp-sim analyze (ADR-0024)."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from examples.toy_chatter.config import ToyConfig, build, default_registry
from examples.toy_chatter.outputs import SUMMARIES, TABLES
from gasp_sim.analysis.core import PairedRow
from gasp_sim.analysis.stats import summarize
from gasp_sim.api import ModelDefinition
from gasp_sim.cli.main import _difference, app, make_app
from gasp_sim.experiment.batch import load_experiment, run_experiment

TOY = ModelDefinition(
    name="toy chatter",
    schema=ToyConfig,
    registry=default_registry,
    build=lambda loaded: build(loaded).simulation,
    tables=TABLES,
    summaries=SUMMARIES,
    headline=(("run", "consultations"), ("run", "mean_participation")),
)


def run(folder: Path, definition: ModelDefinition, experiment: str, base: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "base.yaml").write_text(base, encoding="utf-8")
    (folder / "experiment.yaml").write_text(experiment, encoding="utf-8")
    return run_experiment(
        definition, load_experiment(folder / "experiment.yaml"), folder / "out", jobs=1
    ).path


@pytest.fixture(scope="module")
def gasp_experiment(tmp_path_factory: pytest.TempPathFactory) -> Path:
    from gasp_sim.experiment.gasp import GASP

    return run(
        tmp_path_factory.mktemp("cli-gasp"),
        GASP,
        "name: small\nbase: base.yaml\nseeds: [1, 2]\n"
        "conditions:\n  control: {proxy: none}\n  gasp: {}\n"
        "recording: {window_hours: 0.5}\n",
        "preset: article\nseed: 42\nhours: 1\nteam_size: 3\n",
    )


def test_analyze_prints_the_paired_differences(gasp_experiment: Path) -> None:
    result = CliRunner().invoke(app, ["analyze", str(gasp_experiment)])
    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[0].startswith(f"analysis: {gasp_experiment / 'analysis-'}")
    assert "  baseline: control; warm-up excluded: 0 h (metrics per time window only)" in lines
    assert "  participation, condition - baseline, 95 % Student interval:" in lines
    assert any(line.startswith("    gasp: +") and "2 pairs" in line for line in lines)
    assert lines[-1] == "  tables: 6; figures: 5 (png)"


def test_analyze_reports_settings_changed_after_the_runs(gasp_experiment: Path) -> None:
    result = CliRunner().invoke(
        app, ["analyze", str(gasp_experiment), "--warmup-hours", "0.5", "--no-figures"]
    )
    assert result.exit_code == 0, result.output
    assert (
        "note: settings changed after the runs (not as declared in the experiment file): "
        "warmup_hours, figures"
    ) in result.output
    assert "warm-up excluded: 0.5 h" in result.output
    assert result.output.splitlines()[-1] == "  tables: 6; figures: 0 (none)"


def test_analyze_stops_on_errors(tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["analyze", str(tmp_path)])
    assert result.exit_code == 1
    assert f"error: {tmp_path} is not the directory of an experiment" in result.output


def test_analyze_names_the_cells_of_a_grid(tmp_path: Path) -> None:
    folder = run(
        tmp_path,
        TOY,
        "name: toy\nbase: base.yaml\nseeds: [1, 2]\n"
        "conditions:\n  low: {speaking_rule: {type: constant, probability: 0.1}}\n"
        "  high: {speaking_rule: {type: constant, probability: 0.9}}\n"
        "grid:\n  n_agents: [3, 4]\n",
        "seed: 42\nhours: 1\nn_agents: 3\n",
    )
    result = CliRunner().invoke(make_app(lambda: TOY), ["analyze", str(folder), "--no-figures"])
    assert result.exit_code == 0, result.output
    assert "  consultations, condition - baseline, 95 % Student interval:" in result.output
    assert "    [cell 0: n_agents=3] high: " in result.output
    assert "    [cell 1: n_agents=4] high: " in result.output


def paired(values: list[float], excluded: int = 0) -> PairedRow:
    return PairedRow(0, "b", "a", "m", "", excluded, None, None, summarize(values), None, 0)


def test_how_a_difference_is_written() -> None:
    assert _difference(paired([])) == "no pair (0 left out)"
    assert _difference(paired([0.25], excluded=2)) == (
        "+0.2500, 1 pair, 100% above the baseline, 2 left out"
    )
    assert _difference(paired([0.1, 0.3])).startswith("+0.2000 [")


def test_analyze_an_experiment_with_one_condition(tmp_path: Path) -> None:
    folder = run(
        tmp_path, TOY, "name: toy\nbase: base.yaml\nseeds: [1, 2]\n", "seed: 42\nhours: 1\n"
    )
    result = CliRunner().invoke(make_app(lambda: TOY), ["analyze", str(folder), "--no-figures"])
    assert result.exit_code == 0, result.output
    assert "condition - baseline" not in result.output
    assert "  baseline: base; warm-up excluded: 0 h" in result.output


def test_analyze_with_a_reference_cell_and_a_start_period(tmp_path: Path) -> None:
    folder = run(
        tmp_path,
        TOY,
        "name: toy\nbase: base.yaml\nseeds: [1, 2]\n"
        "conditions:\n  low: {speaking_rule: {type: constant, probability: 0.1}}\n"
        "  high: {speaking_rule: {type: constant, probability: 0.9}}\n"
        "grid:\n  n_agents: [3, 4]\n",
        "seed: 42\nhours: 1\nn_agents: 3\n",
    )
    command = ["analyze", str(folder), "--no-figures", "--reference-cell", "n_agents=4"]
    result = CliRunner().invoke(make_app(lambda: TOY), [*command, "--decline-start-hours", "0.5"])
    assert result.exit_code == 0, result.output
    assert (
        "  reference cell: cell 1: n_agents=4; every cell compared with it in cell_differences.csv"
    ) in result.output
    assert "decline_start_hours, reference_cell" in result.output
    assert result.output.splitlines()[-1] == "  tables: 6; figures: 0 (none)"
    wrong = CliRunner().invoke(make_app(lambda: TOY), [*command[:-1], "n_agents=5"])
    assert wrong.exit_code == 1
    assert "error: reference_cell: 'n_agents' has no value 5 (values: 3, 4)" in wrong.output


@pytest.mark.parametrize(
    ("values", "message"),
    [
        (["n_agents"], "write AXIS=VALUE, got 'n_agents'"),
        (["=3"], "write AXIS=VALUE, got '=3'"),
        (["n_agents=3", "n_agents=4"], "'n_agents' is given twice"),
    ],
)
def test_reference_cells_that_are_badly_written(
    gasp_experiment: Path, values: list[str], message: str
) -> None:
    options = [item for value in values for item in ("--reference-cell", value)]
    result = CliRunner().invoke(app, ["analyze", str(gasp_experiment), *options])
    assert result.exit_code == 2
    assert message in result.output


def test_analyze_prints_the_notes_on_the_members(gasp_experiment: Path, tmp_path: Path) -> None:
    import shutil

    folder = Path(shutil.copytree(gasp_experiment, tmp_path / "copy"))
    (folder / "summary" / "agents.csv").unlink()
    result = CliRunner().invoke(app, ["analyze", str(folder), "--no-figures"])
    assert result.exit_code == 0, result.output
    assert "note: summaries of the members missing" in result.output
    assert "note: member_differences.csv not written" in result.output


def test_analyze_with_a_file_of_settings(gasp_experiment: Path, tmp_path: Path) -> None:
    file = tmp_path / "settings.yaml"
    file.write_text(
        "member_groups: {first: [0], others: [1, 2]}\nmember_contrasts: [[first, others]]\n",
        encoding="utf-8",
    )
    result = CliRunner().invoke(
        app, ["analyze", str(gasp_experiment), "--no-figures", "--settings", str(file)]
    )
    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[1] == f"settings from {file} (a copy is in the analysis)"
    assert "figures, member_groups, member_contrasts" in lines[2]
    assert "  groups of members: first, others; compared in member_group_differences.csv" in lines
    # Without grid, groups cannot be compared between cells.
    assert any("member_cell_differences.csv not written" in line for line in lines)
    wrong = tmp_path / "wrong.yaml"
    wrong.write_text("member_groups: {first: [7]}\n", encoding="utf-8")
    refused = CliRunner().invoke(app, ["analyze", str(gasp_experiment), "--settings", str(wrong)])
    assert refused.exit_code == 1
    assert "error: member_groups: group 'first' names members that are in no run: 7" in (
        refused.output
    )
