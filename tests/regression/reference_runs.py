"""Reference runs of the GASP model: record them, compare them, update them (ADR-0019).

The reference files in ``tests/regression/data`` are the outputs of the example files
``examples/configs/article.yaml`` (GASP), ``article_control.yaml`` (no proxy),
``article_big_five.yaml`` (GASP, members with a Big Five profile),
``article_intentions.yaml`` (GASP, speech model with intentions),
``article_two_stage.yaml`` (GASP, speech model in two stages) and ``work.yaml`` (the default
model with work linked to speech), seed 42.
A test runs them again and compares every file: whole numbers, booleans and text must be
identical; decimal numbers may differ by a relative 1e-12, since mathematical functions
(exponential, logarithm) can differ in their last digit from one platform to another.

When a change of the model is *meant* to change the results, update the references with::

    uv run python -m tests.regression.reference_runs

then review the differences (``git diff tests/regression/data``) and explain them in the
commit message. Never update them to make a failing test pass without understanding why.
"""

from __future__ import annotations

import csv
import math
import shutil
import sys
import tempfile
from pathlib import Path

from gasp_sim.api import GASP, run_single

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(__file__).resolve().parent / "data"
CONFIGS = ROOT / "examples" / "configs"

#: Reference runs: name of the run, and its configuration file.
CASES = {
    "article": CONFIGS / "article.yaml",
    "article_big_five": CONFIGS / "article_big_five.yaml",
    "article_control": CONFIGS / "article_control.yaml",
    "article_intentions": CONFIGS / "article_intentions.yaml",
    "article_two_stage": CONFIGS / "article_two_stage.yaml",
    "work": CONFIGS / "work.yaml",
}

#: Relative difference allowed between two decimal numbers.
RELATIVE_TOLERANCE = 1e-12


def record(case: str, directory: Path) -> Path:
    """Run reference ``case`` and return the directory of its outputs."""
    loaded = GASP.load(CASES[case])
    return run_single(GASP, loaded, directory, run_id=case).path


def compared_files(path: Path) -> list[str]:
    """Return the files of a run that are compared, relative to its directory, sorted.

    The manifest is left out: it holds dates, durations and versions.
    """
    return sorted(
        item.relative_to(path).as_posix()
        for pattern in ("config.yaml", "tables/*.csv", "summary/*.csv")
        for item in path.glob(pattern)
    )


def same_value(expected: str, actual: str) -> bool:
    """Return whether two values of a CSV file agree (see the module documentation)."""
    if expected == actual:
        return True
    if _is_integer(expected) or _is_integer(actual):
        return False  # whole numbers must be identical
    try:
        first, second = float(expected), float(actual)
    except ValueError:
        return False  # booleans and text must be identical
    return math.isclose(first, second, rel_tol=RELATIVE_TOLERANCE, abs_tol=0.0)


def _is_integer(text: str) -> bool:
    try:
        int(text)
    except ValueError:
        return False
    return True


def differences(expected: Path, actual: Path, name: str) -> list[str]:
    """Return the differences between two versions of file ``name``, in plain words."""
    if not name.endswith(".csv"):
        same = expected.read_text(encoding="utf-8") == actual.read_text(encoding="utf-8")
        return [] if same else [f"{name}: the text differs"]
    with expected.open(newline="", encoding="utf-8") as file:
        old = list(csv.reader(file))
    with actual.open(newline="", encoding="utf-8") as file:
        new = list(csv.reader(file))
    if old[:1] != new[:1]:
        return [f"{name}: the columns differ: {old[:1]} != {new[:1]}"]
    if len(old) != len(new):
        return [f"{name}: {len(old) - 1} rows expected, {len(new) - 1} found"]
    header = old[0]
    found = []
    for number, (row_old, row_new) in enumerate(zip(old[1:], new[1:], strict=True), start=1):
        for column, a, b in zip(header, row_old, row_new, strict=True):
            if not same_value(a, b):
                found.append(f"{name}, row {number}, column {column}: expected {a!r}, got {b!r}")
    return found


def update() -> None:
    """Record every reference run again, replacing the files in ``tests/regression/data``."""
    with tempfile.TemporaryDirectory() as temporary:
        for case in CASES:
            path = record(case, Path(temporary))
            target = DATA / case
            shutil.rmtree(target, ignore_errors=True)
            for name in compared_files(path):
                (target / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path / name, target / name)
            print(f"updated {target.relative_to(ROOT)}")


if __name__ == "__main__":
    update()
    sys.exit(0)
