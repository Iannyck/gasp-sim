"""Figures of the analysis of an experiment (ADR-0024).

For every cell of the grid (one set of files per cell when there is a grid):

- ``curves.<format>``: the primary metric per time window, mean of every condition with
  its 95 % interval, and below it the paired difference from the baseline;
- ``distribution.<format>``: the primary metric per run, one histogram per condition
  (comparable to the distributions shown in the article);
- ``differences.<format>``: the paired difference between every condition and the
  baseline, for every metric with a single value and at least one pair, on the scale of
  the metric and, for proportions, in log-odds;
- ``<metric>_by_group.<format>``: for metrics per group placed on an axis (the expression
  rate per message type, placed by social risk), the paired difference per group, on both
  scales.

Across the cells of a grid, for every metric compared across cells (ADR-0025):

- with one axis that varies, ``across_<metric>.<format>``: the mean of every condition and
  the paired difference from the baseline, along the values of the axis;
- with two axes or more, ``map_<metric>_<condition>.<format>``: two maps over the first two
  axes that vary, the mean of the baseline and the paired difference of the condition, one
  file per combination of the other axes (suffix ``_kNN``). The values are written in the
  squares: maps show continuous values, with no threshold that would draw regions.

Figures are drawn with matplotlib's object interface, without ``pyplot``: no global state,
no window, no backend to choose. Files do not record a date or the software, so that the
same analysis gives the same files. Colors follow a fixed order of eight hues checked for
color-blind readers; every series also has its name in a legend.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

import matplotlib as mpl
import numpy as np
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap, to_rgb
from matplotlib.figure import Figure
from matplotlib.layout_engine import ConstrainedLayoutEngine
from matplotlib.ticker import MaxNLocator

from gasp_sim.analysis.core import AnalysisResult, PairedRow
from gasp_sim.analysis.stats import CONFIDENCE

__all__ = ["MAX_CONDITIONS", "SERIES", "draw_figures"]

#: Colors of the conditions, in this order (never cycled).
SERIES = (
    "#257de0",
    "#f47230",
    "#00b894",
    "#f2a600",
    "#ee7fac",
    "#008a17",
    "#6a4ce2",
    "#ec4647",
)

#: Conditions drawn at most; the tables hold every condition.
MAX_CONDITIONS = len(SERIES)

_TEXT = "#191919"
_SECONDARY = "#666666"
_GRID = "#e7e7e7"
_AXIS = "#c2c2c2"
_WIDTH = 7.0
_DPI = 200

_STYLE: dict[Any, Any] = {
    "font.size": 9,
    "axes.edgecolor": _AXIS,
    "axes.labelcolor": _SECONDARY,
    "axes.titlecolor": _TEXT,
    "axes.titlesize": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": _GRID,
    "grid.linewidth": 0.6,
    "xtick.color": _SECONDARY,
    "ytick.color": _SECONDARY,
    "legend.frameon": False,
    "legend.fontsize": 8,
    "lines.linewidth": 2.0,
    "svg.hashsalt": "gasp-sim",
    "pdf.fonttype": 42,
}

_METADATA: dict[str, dict[str, Any]] = {
    "png": {"Software": None},
    "svg": {"Date": None, "Creator": None},
    "pdf": {"Creator": None, "Producer": None, "CreationDate": None},
}

#: Sequential ramp (one hue, light to dark) for the levels of the maps.
_SEQUENTIAL = LinearSegmentedColormap.from_list(
    "gasp_sequential", ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]
)
#: Diverging ramp (blue above 0, red below, neutral gray at 0) for the differences.
_DIVERGING = LinearSegmentedColormap.from_list(
    "gasp_diverging", ["#a32a2b", "#ec4647", "#f5aeae", "#efefef", "#9dc8f7", "#257de0", "#0e3d7e"]
)
_MISSING = "#f7f7f7"
_MAP_CAVEAT = (
    "Means over the runs; cells.csv gives their 95% Student intervals, which measure the "
    "Monte Carlo uncertainty under the assumptions of the model."
)

_CAVEAT = (
    f"Intervals: {CONFIDENCE:.0%} Student; they measure the Monte Carlo uncertainty under "
    "the assumptions of the model."
)


@contextmanager
def _style() -> Iterator[None]:
    with mpl.rc_context(_STYLE):
        yield


def draw_figures(
    result: AnalysisResult, directory: Path, primary: str | None, figure_format: str
) -> tuple[Path, ...]:
    """Draw the figures of an analysis in ``directory`` and return their files.

    Parameters
    ----------
    result : AnalysisResult
        The analysis.
    directory : Path
        Directory of the figures; it is created.
    primary : str or None
        Metric of the curves and distributions; ``None`` draws neither.
    figure_format : {"png", "svg", "pdf"}
        Format of the files.
    """
    directory.mkdir(parents=True, exist_ok=True)
    cells = result.design.cells
    width = max(2, len(str(len(cells) - 1)))
    conditions = result.design.conditions[:MAX_CONDITIONS]
    colors = dict(zip(result.design.conditions, SERIES, strict=False))
    files: list[Path] = []
    with _style():
        for cell in range(len(cells)):
            suffix = "" if len(cells) == 1 else f"_c{cell:0{width}d}"
            context = _cell_label(result, cell)
            figures = []
            if primary is not None:
                figures.append(("curves", _curves(result, cell, primary, conditions, colors)))
                figures.append(
                    ("distribution", _distribution(result, cell, primary, conditions, colors))
                )
            figures.append(("differences", _differences(result, cell, conditions, colors)))
            for metric, positions in result.positions.items():
                figures.append(
                    (
                        f"{metric}_by_group",
                        _by_group(result, cell, metric, positions, conditions, colors),
                    )
                )
            for name, figure in figures:
                if figure is None:
                    continue
                _margins(figure, context)
                path = directory / f"{name}{suffix}.{figure_format}"
                _freeze_layout(figure)
                figure.savefig(
                    path,
                    format=figure_format,
                    dpi=_DPI,
                    metadata=_METADATA[figure_format],
                    facecolor="white",
                )
                files.append(path)
        for name, figure in _across_cells(result, conditions, colors):
            _margins(figure, "")
            path = directory / f"{name}.{figure_format}"
            _freeze_layout(figure)
            figure.savefig(
                path,
                format=figure_format,
                dpi=_DPI,
                metadata=_METADATA[figure_format],
                facecolor="white",
            )
            files.append(path)
    return tuple(files)


# --------------------------------------------------------------------------- across cells


def _number_or_none(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def _across_cells(
    result: AnalysisResult, conditions: Sequence[str], colors: dict[str, str]
) -> Iterator[tuple[str, Figure]]:
    """Figures across the cells of the grid (ADR-0025), with their names."""
    design = result.design
    if not design.grid or len(design.cells) < 2 or not result.across_cells:
        return
    levels = [
        list(dict.fromkeys(cell[axis] for cell in design.cells)) for axis in range(len(design.grid))
    ]
    varying = [axis for axis, found in enumerate(levels) if len(found) > 1]
    if not varying:
        return
    means = {
        (row.cell, row.condition, row.metric): row.values for row in result.means if row.group == ""
    }
    paired = {
        (row.cell, row.condition, row.metric): row for row in result.paired if row.group == ""
    }
    compared = [condition for condition in conditions if condition != result.baseline]
    if len(varying) == 1:
        axis = varying[0]
        for metric in result.across_cells:
            yield (
                f"across_{metric}",
                _along(result, metric, axis, levels[axis], conditions, colors, means, paired),
            )
        return
    rows, columns, others = varying[0], varying[1], varying[2:]
    combinations = list(itertools.product(*(levels[axis] for axis in others)))
    width = max(2, len(str(len(combinations) - 1)))
    for metric in result.across_cells:
        for condition in compared:
            for index, combination in enumerate(combinations):
                suffix = "" if len(combinations) == 1 else f"_k{index:0{width}d}"
                fixed = dict(zip(others, combination, strict=True))
                yield (
                    f"map_{metric}_{condition}{suffix}",
                    _map(result, metric, condition, (rows, columns), levels, fixed, means, paired),
                )


def _along(
    result: AnalysisResult,
    metric: str,
    axis: int,
    values: Sequence[str],
    conditions: Sequence[str],
    colors: dict[str, str],
    means: Mapping[tuple[int, str, str], Any],
    paired: Mapping[tuple[int, str, str], PairedRow],
) -> Figure:
    """Mean of every condition and paired difference along the only axis that varies."""
    design = result.design
    numbers = [_number_or_none(value) for value in values]
    numeric = all(number is not None for number in numbers)
    positions = (
        [float(number) for number in numbers if number is not None]
        if numeric
        else [float(index) for index in range(len(values))]
    )
    where = {cell[axis]: index for index, cell in enumerate(design.cells)}
    figure = Figure(figsize=(_WIDTH, 5.2), layout="constrained")
    top, bottom = figure.subplots(2, 1, sharex=True, height_ratios=(3, 2))
    compared = False
    for condition in conditions:
        found = [means.get((where[value], condition, metric)) for value in values]
        _points(top, positions, found, colors[condition], condition)
        if condition == result.baseline:
            continue
        differences = [paired.get((where[value], condition, metric)) for value in values]
        compared |= any(row is not None and row.difference.mean is not None for row in differences)
        _points(
            bottom,
            positions,
            [None if row is None else row.difference for row in differences],
            colors[condition],
            condition,
        )
    if not compared:
        # A metric without value in the baseline, such as the exposure to the proxy
        # against a condition without proxy (ADR-0027): say so rather than draw nothing.
        _no_value(bottom, metric, result.baseline)
    name = design.grid[axis]
    top.set_title(f"{metric} across the values of {name}, by condition")
    top.set_ylabel(f"Mean {metric}")
    top.legend(loc="best")
    bottom.axhline(0, color=_AXIS, linewidth=1)
    bottom.set_ylabel(f"Difference from {result.baseline}")
    bottom.set_xlabel(name)
    if not numeric:
        bottom.set_xticks(positions, list(values))
    _caveat(figure)
    return figure


def _points(
    axes: Axes, positions: Sequence[float], found: Sequence[Any], color: str, label: str
) -> None:
    """Means with their intervals, joined by a line; missing values are skipped."""
    kept = [
        (position, summary)
        for position, summary in zip(positions, found, strict=True)
        if summary is not None and summary.mean is not None
    ]
    if not kept:
        return
    xs = [position for position, _ in kept]
    ys = [summary.mean for _, summary in kept]
    low = [
        summary.mean - (summary.low if summary.low is not None else summary.mean)
        for _, summary in kept
    ]
    high = [
        (summary.high if summary.high is not None else summary.mean) - summary.mean
        for _, summary in kept
    ]
    axes.errorbar(
        xs, ys, yerr=[low, high], color=color, label=label, marker="o", markersize=5, capsize=3
    )


def _map(
    result: AnalysisResult,
    metric: str,
    condition: str,
    axes_of_map: tuple[int, int],
    levels: Sequence[Sequence[str]],
    fixed: Mapping[int, str],
    means: Mapping[tuple[int, str, str], Any],
    paired: Mapping[tuple[int, str, str], PairedRow],
) -> Figure:
    """Two maps over two axes: the mean of the baseline and the paired difference."""
    design = result.design
    rows, columns = axes_of_map
    index = {cell: number for number, cell in enumerate(design.cells)}
    level = np.full((len(levels[rows]), len(levels[columns])), np.nan)
    difference = np.full_like(level, np.nan)
    for cell, number in index.items():
        if any(cell[axis] != value for axis, value in fixed.items()):
            continue
        row, column = levels[rows].index(cell[rows]), levels[columns].index(cell[columns])
        summary = means.get((number, result.baseline, metric))
        if summary is not None and summary.mean is not None:
            level[row, column] = summary.mean
        pair = paired.get((number, condition, metric))
        if pair is not None and pair.difference.mean is not None:
            difference[row, column] = pair.difference.mean
    shown = result.baseline
    if not np.isfinite(level).any():
        # No value in the baseline (ADR-0027): the left map shows the condition itself.
        shown = condition
        for cell, number in index.items():
            if any(cell[axis] != value for axis, value in fixed.items()):
                continue
            summary = means.get((number, condition, metric))
            if summary is not None and summary.mean is not None:
                level[levels[rows].index(cell[rows]), levels[columns].index(cell[columns])] = (
                    summary.mean
                )
    height = min(9.0, 2.4 + 0.42 * len(levels[rows]))
    figure = Figure(figsize=(_WIDTH, height), layout="constrained")
    left, right = figure.subplots(1, 2)
    finite = level[np.isfinite(level)]
    _heatmap(
        figure,
        left,
        level,
        _SEQUENTIAL,
        (float(finite.min()), float(finite.max())) if finite.size else (0.0, 1.0),
        f"Mean of {shown}",
        "{:.3f}",
    )
    spread = float(np.nanmax(np.abs(difference))) if np.isfinite(difference).any() else 0.0
    # All differences 0 (a condition identical to the baseline): any scale shows gray.
    spread = spread if spread > 0 else 1.0
    _heatmap(
        figure,
        right,
        difference,
        _DIVERGING,
        (-spread, spread),
        f"{condition} - {result.baseline} (paired)",
        "{:+.3f}",
    )
    if shown != result.baseline:
        _no_value(right, metric, result.baseline)
    for axes in (left, right):
        axes.set_xticks(range(len(levels[columns])), list(levels[columns]))
        axes.set_yticks(range(len(levels[rows])), list(levels[rows]))
        axes.set_xlabel(design.grid[columns])
        axes.grid(False)
    left.set_ylabel(design.grid[rows])
    right.tick_params(labelleft=False)
    title = (
        f"{metric}: {result.baseline}, and {condition} against {result.baseline}"
        if shown == result.baseline
        else f"{metric}: {condition} (no value in {result.baseline})"
    )
    if fixed:
        title += "\n" + ", ".join(f"{design.grid[axis]} = {value}" for axis, value in fixed.items())
    figure.suptitle(title, color=_TEXT)
    _caveat(figure, _MAP_CAVEAT)
    return figure


def _no_value(axes: Axes, metric: str, baseline: str) -> None:
    """Write in a panel that a metric has no value in the baseline, hence no difference."""
    axes.text(
        0.5,
        0.5,
        f"No difference:\n{metric} has no value\nin {baseline}",
        transform=axes.transAxes,
        ha="center",
        va="center",
        color=_TEXT,
        bbox={"facecolor": "white", "edgecolor": "none"},
    )


def _heatmap(
    figure: Figure,
    axes: Axes,
    values: Any,
    colormap: LinearSegmentedColormap,
    limits: tuple[float, float],
    label: str,
    pattern: str,
) -> None:
    low, high = limits
    if high - low < 1e-9 * max(1.0, abs(high)):
        # The same value everywhere (a baseline that the grid does not change): a scale
        # around it, rather than one spanning a rounding error.
        margin = max(0.01, 0.1 * abs(high))
        low, high = low - margin, high + margin
    shown = colormap.with_extremes(bad=_MISSING)
    image = axes.imshow(values, cmap=shown, vmin=low, vmax=high, aspect="auto", origin="lower")
    for (row, column), value in np.ndenumerate(values):
        if not np.isfinite(value):
            axes.text(column, row, "-", ha="center", va="center", color=_SECONDARY, fontsize=8)
            continue
        red, green, blue = to_rgb(shown((value - low) / (high - low)))
        light = 0.2126 * red + 0.7152 * green + 0.0722 * blue > 0.5
        axes.text(
            column,
            row,
            pattern.format(value),
            ha="center",
            va="center",
            color=_TEXT if light else "white",
            fontsize=8,
        )
    axes.set_title(label)
    bar = figure.colorbar(image, ax=axes, shrink=0.9)
    bar.formatter.set_useOffset(False)  # type: ignore[attr-defined]
    bar.update_ticks()


def _freeze_layout(figure: Figure) -> None:
    """Lay the figure out once, round the positions of its axes, and keep them.

    The constrained layout depends on measures of text that can differ in the last
    digits from one figure to the next within a process (state of the font objects of
    matplotlib), so that two analyses could give files that differ by 1e-10 of a point.
    Rounding the positions to 1e-6 of the figure keeps the files identical.
    """
    figure.draw_without_rendering()
    for axes in figure.axes:
        box = axes.get_position()
        axes.set_position(
            (round(box.x0, 6), round(box.y0, 6), round(box.width, 6), round(box.height, 6))
        )
    figure.set_layout_engine("none")


def _cell_label(result: AnalysisResult, cell: int) -> str:
    grid = result.design.grid
    if not grid:
        return ""
    values = ", ".join(
        f"{path} = {value}" for path, value in zip(grid, result.design.cells[cell], strict=True)
    )
    return f"Cell {cell}: {values}"


def _margins(figure: Figure, context: str) -> None:
    """Keep room for the note at the bottom and, with a grid, the cell at the top."""
    height = figure.get_figheight()
    bottom = 0.25 / height
    top = 0.25 / height if context and not figure.get_suptitle() else 0.0
    # Every figure of this module is created with layout="constrained".
    engine = cast(ConstrainedLayoutEngine, figure.get_layout_engine())
    engine.set(rect=(0, bottom, 1, 1 - bottom - top))
    if not context:
        return
    title = figure.get_suptitle()
    if title:
        figure.suptitle(f"{context}\n{title}", color=_TEXT)
    else:
        figure.text(0.01, 0.995, context, ha="left", va="top", color=_SECONDARY)


def _caveat(figure: Figure, text: str = _CAVEAT) -> None:
    figure.text(0.01, 0.005, text, ha="left", va="bottom", color=_SECONDARY, fontsize=7)


def _curves(
    result: AnalysisResult,
    cell: int,
    metric: str,
    conditions: Sequence[str],
    colors: dict[str, str],
) -> Figure | None:
    rows = [
        row
        for row in result.curves
        if row.cell == cell and row.metric == metric and row.values.mean is not None
    ]
    if not rows:
        return None
    compared = len(conditions) > 1
    figure = Figure(figsize=(_WIDTH, 5.2 if compared else 3.4), layout="constrained")
    if compared:
        top, bottom = figure.subplots(2, 1, sharex=True, height_ratios=(3, 2))
    else:
        top, bottom = figure.subplots(1, 1), None
    for condition in conditions:
        points = [row for row in rows if row.condition == condition]
        if not points:
            continue
        hours = [row.start_hours for row in points]
        top.plot(
            hours, [row.values.mean for row in points], color=colors[condition], label=condition
        )
        _band(top, hours, [(row.values.low, row.values.high) for row in points], colors[condition])
        if bottom is not None and condition != result.baseline:
            kept = [row for row in points if row.difference and row.difference.mean is not None]
            if kept:
                times = [row.start_hours for row in kept]
                bottom.plot(
                    times,
                    [row.difference.mean for row in kept if row.difference],
                    color=colors[condition],
                    label=condition,
                )
                _band(
                    bottom,
                    times,
                    [(row.difference.low, row.difference.high) for row in kept if row.difference],
                    colors[condition],
                )
    top.set_title(f"{metric} per time window, by condition")
    top.set_ylabel(f"Mean {metric}")
    top.legend(loc="best")
    last = bottom if bottom is not None else top
    last.set_xlabel("Start of the time window (working hours from the start of the run)")
    if bottom is not None:
        bottom.axhline(0, color=_AXIS, linewidth=1)
        bottom.set_ylabel(f"Difference from {result.baseline}")
    if result.warmup_hours > 0:
        for axes in (top, bottom):
            if axes is not None:
                axes.axvspan(0, result.warmup_hours, color=_GRID, alpha=0.6, linewidth=0)
        top.text(
            result.warmup_hours,
            top.get_ylim()[1],
            " warm-up excluded",
            ha="right",
            va="top",
            color=_SECONDARY,
            fontsize=7,
        )
    _caveat(figure)
    return figure


def _band(
    axes: Axes,
    hours: Sequence[float],
    bounds: Sequence[tuple[float | None, float | None]],
    color: str,
) -> None:
    low = [np.nan if bound[0] is None else bound[0] for bound in bounds]
    high = [np.nan if bound[1] is None else bound[1] for bound in bounds]
    axes.fill_between(hours, low, high, color=color, alpha=0.15, linewidth=0)


def _distribution(
    result: AnalysisResult,
    cell: int,
    metric: str,
    conditions: Sequence[str],
    colors: dict[str, str],
) -> Figure | None:
    values = {
        condition: [
            row.value
            for row in result.run_values
            if row.run.cell == cell
            and row.run.condition == condition
            and row.metric == metric
            and row.value is not None
        ]
        for condition in conditions
    }
    every = [value for found in values.values() for value in found]
    if not every:
        return None
    edges = np.histogram_bin_edges(every, bins=min(40, max(10, len(every) // 10)))
    figure = Figure(figsize=(_WIDTH, 3.6), layout="constrained")
    axes = figure.subplots()
    for condition, found in values.items():
        if not found:
            continue
        mean = float(np.mean(found))
        axes.hist(
            found,
            bins=edges.tolist(),
            histtype="step",
            linewidth=2,
            color=colors[condition],
            label=f"{condition} (mean {mean:.3f}, {len(found)} runs)",
        )
    axes.set_title(f"{metric} per run, by condition")
    axes.set_xlabel(metric)
    axes.set_ylabel("Runs")
    axes.yaxis.set_major_locator(MaxNLocator(integer=True))
    axes.legend(loc="best")
    _caveat_runs(figure)
    return figure


def _caveat_runs(figure: Figure) -> None:
    figure.text(
        0.01,
        0.005,
        "One value per run; the runs of a repetition share their seed.",
        ha="left",
        va="bottom",
        color=_SECONDARY,
        fontsize=7,
    )


def _differences(
    result: AnalysisResult,
    cell: int,
    conditions: Sequence[str],
    colors: dict[str, str],
) -> Figure | None:
    compared = [condition for condition in conditions if condition != result.baseline]
    single = [info.name for info in result.metrics if _single(result, cell, info.name)]
    if not compared or not single:
        return None
    proportions = {info.name for info in result.metrics if info.proportion}
    figure = Figure(
        figsize=(_WIDTH, 0.55 + 0.75 * len(single) + 0.18 * len(compared) * len(single)),
        layout="constrained",
    )
    grid = figure.subplots(len(single), 2, squeeze=False)
    for index, metric in enumerate(single):
        rows = {
            row.condition: row
            for row in result.paired
            if row.cell == cell and row.metric == metric and row.group == ""
        }
        for column, scale in enumerate(("difference", "logodds")):
            axes = grid[index][column]
            if scale == "logodds" and metric not in proportions:
                axes.set_axis_off()
                continue
            _intervals(axes, rows, compared, colors, scale)
            axes.set_title(metric if column == 0 else "in log-odds", loc="left")
    figure.suptitle(
        f"Paired differences: condition - {result.baseline}\n"
        "on the scale of each metric; proportions also in log-odds",
        color=_TEXT,
    )
    _caveat(figure)
    return figure


def _single(result: AnalysisResult, cell: int, metric: str) -> bool:
    """Whether a metric has one value per run and at least one pair in this cell.

    A metric without pair (no value in the baseline, such as the exposure to the proxy
    against a condition without proxy, ADR-0027) is not drawn.
    """
    rows = [row for row in result.paired if row.cell == cell and row.metric == metric]
    return {row.group for row in rows} == {""} and any(row.difference.count for row in rows)


def _intervals(
    axes: Axes,
    rows: dict[str, PairedRow],
    compared: Sequence[str],
    colors: dict[str, str],
    scale: str,
) -> None:
    for position, condition in enumerate(compared):
        row = rows.get(condition)
        summary = (
            None if row is None else (row.difference if scale == "difference" else row.logodds)
        )
        if summary is None or summary.mean is None:
            continue
        if summary.low is not None and summary.high is not None:
            axes.plot([summary.low, summary.high], [position, position], color=colors[condition])
        axes.plot(
            [summary.mean],
            [position],
            marker="o",
            markersize=6,
            color=colors[condition],
            markeredgecolor="white",
            markeredgewidth=1.5,
            linestyle="none",
        )
    axes.axvline(0, color=_AXIS, linewidth=1)
    axes.xaxis.set_major_locator(MaxNLocator(nbins=5))
    axes.set_yticks(range(len(compared)), compared)
    axes.set_ylim(len(compared) - 0.4, -0.6)  # the first condition at the top
    axes.grid(axis="y", visible=False)


def _by_group(
    result: AnalysisResult,
    cell: int,
    metric: str,
    positions: Mapping[str, float],
    conditions: Sequence[str],
    colors: dict[str, str],
) -> Figure | None:
    compared = [condition for condition in conditions if condition != result.baseline]
    rows = [row for row in result.paired if row.cell == cell and row.metric == metric]
    groups = sorted(
        {row.group for row in rows}, key=lambda group: (positions.get(group, 0.0), group)
    )
    if not compared or not groups:
        return None
    proportion = any(info.proportion for info in result.metrics if info.name == metric)
    columns = 2 if proportion else 1
    figure = Figure(figsize=(_WIDTH, 3.8), layout="constrained")
    panels = figure.subplots(1, columns, squeeze=False)[0]
    step = 0.7 / max(1, len(compared))
    labelled: set[tuple[int, str]] = set()
    for column, scale in enumerate(("difference", "logodds")[:columns]):
        axes = panels[column]
        for offset, condition in enumerate(compared):
            shift = (offset - (len(compared) - 1) / 2) * step
            for index, group in enumerate(groups):
                row = next(
                    (item for item in rows if item.condition == condition and item.group == group),
                    None,
                )
                summary = (
                    None
                    if row is None
                    else (row.difference if scale == "difference" else row.logodds)
                )
                if summary is None or summary.mean is None:
                    continue
                if summary.low is not None and summary.high is not None:
                    axes.plot(
                        [index + shift] * 2, [summary.low, summary.high], color=colors[condition]
                    )
                axes.plot(
                    [index + shift],
                    [summary.mean],
                    marker="o",
                    markersize=6,
                    color=colors[condition],
                    markeredgecolor="white",
                    markeredgewidth=1.5,
                    linestyle="none",
                    label=None if (column, condition) in labelled else condition,
                )
                labelled.add((column, condition))
        axes.axhline(0, color=_AXIS, linewidth=1)
        axes.set_xticks(
            range(len(groups)),
            [f"{group} ({positions.get(group, float('nan')):g})" for group in groups],
            rotation=30,
            ha="right",
        )
        axes.grid(axis="x", visible=False)
        axes.set_title(
            "Difference (scale of the metric)"
            if scale == "difference"
            else "Difference in log-odds"
        )
    panels[0].set_ylabel(f"{metric}: difference from {result.baseline}")
    if labelled:
        panels[0].legend(loc="best")
    info = next(item for item in result.metrics if item.name == metric)
    figure.suptitle(
        f"{metric} by {info.group or 'group'}, ordered by {info.position or 'position'} "
        "(in brackets): difference from " + result.baseline,
        color=_TEXT,
    )
    _caveat(figure)
    return figure
