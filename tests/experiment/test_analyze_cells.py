"""Tests of the analysis across the cells of a grid (ADR-0025)."""

import csv
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from examples.toy_chatter.config import ToyConfig, build, default_registry
from examples.toy_chatter.outputs import SUMMARIES, TABLES
from gasp_sim.analysis.core import AnalysisError, Design, analyze
from gasp_sim.analysis.metrics import RunValue
from gasp_sim.api import ModelDefinition
from gasp_sim.experiment.analyze import analyze_experiment
from gasp_sim.experiment.batch import load_experiment, run_experiment
from gasp_sim.experiment.gasp import GASP
from gasp_sim.viz.figures import draw_figures

MOMENT = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)


def _build(loaded):  # type: ignore[no-untyped-def]
    return build(loaded).simulation


TOY = ModelDefinition(
    name="toy chatter",
    schema=ToyConfig,
    registry=default_registry,
    build=_build,
    tables=TABLES,
    summaries=SUMMARIES,
    headline=(("run", "consultations"), ("run", "mean_participation")),
)
TOY_BASE = "seed: 42\nhours: 1\nn_agents: 3\n"
CONDITIONS = (
    "conditions:\n  low: {speaking_rule: {type: constant, probability: 0.1}}\n"
    "  high: {speaking_rule: {type: constant, probability: 0.9}}\n"
)


def clock() -> datetime:
    return MOMENT


def run(folder: Path, definition: ModelDefinition, experiment: str, base: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "base.yaml").write_text(base, encoding="utf-8")
    (folder / "experiment.yaml").write_text(experiment, encoding="utf-8")
    loaded = load_experiment(folder / "experiment.yaml")
    return run_experiment(definition, loaded, folder / "out", jobs=1, clock=clock).path


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def toy(tmp_path: Path, grid: str) -> Path:
    head = "name: toy\nbase: base.yaml\nseeds: [1, 2]\n"
    return run(tmp_path, TOY, head + CONDITIONS + grid, TOY_BASE)


def test_one_axis_gives_a_table_and_a_figure_along_it(tmp_path: Path) -> None:
    analysis = analyze_experiment(TOY, toy(tmp_path, "grid: {n_agents: [3, 4, 5]}\n"), clock=clock)
    assert analysis.result.across_cells == ("consultations",)
    table = rows(analysis.tables["cells"])
    assert len(table) == 3
    assert list(table[0]) == [
        "cell",
        "n_agents",
        "condition",
        "baseline",
        "consultations_baseline",
        "consultations_baseline_ci_low",
        "consultations_baseline_ci_high",
        "consultations_condition",
        "consultations_difference",
        "consultations_ci_low",
        "consultations_ci_high",
        "consultations_pairs",
        "warmup_hours",
        "as_declared",
    ]
    assert [row["n_agents"] for row in table] == ["3", "4", "5"]
    assert {row["condition"] for row in table} == {"high"}
    assert {row["baseline"] for row in table} == {"low"}
    paired = {
        row["cell"]: row
        for row in rows(analysis.tables["paired_differences"])
        if row["metric"] == "consultations"
    }
    for row in table:
        assert row["consultations_difference"] == paired[row["cell"]]["difference"]
        assert row["consultations_pairs"] == "2"
    assert "across_consultations.png" in {path.name for path in analysis.figures}
    manifest = json.loads((analysis.path / "manifest.json").read_text(encoding="utf-8"))
    columns = manifest["tables"]["cells"]["columns"]
    assert columns["consultations_difference"] == (
        "Mean paired difference of consultations (condition - baseline)."
    )
    assert columns["n_agents"] == "Value of n_agents in the cell (grid)."


def test_two_axes_give_maps_and_more_axes_one_map_per_combination(tmp_path: Path) -> None:
    grid = "grid:\n  n_agents: [3, 4]\n  window_hours: [0.5, 1.0]\n  hours: [1.0, 2.0]\n"
    analysis = analyze_experiment(TOY, toy(tmp_path, grid), clock=clock)
    maps = sorted(path.name for path in analysis.figures if path.name.startswith("map_"))
    assert maps == ["map_consultations_high_k00.png", "map_consultations_high_k01.png"]
    assert len(rows(analysis.tables["cells"])) == 8
    two = analyze_experiment(
        TOY,
        toy(tmp_path / "two", "grid:\n  n_agents: [3, 4]\n  window_hours: [0.5, 1.0]\n"),
        clock=clock,
    )
    assert "map_consultations_high.png" in {path.name for path in two.figures}


