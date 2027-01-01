"""The studies keep the meaning they had in the version used to run them (ADR-0030).

Every case of every study is compared with its configuration in that version, and two runs
with their results. The records are never updated to make a test pass: see
:mod:`tests.studies.records`.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.studies import records
from tests.studies.records import (
    ADDED_SETTINGS,
    DATA,
    RUNS,
    STUDIES,
    cases_of,
    compact,
    differences,
    expand,
    flat,
    frame_of,
    read_record,
    record_run,
    study_files,
    table_differences,
    write_record,
)

from gasp_sim.experiment.batch import load_experiment

ADVICE = (
    "\nThe study would no longer mean the same thing. Do not update the records: see "
    "tests/studies/records.py and ADR-0030."
)
FILES = [(study, name) for study in STUDIES for name in study_files(study)]


def test_every_study_has_a_record_of_all_its_cases() -> None:
    counts = {}
    for study, version in STUDIES.items():
        record = read_record(study)
        assert record["version"] == version
        assert {case.split()[0] for case in record["cases"]} == set(study_files(study))
        counts[study] = len(record["cases"])
    assert counts == {
        "compositions": 74,
        "robustness": 84,
        "sensitivity": 490,
        "size_threshold_safety": 74,
    }


@pytest.mark.parametrize(("study", "name"), FILES, ids=lambda value: str(value))
def test_every_case_has_the_settings_of_the_study(study: str, name: str) -> None:
    record = read_record(study)
    recorded = {
        case: expand(record["frames"], settings)
        for case, settings in record["cases"].items()
        if case.split()[0] == name
    }
    experiment = load_experiment(study_files(study)[name])
    current = cases_of(name, experiment)
    assert list(current) == list(recorded)
    frame_name, frame = frame_of(experiment)
    found = [
        f"frame {frame_name}: {difference}"
        for difference in differences(record["frames"][frame_name], frame, ADDED_SETTINGS)
    ] + [
        f"{case}: {difference}"
        for case, settings in current.items()
        for difference in differences(recorded[case], settings, ADDED_SETTINGS)
    ]
    assert not found, (
        f"{len(found)} differences with version {record['version']}; first ones:\n"
        + "\n".join(found[:10])
        + ADVICE
    )


@pytest.mark.parametrize("name", sorted(RUNS))
def test_a_recorded_run_gives_the_results_of_the_study(name: str, tmp_path: Path) -> None:
    summaries = record_run(name, tmp_path)
    tables = sorted((DATA / "runs" / name).glob("*.csv"))
    assert [table.stem for table in tables] == ["agent_run", "agents", "run", "types", "windows"]
    found = [
        difference
        for table in tables
        for difference in table_differences(table, summaries / table.name)
    ]
    assert not found, (
        f"{len(found)} differences with the run {name!r}; first ones:\n"
        + "\n".join(found[:10])
        + ADVICE
    )


# --------------------------------------------------------------------------- the comparison


def test_a_case_is_described_by_what_it_changes_in_its_frame() -> None:
    frame = flat({"size": 8, "proxy": {"type": "gasp", "weight": 0.4}, "plugins": []})
    case = flat({"size": 8, "proxy": {"type": "none"}, "plugins": [], "members": [{"n": 0.9}]})
    described = compact("p", frame, case)
    assert described == {
        "frame": "p",
        "set": {"proxy.type": "none", "members.0.n": 0.9},
        "absent": ["proxy.weight"],
    }
    assert expand({"p": frame}, described) == case


def test_differences_are_described_in_plain_words() -> None:
    recorded = {"size": 8, "proxy.weight": 0.4, "old": 1}
    current = {"size": 8, "proxy.weight": 0.3, "tasks.type": "none"}
    assert differences(recorded, recorded, {}) == []
    assert differences(recorded, current, {}) == [
        "proxy.weight: 0.4 in the study, 0.3 now",
        "old: 1 in the study, no longer exists",
        "tasks.type: new setting ('none'), not listed in ADDED_SETTINGS",
    ]


def test_a_new_setting_must_be_listed_and_neutral() -> None:
    added = {"tasks.type": "none", "message_types.*.reply": False}
    neutral = {"tasks.type": "none", "message_types.question.reply": False}
    assert differences({}, neutral, added) == []
    assert differences({}, {"tasks.type": "projects"}, added) == [
        "tasks.type: new setting, 'projects' now, 'none' would be neutral"
    ]
    # "*" stands for one part of the path, not for several.
    assert len(differences({}, {"message_types.question.source.reply": False}, added)) == 1


def test_recorded_tables_ignore_new_columns_only(tmp_path: Path) -> None:
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text("a,b\n1,0.5\n", encoding="utf-8")
    new.write_text("a,b,c\n1,0.5,7\n", encoding="utf-8")
    assert table_differences(old, new) == []
    new.write_text("a,b\n2,0.5\n", encoding="utf-8")
    assert table_differences(old, new) == ["old.csv, row 1, column a: '1' in the study, '2' now"]
    new.write_text("a\n1\n", encoding="utf-8")
    assert table_differences(old, new) == ["old.csv: column b no longer exists"]
    new.write_text("a,b\n", encoding="utf-8")
    assert table_differences(old, new) == ["old.csv: 1 rows in the study, 0 now"]


def test_a_study_is_recorded_with_its_own_version_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(records.gasp_sim, "__version__", "0.2.0.dev0")
    with pytest.raises(ValueError, match=r"recorded with version 0\.1\.0, not 0\.2\.0\.dev0"):
        write_record("compositions")
