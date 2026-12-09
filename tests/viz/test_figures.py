"""Figures of the analysis (ADR-0024)."""

from collections.abc import Callable
from pathlib import Path

import pytest

from gasp_sim.analysis.core import AnalysisResult, Design, RunInfo, analyze
from gasp_sim.analysis.metrics import PeriodMean, Ratio, RunTables
from gasp_sim.viz.figures import MAX_CONDITIONS, draw_figures

PART = PeriodMean("part", "Participation.", column="part", weight="updates", proportion=True)
PLAIN = PeriodMean("plain", "Not a proportion.", column="part", weight="updates")
RATE = Ratio("rate", "Rate.", "types", ("said",), ("decisions",), group="type", position="risk")
COUNT = Ratio(
    "count",
    "Count.",
    "types",
    ("said",),
    ("decisions",),
    group="type",
    position="risk",
    proportion=False,
)

type Values = Callable[[int, str, int], tuple[float | None, float | None, dict] | None]


def tables(first: float | None, second: float | None, types: dict) -> RunTables:
    whole = None if first is None or second is None else (first + second) / 2
    return RunTables(
        {
            "windows": [
                {"window": 0, "start_tick": 0, "part": first, "updates": 1},
                {"window": 1, "start_tick": 6, "part": second, "updates": 1},
            ],
            "run": [{"part": whole}],
            "types": [
                {"type": name, "said": said, "decisions": decisions, "risk": risk}
                for name, (said, decisions, risk) in types.items()
            ],
        }
    )


def make(
    conditions: tuple[str, ...],
    repetitions: int,
    values: Values,
    cells: int = 1,
    metrics: tuple = (PART, RATE),
    warmup_hours: float = 0.0,
) -> AnalysisResult:
    runs, found = [], {}
    for cell in range(cells):
        for repetition in range(repetitions):
            for condition in conditions:
                given = values(cell, condition, repetition)
                run_id = f"{condition}-{cell}-{repetition}"
                runs.append(
                    RunInfo(
                        run_id,
                        cell,
                        condition,
                        repetition,
                        repetition,
                        given is not None,
                        5 if given is not None else None,
                    )
                )
                if given is not None:
                    found[run_id] = tables(*given)
    grid = ("x",) if cells > 1 else ()
    design = Design(
        conditions, grid, tuple((str(cell),) if grid else () for cell in range(cells)), tuple(runs)
    )
    return analyze(design, found, list(metrics), warmup_hours=warmup_hours)


def usual(cell: int, condition: str, repetition: int) -> tuple:
    boost = 0.1 * (condition != "control") + 0.01 * repetition + 0.05 * cell
    types = {"low": (2 + repetition, 8, 0.1), "high": (1 + (condition != "control"), 8, 1.0)}
    return 0.3 + boost, 0.35 + boost, types


def names(files: tuple[Path, ...]) -> list[str]:
    return sorted(path.name for path in files)


def test_figures_of_a_grid_with_a_warmup(tmp_path: Path) -> None:
    result = make(("control", "gasp"), 3, usual, cells=2, warmup_hours=0.5)
    files = draw_figures(result, tmp_path / "figures", "part", "png")
    assert names(files) == sorted(
        f"{name}_c0{cell}.png"
        for cell in (0, 1)
        for name in ("curves", "distribution", "differences", "rate_by_group")
    )
    assert all(path.stat().st_size > 1000 for path in files)


def test_figures_of_a_single_condition(tmp_path: Path) -> None:
    result = make(("control",), 3, usual)
    # Nothing to compare: curves and distribution only.
    assert names(draw_figures(result, tmp_path, "part", "png")) == [
        "curves.png",
        "distribution.png",
    ]


def test_without_primary_metric_there_are_no_curves(tmp_path: Path) -> None:
    result = make(("control", "gasp"), 2, usual, metrics=(PART, COUNT))
    assert names(draw_figures(result, tmp_path, None, "svg")) == [
        "count_by_group.svg",
        "differences.svg",
    ]


def test_conditions_without_values(tmp_path: Path) -> None:
    def values(cell: int, condition: str, repetition: int) -> tuple | None:
        if condition == "failed":
            return None
        if condition == "empty":
            return None, None, {"low": (0, 0, 0.1)}
        return usual(cell, condition, repetition)

    result = make(("control", "gasp", "empty", "failed"), 1, values)
    # One repetition: no interval, only means; empty conditions are left out of figures.
    files = draw_figures(result, tmp_path, "part", "png")
    assert "curves.png" in names(files)
    assert "distribution.png" in names(files)


def test_a_metric_without_any_value_has_no_distribution(tmp_path: Path) -> None:
    def values(cell: int, condition: str, repetition: int) -> tuple:
        return None, None, {"low": (0, 0, 0.1)}

    result = make(("control", "gasp"), 2, values)
    files = names(draw_figures(result, tmp_path, "part", "png"))
    assert "distribution.png" not in files
    assert "curves.png" not in files
    # The groups exist but have no pair: the figure is drawn, without legend.
    assert "rate_by_group.png" in files


def test_at_most_eight_conditions_are_drawn(tmp_path: Path) -> None:
    conditions = tuple(f"c{index}" for index in range(MAX_CONDITIONS + 2))
    result = make(conditions, 2, lambda cell, condition, repetition: usual(cell, "x", repetition))
    files = draw_figures(result, tmp_path, "part", "png")
    assert "differences.png" in names(files)


@pytest.mark.parametrize("figure_format", ["png", "svg", "pdf"])
def test_figures_are_the_same_every_time(tmp_path: Path, figure_format: str) -> None:
    result = make(("control", "gasp"), 3, usual)
    first = draw_figures(result, tmp_path / "a", "part", figure_format)
    second = draw_figures(result, tmp_path / "b", "part", figure_format)
    for one, other in zip(first, second, strict=True):
        assert one.read_bytes() == other.read_bytes(), one.name


def test_a_single_condition_with_a_warmup(tmp_path: Path) -> None:
    result = make(("control",), 2, usual, warmup_hours=0.5)
    assert names(draw_figures(result, tmp_path, "part", "png")) == [
        "curves.png",
        "distribution.png",
    ]


def test_metrics_that_are_not_proportions_have_no_log_odds_panel(tmp_path: Path) -> None:
    result = make(("control", "gasp"), 2, usual, metrics=(PART, PLAIN))
    assert "differences.png" in names(draw_figures(result, tmp_path, "plain", "png"))


def test_a_primary_metric_without_curve(tmp_path: Path) -> None:
    result = make(("control", "gasp"), 2, usual, metrics=(RATE,))
    assert "curves.png" not in names(draw_figures(result, tmp_path, "rate", "png"))


def test_conditions_compared_with_a_baseline_without_values(tmp_path: Path) -> None:
    def values(cell: int, condition: str, repetition: int) -> tuple:
        if condition == "control":
            return None, None, {"low": (0, 0, 0.1)}
        return usual(cell, condition, repetition)

    result = make(("control", "gasp"), 2, values)
    assert "curves.png" in names(draw_figures(result, tmp_path, "part", "png"))
