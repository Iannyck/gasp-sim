"""Records of the studies, made with the version of the simulator they used (ADR-0030).

The files of a study leave most settings to the defaults of the simulator. A later version
that changes a default, or adds a setting that is active by default, would change what the
study means without any error. ``tests/studies/data`` therefore keeps, for every case (a cell
in a condition) of every experiment of a study, its resolved configuration in the version
used for the study: the frames (base files) in full, then what each case changes in its
frame. It also keeps the summaries of two runs (:data:`RUNS`), which show a change of the
model that leaves the settings as they are.

Tests compare the current version with these records. A setting added to the simulator since
then must be listed in :data:`ADDED_SETTINGS` with its neutral value.

**The records are never updated**: they say what was run. When a comparison fails, either
the study keeps its meaning (a former default is written in its files, a new setting is made
neutral by default), or an ADR says that the study can only be run with its own version.

To record a *new* study, or to check that the records are the right ones, run this module
from the root of the repository with the version of the study, for example in a second
working directory::

    git worktree add ../gasp-sim-0.1.0 v0.1.0
    uv run --project ../gasp-sim-0.1.0 python -m tests.studies.records compositions

Only functions that exist in version 0.1.0 are used here.
"""

from __future__ import annotations

import csv
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

from tests.regression.reference_runs import same_value

import gasp_sim
from gasp_sim.experiment.batch import Experiment, load_experiment
from gasp_sim.experiment.gasp import GASP
from gasp_sim.experiment.single import run_single

EXPERIMENTS = Path("examples/experiments")
DATA = Path("tests/studies/data")

#: Folder of every study in ``examples/experiments``, and the version it is recorded with.
#: The sensitivity analyses were run just before version 0.1.0, with the same model.
STUDIES = {
    "compositions": "0.1.0",
    "robustness": "0.1.0",
    "sensitivity": "0.1.0",
    "size_threshold_safety": "0.1.0",
}

#: Recorded runs, with the first seed of the study: name, and its experiment, cell and
#: condition. Together they use the individual memory of the climate, the trigger
#: "participation", drawn and listed personalities, and the courages "climate" and "fear".
RUNS = {
    "frame_p": ("compositions/c_random_teams", 0, "gasp"),
    "anxious_member_fear": ("compositions/a1_anxious_member", 1, "gasp_fear"),
}

#: Settings that exist now and not in the version of a study: dotted path in the resolved
#: configuration ("*" stands for one part of the path), and the neutral value, with which the
#: model is that of the study. The studies must get this value without writing it, since
#: their version would refuse a setting it does not know.
ADDED_SETTINGS: dict[str, Any] = {
    # Step 6.5 (ADR-0031): no tasks. Conscientiousness and the diligence that comes from it
    # only have an effect with tasks, so any value is neutral; these are the defaults.
    "tasks.type": "none",
    "personality.traits.conscientiousness.type": "beta",
    "personality.traits.conscientiousness.mean": 0.5,
    "personality.traits.conscientiousness.sd": 0.15,
    "personality.profiles.*.conscientiousness": 0.5,
    "personality.work_diligence": 0.5,
    "personality.work_diligence.low": 0.0,
    "personality.work_diligence.high": 1.0,
    # Step 6.6a (ADR-0034): time at work lost to the proxy. No effect without tasks, so any
    # value is neutral; these are the defaults.
    "reactions.distraction.type": "share",
    "reactions.distraction.alert_share": 0.05,
    "reactions.distraction.reward_share": 0.05,
    # Step 6.6b (ADR-0035): pretexts given by the alert, off.
    "reactions.pretext.type": "none",
}

Flat = dict[str, Any]


# --------------------------------------------------------------------------- configurations


def study_files(study: str) -> dict[str, Path]:
    """Experiment files of a study, by name (path in its folder, without extension)."""
    folder = EXPERIMENTS / study
    files = [
        path
        for path in folder.rglob("*.yaml")
        if not {"frames", "analysis"} & set(path.relative_to(folder).parts)
    ]
    return {path.relative_to(folder).with_suffix("").as_posix(): path for path in sorted(files)}


def flat(value: Any, prefix: str = "") -> Flat:
    """Settings by dotted path; the items of a list are numbered from 0."""
    if not isinstance(value, dict | list) or not value:
        return {prefix: value}
    items = value.items() if isinstance(value, dict) else enumerate(value)
    return {
        path: setting
        for key, item in items
        for path, setting in flat(item, f"{prefix}.{key}" if prefix else str(key)).items()
    }


def resolved(experiment: Experiment, overrides: tuple[dict[str, Any], ...]) -> Flat:
    """Resolved settings of the base file with ``overrides``.

    The seed, which changes with the repetition, and the names of the presets, whose values
    are written out, are left out.
    """
    loaded = GASP.parse(
        experiment.base_text,
        origin=str(experiment.base_path),
        base_dir=experiment.base_path.parent,
        overrides=overrides,
    )
    settings = loaded.resolved()
    settings.pop("seed")
    settings.pop("preset")
    return flat(settings)


def frame_of(experiment: Experiment) -> tuple[str, Flat]:
    """Name and resolved settings of the base file of an experiment."""
    return experiment.base_path.stem, resolved(experiment, ())


def cases_of(name: str, experiment: Experiment) -> dict[str, Flat]:
    """Resolved settings of every case of an experiment, by name of the case."""
    seed = experiment.seeds[0]
    return {
        f"{name} c{cell:02d} {condition}": resolved(
            experiment, experiment.overrides(cell, condition, seed)
        )
        for cell in range(len(experiment.cells))
        for condition in experiment.settings.conditions
    }


