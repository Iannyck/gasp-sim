"""Analysis of a finished experiment: tables, figures, manifest (ADR-0024)."""

import csv
import json
import shutil
from collections.abc import Callable
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError
from pathlib import Path

import pytest

import gasp_sim.experiment.analyze as analyze_module
from examples.toy_chatter.config import ToyConfig, build, default_registry
from examples.toy_chatter.outputs import SUMMARIES, TABLES
from gasp_sim.analysis.core import AnalysisError
from gasp_sim.api import ModelDefinition
from gasp_sim.experiment.analyze import analyze_experiment
from gasp_sim.experiment.batch import ExperimentError, load_experiment, run_experiment
from gasp_sim.experiment.gasp import GASP

MOMENT = datetime(2026, 12, 9, 15, 30, tzinfo=UTC)
GASP_BASE = "preset: article\nseed: 42\nhours: 2\nteam_size: 3\n"
EXPERIMENT = (
    "name: small\nbase: base.yaml\nseeds: {first: 1, count: 3}\n"
    "conditions:\n  control: {proxy: none}\n  gasp: {}\n"
    "recording: {window_hours: 0.5}\n"
    "analysis: {baseline: control}\n"
)
TOY = ModelDefinition(
    name="toy chatter",
    schema=ToyConfig,
    registry=default_registry,
    build=lambda loaded: build(loaded).simulation,
    tables=TABLES,
    summaries=SUMMARIES,
    headline=(("run", "consultations"), ("run", "mean_participation")),
)


def clock() -> datetime:
    return MOMENT


def run(folder: Path, definition: ModelDefinition, experiment: str, base: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "base.yaml").write_text(base, encoding="utf-8")
    (folder / "experiment.yaml").write_text(experiment, encoding="utf-8")
    loaded = load_experiment(folder / "experiment.yaml")
    return run_experiment(definition, loaded, folder / "out", jobs=1, clock=clock).path