def test_axes_with_one_value_are_left_out_of_the_figures(tmp_path: Path) -> None:
    grid = "grid:\n  window_hours: [0.5]\n  n_agents: [3, 4]\n"
    analysis = analyze_experiment(TOY, toy(tmp_path, grid), clock=clock)
    names = {path.name for path in analysis.figures}
    assert "across_consultations.png" in names
    assert not any(name.startswith("map_") for name in names)


def test_without_grid_there_is_no_table_across_cells(tmp_path: Path) -> None:
    analysis = analyze_experiment(TOY, toy(tmp_path, ""), clock=clock)
    assert "cells" not in analysis.tables
    assert not any(path.name.startswith(("across_", "map_")) for path in analysis.figures)


def test_figures_across_cells_are_the_same_every_time(tmp_path: Path) -> None:
    folder = toy(tmp_path, "grid:\n  n_agents: [3, 4]\n  window_hours: [0.5, 1.0]\n")
    first = analyze_experiment(TOY, folder, figure_format="pdf", clock=clock)
    second = analyze_experiment(TOY, folder, figure_format="pdf", clock=clock)
    for one, other in zip(first.figures, second.figures, strict=True):
        assert one.read_bytes() == other.read_bytes(), one.name


def test_gasp_compares_participation_and_its_decline_across_cells(tmp_path: Path) -> None:
    experiment = (
        "name: gasp\nbase: base.yaml\nseeds: [1, 2]\n"
        "conditions: {control: {proxy: none}, gasp: {}}\n"
        "grid: {reactions.courage.weight: [0.2, 0.4]}\n"
        "recording: {window_hours: 0.5}\n"
    )
    folder = run(tmp_path, GASP, experiment, "preset: article\nseed: 42\nhours: 3\n")
    analysis = analyze_experiment(GASP, folder, clock=clock)
    assert analysis.result.across_cells == ("participation", "participation_decline")
    table = rows(analysis.tables["cells"])
    assert "participation_decline_difference" in table[0]
    assert {path.name for path in analysis.figures} >= {
        "across_participation.png",
        "across_participation_decline.png",
    }


def test_metrics_across_cells_must_be_metrics() -> None:
    design = Design(conditions=("a",), grid=(), cells=((),), runs=())
    metric = RunValue("x", "X.", "run", "x")
    with pytest.raises(AnalysisError, match="metrics across cells are not metrics: y"):
        analyze(design, {}, [metric], across_cells=("y",))


def test_a_model_declares_its_metrics_across_cells() -> None:
    assert GASP.across_cells() == ("participation", "participation_decline")
    assert TOY.across_cells() == ("consultations",)
    with pytest.raises(ValueError, match="is not one of its metrics with one value per run"):
        ModelDefinition(
            name="bad",
            schema=GASP.schema,
            registry=GASP.registry,
            build=GASP.build,
            summaries=GASP.summaries,
            metrics=GASP.metrics,
            cell_metrics=("expression_rate",),
        )


def test_figures_need_nothing_across_cells_without_metric(tmp_path: Path) -> None:
    analysis = analyze_experiment(TOY, toy(tmp_path, "grid: {n_agents: [3, 4]}\n"), clock=clock)
    bare = type(analysis.result)(
        **{
            **{name: getattr(analysis.result, name) for name in analysis.result.__slots__},
            "across_cells": (),
        }
    )
    files = draw_figures(bare, tmp_path / "figures", None, "png")
    assert not any(path.name.startswith("across_") for path in files)


def test_labels_of_linked_values_are_placed_in_order(tmp_path: Path) -> None:
    grid = (
        "grid:\n  pace:\n    labels: [slow, fast]\n"
        "    set: [{window_hours: 1.0}, {window_hours: 0.5}]\n"
    )
    analysis = analyze_experiment(TOY, toy(tmp_path, grid), clock=clock)
    assert [row["pace"] for row in rows(analysis.tables["cells"])] == ["slow", "fast"]
    assert "across_consultations.png" in {path.name for path in analysis.figures}


