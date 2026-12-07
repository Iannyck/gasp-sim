"""The example runs give the reference results (non-regression, ADR-0019).

To update the references after a change that is meant to change the results, see
:mod:`tests.regression.reference_runs`.
"""

from pathlib import Path

import pytest
from tests.regression.reference_runs import (
    CASES,
    DATA,
    compared_files,
    differences,
    record,
    same_value,
)


@pytest.mark.parametrize("case", sorted(CASES))
def test_reference_run(case: str, tmp_path: Path) -> None:
    path = record(case, tmp_path)
    expected = DATA / case
    assert compared_files(path) == compared_files(expected)
    found = [
        difference
        for name in compared_files(expected)
        for difference in differences(expected / name, path / name, name)
    ]
    assert not found, (
        f"{len(found)} differences with the reference run {case!r}; first ones:\n"
        + "\n".join(found[:10])
        + "\nIf the change is meant, update the references: "
        "uv run python -m tests.regression.reference_runs"
    )


@pytest.mark.parametrize(
    ("expected", "actual", "same"),
    [
        ("3", "3", True),
        ("3", "4", False),
        ("3", "3.0", False),
        ("true", "false", False),
        ("generic", "generic", True),
        ("", "", True),
        ("", "0.1", False),
        ("0.1", "0.1000000000000001", True),
        ("0.1", "0.10000000001", False),
        ("0.0", "1e-300", False),
    ],
)
def test_values_are_compared_by_kind(expected: str, actual: str, same: bool) -> None:
    assert same_value(expected, actual) is same


def test_differences_are_described(tmp_path: Path) -> None:
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text("a,b\n1,0.5\n", encoding="utf-8")
    new.write_text("a,b\n2,0.5\n", encoding="utf-8")
    assert differences(old, new, "t.csv") == ["t.csv, row 1, column a: expected '1', got '2'"]
    new.write_text("a,c\n1,0.5\n", encoding="utf-8")
    assert differences(old, new, "t.csv")[0].startswith("t.csv: the columns differ")
    new.write_text("a,b\n1,0.5\n1,0.5\n", encoding="utf-8")
    assert differences(old, new, "t.csv") == ["t.csv: 1 rows expected, 2 found"]
    old_text, new_text = tmp_path / "old.yaml", tmp_path / "new.yaml"
    old_text.write_text("a: 1\n", encoding="utf-8")
    new_text.write_text("a: 2\n", encoding="utf-8")
    assert differences(old_text, new_text, "config.yaml") == ["config.yaml: the text differs"]