@pytest.fixture(scope="module")
def finished(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A small GASP experiment, run once for the module."""
    return run(tmp_path_factory.mktemp("gasp"), GASP, EXPERIMENT, GASP_BASE)


@pytest.fixture
def experiment(finished: Path, tmp_path: Path) -> Path:
    """A copy of the experiment, to analyse or to damage."""
    return Path(shutil.copytree(finished, tmp_path / "experiment"))


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def test_the_outputs_of_an_analysis(experiment: Path) -> None:
    analysis = analyze_experiment(GASP, experiment, clock=clock)
    assert analysis.path == experiment / f"analysis-{MOMENT.astimezone():%Y%m%d-%H%M%S}"
    assert analysis.changed == ()
    assert analysis.primary_metric == "participation"
    assert sorted(path.name for path in analysis.tables.values()) == [
        "condition_means.csv",
        "curves.csv",
        "paired_differences.csv",
        "run_values.csv",
    ]
    assert sorted(path.name for path in analysis.figures) == [
        "curves.png",
        "differences.png",
        "distribution.png",
        "expression_rate_by_group.png",
        "silence_share_by_group.png",
    ]
    manifest = json.loads((analysis.path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["kind"] == "analysis"
    assert manifest["experiment"] == "small"
    assert manifest["model"] == "GASP"
    assert manifest["as_declared"] is True
    assert manifest["settings"]["baseline"] == "control"
    assert manifest["runs"] == {"planned": 6, "completed": 6, "failed": 0}
    assert manifest["statistics"]["interval"] == "Student, n - 1 degrees of freedom"
    assert [metric["name"] for metric in manifest["metrics"]][:2] == [
        "participation",
        "speech_per_consultation",
    ]
    assert manifest["figures"][0] == "figures/curves.png"
    columns = manifest["tables"]["paired_differences"]["columns"]
    assert list(columns)[:3] == ["cell", "condition", "baseline"]
    assert set(manifest["software"]) >= {"scipy", "matplotlib", "numpy"}
    paired = rows(analysis.tables["paired_differences"])
    participation = next(row for row in paired if row["metric"] == "participation")
    assert participation["condition"] == "gasp"
    assert participation["pairs"] == "3"
    assert participation["as_declared"] == "true"
    curves = rows(analysis.tables["curves"])
    # Four windows of 30 minutes per condition, for each of the four metrics per window.
    assert len(curves) == 2 * 4 * 4


def test_the_same_analysis_gives_the_same_files(experiment: Path) -> None:
    first = analyze_experiment(GASP, experiment, clock=clock)
    second = analyze_experiment(GASP, experiment, clock=clock)
    assert second.path.name == first.path.name + "-2"
    names = sorted(
        str(path.relative_to(first.path)) for path in first.path.rglob("*") if path.is_file()
    )
    assert len(names) == 10
    for name in names:
        assert (first.path / name).read_bytes() == (second.path / name).read_bytes(), name


@pytest.mark.parametrize("figure_format", ["svg", "pdf"])
def test_other_formats_of_figures(experiment: Path, figure_format: str) -> None:
    first = analyze_experiment(GASP, experiment, figure_format=figure_format, clock=clock)
    second = analyze_experiment(GASP, experiment, figure_format=figure_format, clock=clock)
    assert all(path.suffix == f".{figure_format}" for path in first.figures)
    for one, other in zip(first.figures, second.figures, strict=True):
        assert one.read_bytes() == other.read_bytes()
    assert first.changed == ("figure_format",)


def test_settings_changed_after_the_runs_are_reported(experiment: Path) -> None:
    analysis = analyze_experiment(
        GASP, experiment, warmup_hours=0.5, figures=False, baseline="gasp", clock=clock
    )
    assert analysis.changed == ("baseline", "warmup_hours", "figures")
    assert analysis.declared.baseline == "control"
    assert analysis.figures == ()
    assert not (analysis.path / "figures").exists()
    manifest = json.loads((analysis.path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["as_declared"] is False
    assert manifest["changed_after_runs"] == ["baseline", "warmup_hours", "figures"]
    means = rows(analysis.tables["condition_means"])
    assert {row["as_declared"] for row in means} == {"false"}
    assert {row["warmup_hours"] for row in means} == {"0.5"}
    excluded = {row["metric"]: row["warmup_excluded"] for row in means}
    assert excluded["participation"] == "true"
    assert excluded["speech_gini"] == "false"


def test_invalid_settings(experiment: Path) -> None:
    with pytest.raises(AnalysisError, match="figure_format: Input should be 'png', 'svg' or"):
        analyze_experiment(GASP, experiment, figure_format="gif")
    with pytest.raises(AnalysisError, match="the baseline 'nobody' is not a condition"):
        analyze_experiment(GASP, experiment, baseline="nobody")


def test_the_current_time_is_used_by_default(experiment: Path) -> None:
    analysis = analyze_experiment(GASP, experiment, figures=False)
    assert analysis.path.name.startswith("analysis-")


def test_missing_versions_are_empty(experiment: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(name: str) -> str:
        raise PackageNotFoundError(name)

    monkeypatch.setattr(analyze_module, "version", missing)
    analysis = analyze_experiment(GASP, experiment, figures=False, clock=clock)
    manifest = json.loads((analysis.path / "manifest.json").read_text(encoding="utf-8"))
    assert (manifest["software"]["scipy"], manifest["software"]["matplotlib"]) == (None, None)


def edit(path: Path, old: str, new: str) -> None:
    path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        (lambda folder: (folder / "manifest.json").unlink(), "is not the directory of an"),
        (
            lambda folder: edit(folder / "manifest.json", '"kind": "experiment"', '"kind": "x"'),
            "is not the directory of an experiment",
        ),
        (
            lambda folder: edit(
                folder / "manifest.json", '"status": "completed"', '"status": "running"'
            ),
            "has not finished \\(status 'running'\\)",
        ),
        (lambda folder: (folder / "experiment.yaml").unlink(), "cannot read .*experiment.yaml"),
        (
            lambda folder: (folder / "experiment.yaml").write_text("a: [", encoding="utf-8"),
            "experiment.yaml",
        ),
        (
            lambda folder: edit(folder / "experiment.yaml", "name: small", "name: Small"),
            "name: String should match pattern",
        ),
        (lambda folder: (folder / "runs.csv").unlink(), "cannot read .*runs.csv"),
        (
            lambda folder: (folder / "summary" / "types.csv").unlink(),
            "the summary 'types' is missing",
        ),
        (
            lambda folder: (folder / "runs" / "control-c00-r000-seed1" / "manifest.json").unlink(),
            "cannot read the length of a tick",
        ),
        (
            lambda folder: edit(folder / "runs.csv", ",completed,", ",failed,"),
            "no run of the experiment .* completed",
        ),
    ],
)
def test_directories_that_cannot_be_analysed(
    experiment: Path, damage: Callable[[Path], object], message: str
) -> None:
    damage(experiment)
    with pytest.raises(AnalysisError, match=message):
        analyze_experiment(GASP, experiment)


def test_a_model_without_metrics_compares_its_headline_values(tmp_path: Path) -> None:
    text = (
        "name: toy\nbase: base.yaml\nseeds: [1, 2]\n"
        "conditions:\n  low: {speaking_rule: {type: constant, probability: 0.1}}\n"
        "  high: {speaking_rule: {type: constant, probability: 0.9}}\n"
        "grid:\n  n_agents: [3, 4]\n"
    )
    folder = run(tmp_path, TOY, text, "seed: 42\nhours: 1\nn_agents: 3\n")
    analysis = analyze_experiment(TOY, folder, clock=clock)
    assert analysis.primary_metric == "consultations"
    assert [info.name for info in analysis.result.metrics] == [
        "consultations",
        "mean_participation",
    ]
    assert analysis.result.curves == ()
    # No curve without metric per window; one set of figures per cell.
    assert sorted(path.name for path in analysis.figures) == [
        "across_consultations.png",
        "differences_c00.png",
        "differences_c01.png",
        "distribution_c00.png",
        "distribution_c01.png",
    ]
    paired = rows(analysis.tables["paired_differences"])
    assert {row["n_agents"] for row in paired} == {"3", "4"}
    assert {row["condition"] for row in paired} == {"high"}


def test_failed_runs_are_left_out(experiment: Path) -> None:
    edit(
        experiment / "runs.csv",
        "gasp-c00-r001-seed2,0,gasp,1,2,completed",
        "gasp-c00-r001-seed2,0,gasp,1,2,failed",
    )
    analysis = analyze_experiment(GASP, experiment, figures=False, clock=clock)
    manifest = json.loads((analysis.path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["runs"] == {"planned": 6, "completed": 5, "failed": 1}
    participation = next(
        row
        for row in rows(analysis.tables["paired_differences"])
        if row["metric"] == "participation"
    )
    assert (participation["pairs"], participation["excluded_pairs"]) == ("2", "1")


@pytest.mark.parametrize(
    ("analysis", "message"),
    [
        ("{baseline: other}", r"analysis: the baseline 'other' is not a condition \(base\)"),
        ("{warmup: 1}", "analysis → warmup: unknown setting"),
        ("{warmup_hours: -1}", "analysis → warmup_hours: Input should be greater than"),
    ],
)
def test_the_analysis_section_of_an_experiment_file(
    tmp_path: Path, analysis: str, message: str
) -> None:
    (tmp_path / "base.yaml").write_text(GASP_BASE, encoding="utf-8")
    (tmp_path / "e.yaml").write_text(
        f"name: x\nbase: base.yaml\nseeds: [1]\nanalysis: {analysis}\n", encoding="utf-8"
    )
    with pytest.raises(ExperimentError, match=message):
        load_experiment(tmp_path / "e.yaml")
