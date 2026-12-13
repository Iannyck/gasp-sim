"""Choice of the reference cell of a grid (ADR-0026)."""

import pytest

from gasp_sim.analysis.cells import find_reference_cell, matches
from gasp_sim.analysis.core import AnalysisError

AXES = ("courage", "frame")
CELLS = (
    ("0.2", "fast"),
    ("0.2", "slow"),
    ("0.4", "fast"),
    ("0.4", "slow"),
)


@pytest.mark.parametrize(
    ("text", "wanted", "same"),
    [
        ("2", 2, True),
        ("2", 2.0, True),
        ("2.0", 2, True),
        ("0.5", 0.5, True),
        ("0.5", 0.4, False),
        ("2", "2", True),
        ("2.0", "2", False),
        ("30 min", "30 min", True),
        ("true", True, True),
        ("1", True, False),
        ("true", 1, False),
        ("fast", 1, False),
    ],
)
def test_values_are_matched_as_written_in_the_runs(text: str, wanted: object, same: bool) -> None:
    assert matches(text, wanted) is same  # type: ignore[arg-type]


def test_the_reference_cell_is_found_by_its_values() -> None:
    assert find_reference_cell(AXES, CELLS, {"courage": 0.4, "frame": "fast"}) == 2
    assert find_reference_cell(AXES, CELLS, {"courage": "0.2", "frame": "slow"}) == 1


def test_an_axis_with_a_single_value_may_be_left_out() -> None:
    cells = (("1", "a"), ("1", "b"))
    assert find_reference_cell(("x", "y"), cells, {"y": "b"}) == 1
    assert find_reference_cell(("x", "y"), cells, {"x": 1, "y": "a"}) == 0


@pytest.mark.parametrize(
    ("axes", "cells", "wanted", "message"),
    [
        ((), ((),), {"x": 1}, "the experiment has no grid"),
        (AXES, CELLS, {"speed": 1}, r"'speed' is not an axis of the grid \(courage, frame\)"),
        (AXES, CELLS, {"courage": 0.2}, "every axis that varies; missing: frame"),
        (AXES, CELLS, {"courage": 0.3, "frame": "fast"}, r"no value 0.3 \(values: 0.2, 0.4\)"),
        (("x",), (("1",), ("1.0",)), {"x": 1}, "2 cells have these values"),
    ],
)
def test_a_reference_cell_that_names_no_cell(
    axes: tuple[str, ...], cells: tuple[tuple[str, ...], ...], wanted: dict, message: str
) -> None:
    with pytest.raises(AnalysisError, match=f"reference_cell: .*{message}"):
        find_reference_cell(axes, cells, wanted)