def compact(frame_name: str, frame: Flat, case: Flat) -> dict[str, Any]:
    """Describe a case by what it changes in its frame."""
    return {
        "frame": frame_name,
        "set": {
            path: value for path, value in case.items() if path not in frame or frame[path] != value
        },
        "absent": [path for path in frame if path not in case],
    }


def expand(frames: dict[str, Flat], case: dict[str, Any]) -> Flat:
    """Return the settings of a case from its description (see :func:`compact`)."""
    kept = {p: v for p, v in frames[case["frame"]].items() if p not in set(case["absent"])}
    return kept | case["set"]


def read_record(study: str) -> dict[str, Any]:
    """Return the record of a study: ``version``, ``frames`` and ``cases``."""
    record: dict[str, Any] = json.loads((DATA / f"{study}.json").read_text(encoding="utf-8"))
    return record


def neutral_value(path: str, added: dict[str, Any]) -> tuple[bool, Any]:
    """Whether ``path`` is a listed new setting, and its neutral value."""
    parts = path.split(".")
    for pattern, value in added.items():
        wanted = pattern.split(".")
        if len(wanted) == len(parts) and all(
            a in ("*", b) for a, b in zip(wanted, parts, strict=True)
        ):
            return True, value
    return False, None


def differences(recorded: Flat, current: Flat, added: dict[str, Any]) -> list[str]:
    """Return what differs from the record, in plain words; listed new settings are neutral."""
    found = []
    for path, value in recorded.items():
        if path not in current:
            found.append(f"{path}: {value!r} in the study, no longer exists")
        elif current[path] != value:
            found.append(f"{path}: {value!r} in the study, {current[path]!r} now")
    for path, value in current.items():
        if path in recorded:
            continue
        listed, neutral = neutral_value(path, added)
        if not listed:
            found.append(f"{path}: new setting ({value!r}), not listed in ADDED_SETTINGS")
        elif value != neutral:
            found.append(f"{path}: new setting, {value!r} now, {neutral!r} would be neutral")
    return found


# --------------------------------------------------------------------------- runs


def record_run(name: str, directory: Path) -> Path:
    """Run :data:`RUNS` ``name`` as in its study; return the directory of its summaries."""
    file, cell, condition = RUNS[name]
    experiment = load_experiment(EXPERIMENTS / f"{file}.yaml")
    loaded = GASP.parse(
        experiment.base_text,
        origin=str(experiment.base_path),
        base_dir=experiment.base_path.parent,
        overrides=experiment.overrides(cell, condition, experiment.seeds[0]),
    )
    return run_single(GASP, loaded, directory, run_id=name).path / "summary"


def table_differences(recorded: Path, current: Path) -> list[str]:
    """Return the differences between a recorded summary and a current one.

    Columns added since the study are ignored: new columns come after the old ones, and do
    not change what the study read.
    """
    tables = []
    for path in (recorded, current):
        with path.open(newline="", encoding="utf-8") as file:
            tables.append(list(csv.DictReader(file)))
    old, new = tables
    if len(old) != len(new):
        return [f"{recorded.name}: {len(old)} rows in the study, {len(new)} now"]
    found = []
    for number, (before, after) in enumerate(zip(old, new, strict=True), start=1):
        for column, value in before.items():
            if column not in after:
                return [f"{recorded.name}: column {column} no longer exists"]
            if not same_value(value, after[column]):
                found.append(
                    f"{recorded.name}, row {number}, column {column}: {value!r} in the study, "
                    f"{after[column]!r} now"
                )
    return found


# --------------------------------------------------------------------------- recording


def write_record(study: str) -> None:
    """Record every case of a study, and its runs, with the version installed.

    Raises
    ------
    ValueError
        If the version installed is not the version of the study.
    """
    version = STUDIES[study]
    if gasp_sim.__version__ != version:
        raise ValueError(
            f"the study {study!r} is recorded with version {version}, not "
            f"{gasp_sim.__version__}: see the documentation of tests/studies/records.py"
        )
    frames: dict[str, Flat] = {}
    cases: list[str] = []
    for name, path in study_files(study).items():
        experiment = load_experiment(path)
        frame_name, frame = frame_of(experiment)
        frames[frame_name] = frame
        cases += [
            f"  {json.dumps(case)}: {json.dumps(compact(frame_name, frame, settings))}"
            for case, settings in cases_of(name, experiment).items()
        ]
    # One line for each setting of a frame and for each case, so that the file can be read.
    text = (
        f'{{\n"version": {json.dumps(version)},\n"frames": {json.dumps(frames, indent=1)},\n'
        '"cases": {\n' + ",\n".join(cases) + "\n}\n}\n"
    )
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / f"{study}.json").write_text(text, encoding="utf-8", newline="\n")
    print(f"recorded {len(cases)} cases of {study}")
    for name, (file, _, _) in RUNS.items():
        if file.split("/")[0] != study:
            continue
        with tempfile.TemporaryDirectory() as temporary:
            summaries = record_run(name, Path(temporary))
            target = DATA / "runs" / name
            target.mkdir(parents=True, exist_ok=True)
            for table in sorted(summaries.glob("*.csv")):
                shutil.copyfile(table, target / table.name)
        print(f"recorded run {name}")


if __name__ == "__main__":
    for argument in sys.argv[1:] or STUDIES:
        write_record(argument)