def test_maps_with_a_constant_baseline_and_missing_values(tmp_path: Path) -> None:
    experiment = (
        "name: gasp\nbase: base.yaml\nseeds: [1, 2]\n"
        "conditions: {control: {proxy: none}, gasp: {}}\n"
        "grid:\n  proxy.trigger.threshold: [0.25, 0.75]\n  reactions.courage.weight: [0.1, 0.4]\n"
    )
    folder = run(tmp_path, GASP, experiment, "preset: article\nseed: 42\nhours: 1\nteam_size: 3\n")
    analysis = analyze_experiment(GASP, folder, clock=clock)
    table = rows(analysis.tables["cells"])
    # The control condition is the same in every cell; one time window gives no decline.
    assert len({row["participation_baseline"] for row in table}) == 1
    assert {row["participation_decline_baseline"] for row in table} == {""}
    assert {path.name for path in analysis.figures} >= {
        "map_participation_gasp.png",
        "map_participation_decline_gasp.png",
    }


def gasp_members(tmp_path: Path, analysis: str = "", conditions: str = "") -> Path:
    """A GASP experiment whose members have a Big Five profile, on a grid of two cells."""
    experiment = (
        "name: gasp\nbase: base.yaml\nseeds: [1, 2]\n"
        f"conditions: {{control: {{proxy: none}}, gasp: {{}}{conditions}}}\n"
        "grid: {reactions.courage.weight: [0.2, 0.4]}\n"
        "recording: {window_hours: 0.5}\n" + analysis
    )
    base = "preset: article\nseed: 42\nhours: 3\nteam_size: 4\npersonality: big_five\n"
    return run(tmp_path, GASP, experiment, base)


def test_cells_are_compared_with_a_declared_reference_cell(tmp_path: Path) -> None:
    folder = gasp_members(tmp_path, "analysis: {reference_cell: {reactions.courage.weight: 0.2}}\n")
    analysis = analyze_experiment(GASP, folder, figures=False, clock=clock)
    assert analysis.changed == ("figures",)
    assert analysis.result.reference_cell == 0
    table = rows(analysis.tables["cell_differences"])
    assert list(table[0])[:8] == [
        "cell",
        "reactions.courage.weight",
        "reference_cell",
        "condition",
        "metric",
        "comparison",
        "baseline",
        "pairs",
    ]
    assert [(row["condition"], row["metric"], row["comparison"]) for row in table] == [
        ("control", "participation", "level"),
        ("gasp", "participation", "level"),
        ("gasp", "participation", "gain"),
        ("control", "participation_decline", "level"),
        ("gasp", "participation_decline", "level"),
        ("gasp", "participation_decline", "gain"),
    ]
    assert {
        (row["cell"], row["reactions.courage.weight"], row["reference_cell"]) for row in table
    } == {("1", "0.4", "0")}
    # The control condition has no proxy: its runs are the same in both cells.
    control = table[0]
    assert (control["pairs"], control["difference"], control["baseline"]) == ("2", "0.0", "")
    gain = table[2]
    level = table[1]
    assert gain["baseline"] == "control"
    assert float(gain["difference"]) == pytest.approx(float(level["difference"]))
    assert {row["decline_start_hours"] for row in table} == {""}
    manifest = json.loads((analysis.path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["reference_cell"] == {
        "cell": 0,
        "values": {"reactions.courage.weight": "0.2"},
    }
    assert "comparison" in manifest["tables"]["cell_differences"]["columns"]


def test_the_reference_cell_and_the_decline_can_be_changed_after_the_runs(tmp_path: Path) -> None:
    folder = gasp_members(tmp_path)
    analysis = analyze_experiment(
        GASP,
        folder,
        figures=False,
        reference_cell={"reactions.courage.weight": 0.4},
        decline_start_hours=1.0,
        clock=clock,
    )
    assert analysis.changed == ("figures", "decline_start_hours", "reference_cell")
    assert analysis.result.reference_cell == 1
    table = rows(analysis.tables["cell_differences"])
    assert {row["cell"] for row in table} == {"0"}
    assert {row["decline_start_hours"] for row in table} == {"1.0"}
    manifest = json.loads((analysis.path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["decline_start_hours"] == 1.0
    with pytest.raises(AnalysisError, match=r"'reactions\.courage\.weight' has no value 0\.3"):
        analyze_experiment(GASP, folder, reference_cell={"reactions.courage.weight": 0.3})
    with pytest.raises(AnalysisError, match="decline_start_hours: Input should be greater than 0"):
        analyze_experiment(GASP, folder, decline_start_hours=0.0)
