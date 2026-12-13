"""Choice of the reference cell of a grid (ADR-0026).

The cells of a grid are compared with one *reference cell*, declared by the value of every
axis that varies (``reference_cell: {climate_weight: 0}``). The values are matched with
the values of the cells as written in ``runs.csv``: a number matches the same number
however it is written (``2`` and ``2.0``), a text matches the same text (the label of an
axis of linked values, or the value of the setting as written in ``runs.csv``).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from gasp_sim.analysis.core import AnalysisError
from gasp_sim.analysis.files import parse_value
from gasp_sim.analysis.metrics import Value

__all__ = ["find_reference_cell", "matches"]


def matches(text: str, wanted: Value) -> bool:
    """Whether the value of a cell written ``text`` in ``runs.csv`` is ``wanted``."""
    if isinstance(wanted, str):
        return text == wanted
    found = parse_value(text)
    if isinstance(wanted, bool) or isinstance(found, bool):
        return found is wanted
    if isinstance(wanted, int | float) and isinstance(found, int | float):
        return found == wanted
    return False


def find_reference_cell(
    axes: Sequence[str], cells: Sequence[Sequence[str]], wanted: Mapping[str, Value]
) -> int:
    """Return the index of the cell that has the values ``wanted``.

    Parameters
    ----------
    axes : sequence of str
        Axes of the grid, as named in ``runs.csv``.
    cells : sequence of sequence of str
        Values of every cell, axis by axis, as written in ``runs.csv``.
    wanted : mapping
        Value of the reference cell, by axis. Every axis with more than one value must be
        given; an axis with a single value may be left out.

    Raises
    ------
    AnalysisError
        If the experiment has no grid, an axis is unknown or missing, or no cell (or more
        than one) has these values.
    """
    if not axes:
        raise AnalysisError("reference_cell: the experiment has no grid")
    unknown = [name for name in wanted if name not in axes]
    if unknown:
        raise AnalysisError(
            f"reference_cell: {', '.join(map(repr, unknown))} is not an axis of the grid "
            f"({', '.join(axes)})"
        )
    varying = [name for index, name in enumerate(axes) if len({cell[index] for cell in cells}) > 1]
    missing = [name for name in varying if name not in wanted]
    if missing:
        raise AnalysisError(
            "reference_cell: give the value of every axis that varies; missing: "
            + ", ".join(missing)
        )
    for index, name in enumerate(axes):
        if name in wanted and not any(matches(cell[index], wanted[name]) for cell in cells):
            values = list(dict.fromkeys(cell[index] for cell in cells))
            raise AnalysisError(
                f"reference_cell: {name!r} has no value {wanted[name]!r} "
                f"(values: {', '.join(values)})"
            )
    found = [
        number
        for number, cell in enumerate(cells)
        if all(
            matches(cell[index], wanted[name]) for index, name in enumerate(axes) if name in wanted
        )
    ]
    if len(found) != 1:
        raise AnalysisError(
            f"reference_cell: {len(found)} cells have these values; give values that name "
            "exactly one cell"
        )
    return found[0]
