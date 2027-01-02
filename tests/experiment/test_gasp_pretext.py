"""Pretexts given by the sad dog, in whole runs (ADR-0035)."""

import csv
from pathlib import Path
from typing import Any

import pytest

from gasp_sim.api import GASP, ConfigError, run_single

WORK = "preset: work\nseed: 3\ndays: 10\n"
PARTICIPATION = {"type": "gasp", "trigger": {"type": "participation", "threshold": 0.5}}
TEXTS = {
    "work": WORK,
    "article": "preset: article\nseed: 3\n",
    "one message at a time": WORK + "expression_policy: gate_then_choose\n",
    "stationary start": "seed: 3\ndays: 5\ninitial_intentions: stationary\n",
}
Rows = list[dict[str, str]]


def run(text: str, directory: Path, name: str = "x", **overrides: Any) -> Path:
    loaded = GASP.parse(text, overrides=[overrides] if overrides else ())
    return run_single(GASP, loaded, directory, run_id=name).path


def rows(path: Path, name: str) -> Rows:
    with (path / f"{name}.csv").open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def small_talk(probability: float = 1.0) -> dict[str, Any]:
    return {"pretext": {"type": "small_talk", "probability": probability}}


def without_pretexts(path: Path) -> dict[str, Rows]:
    """Every table of a run, without the rows of the type ``pretext``."""
    tables = {}
    for file in sorted(path.rglob("*.csv")):
        name = file.relative_to(path).with_suffix("").as_posix()
        kept = [row for row in rows(path, name) if row.get("message_type") != "pretext"]
        tables[name] = kept
    return tables


@pytest.mark.parametrize("text", TEXTS.values(), ids=TEXTS)
def test_a_pretext_that_never_comes_changes_nothing(text: str, tmp_path: Path) -> None:
    """Same draws for everything else: runs with and without pretexts can be paired."""
    off = run(text, tmp_path / "off", proxy=PARTICIPATION)
    never = run(text, tmp_path / "never", proxy=PARTICIPATION, reactions=small_talk(0.0))
    assert without_pretexts(never) == without_pretexts(off)
    (row,) = [
        row for row in rows(never, "tables/message_types") if row["message_type"] == "pretext"
    ]
    assert (row["domain"], float(row["social_risk"])) == ("socio_emotional", 0.0)
    assert (row["source"], row["lifetime"]) == ("alert_seen", "until_resolved")


@pytest.mark.parametrize("text", TEXTS.values(), ids=TEXTS)
def test_without_the_dog_there_is_no_pretext(text: str, tmp_path: Path) -> None:
    off = run(text, tmp_path / "off", proxy="none")
    on = run(text, tmp_path / "on", proxy="none", reactions=small_talk())
    assert without_pretexts(on) == without_pretexts(off)
    assert all(row["message_type"] != "pretext" for row in rows(on, "tables/intentions"))


@pytest.mark.parametrize("text", TEXTS.values(), ids=TEXTS)
def test_one_pretext_at_most_per_member_and_episode(text: str, tmp_path: Path) -> None:
    path = run(text, tmp_path, proxy=PARTICIPATION, reactions=small_talk())
    episode = {
        int(row["tick"]): int(row["episode"])
        for row in rows(path, "tables/proxy_states")
        if row["alert"] == "true"
    }
    seen: dict[tuple[str, int], int] = {}  # first consultation of a member in an episode
    for row in rows(path, "tables/consultations"):
        if row["alert_seen"] == "true":
            seen.setdefault((row["agent"], episode[int(row["tick"])]), int(row["tick"]))
    consulted = {
        (row["agent"], int(row["tick"])): row for row in rows(path, "tables/consultations")
    }
    pretexts = [row for row in rows(path, "tables/intentions") if row["message_type"] == "pretext"]
    given = [(row["agent"], episode[int(row["created_tick"])]) for row in pretexts]
    assert pretexts and len(set(given)) == len(given)
    for row, key in zip(pretexts, given, strict=True):
        assert int(row["created_tick"]) == seen[key]
        assert row["status"] in ("expressed", "resolved", "pending")
        end = int(row["tick"])
        if row["status"] == "expressed":  # written while the same dog was still sad
            assert episode[end] == key[1]
        elif row["status"] == "resolved":  # at the first consultation where it was not
            assert consulted[row["agent"], end]["alert_seen"] == "false" or episode[end] != key[1]
    members = {row["agent"]: float(row["proxy_sensitivity"]) for row in rows(path, "tables/agents")}
    if set(members.values()) == {1.0}:
        assert set(given) == set(seen)  # always something to say about the dog
    else:
        assert len(given) < len(seen)


def test_pretexts_are_messages_like_the_others(tmp_path: Path) -> None:
    """They are not always dared, they count as participation, and they have no risk."""
    courage = {"courage": {"type": "climate", "weight": 0.0}}
    off = run(WORK, tmp_path, "off", proxy=PARTICIPATION, reactions=courage)
    on = run(WORK, tmp_path, "on", proxy=PARTICIPATION, reactions=courage | small_talk())
    (types,) = [row for row in rows(on, "summary/types") if row["message_type"] == "pretext"]
    written = [row for row in rows(on, "tables/messages") if row["message_type"] == "pretext"]
    assert 0 < int(types["expressed"]) == len(written) < int(types["intentions"])
    assert int(types["expressed_without_alert"]) == 0
    assert float(types["social_risk"]) == 0.0
    (before,), (after,) = rows(off, "summary/run"), rows(on, "summary/run")
    assert float(after["mean_participation"]) > float(before["mean_participation"])


def test_the_code_of_the_pretexts_is_kept_for_them() -> None:
    text = "seed: 1\ndays: 1\nmessage_types: {pretext: {domain: task}}\n"
    GASP.parse(text)
    with pytest.raises(ConfigError, match="belongs to the messages of the reaction"):
        GASP.parse(text, overrides=[{"reactions": {"pretext": "small_talk"}}])
