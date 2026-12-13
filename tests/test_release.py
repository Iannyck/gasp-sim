"""The metadata of a release agree with each other (release procedure, CONTRIBUTING.md).

A published tag is never moved, so a mistake in the version, the date or the changelog of
a release could only be fixed by a new version: these checks run on every commit.
"""

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
FORMS = ROOT / ".github" / "ISSUE_TEMPLATE"
REPOSITORY = "https://github.com/Iannyck/gasp-sim"

#: Kinds of fields of a GitHub issue form.
FIELD_TYPES = {"markdown", "input", "textarea", "dropdown", "checkboxes"}


def project_version() -> str:
    with (ROOT / "pyproject.toml").open("rb") as stream:
        return str(tomllib.load(stream)["project"]["version"])


def citation() -> dict[str, Any]:
    loaded = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def changelog() -> str:
    return (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_the_version_is_the_same_everywhere() -> None:
    assert citation()["version"] == project_version()


def test_the_changelog_has_an_unreleased_section_first() -> None:
    headings = re.findall(r"^## \[([^\]]+)\]", changelog(), flags=re.MULTILINE)
    assert headings[0] == "Unreleased"
    assert re.search(r"^\[Unreleased\]: .*\.\.\.HEAD$", changelog(), flags=re.MULTILINE)


def test_a_released_version_has_its_section_date_and_link() -> None:
    version = project_version()
    if ".dev" in version:
        pytest.skip("a development version is not released")
    found = re.search(
        rf"^## \[{re.escape(version)}\] - (\d{{4}}-\d{{2}}-\d{{2}})$", changelog(), re.MULTILINE
    )
    assert found, f"CHANGELOG.md has no section [{version}] with a date"
    assert citation()["date-released"] == found.group(1)
    link = f"[{version}]: {REPOSITORY}/releases/tag/v{version}"
    assert link in changelog()
    assert f"compare/v{version}...HEAD" in changelog()


def test_every_version_of_the_changelog_has_a_link() -> None:
    text = changelog()
    for version in re.findall(r"^## \[(\d+\.\d+\.\d+)\]", text, flags=re.MULTILINE):
        assert re.search(rf"^\[{re.escape(version)}\]: {REPOSITORY}/", text, re.MULTILINE)


@pytest.mark.parametrize("path", sorted(FORMS.glob("*.yml")), ids=lambda path: path.name)
def test_issue_templates_are_valid(path: Path) -> None:
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    if path.name == "config.yml":
        assert isinstance(loaded.get("blank_issues_enabled"), bool)
        return
    assert {"name", "description", "body"} <= set(loaded)
    ids = []
    for field in loaded["body"]:
        assert field["type"] in FIELD_TYPES
        if field["type"] != "markdown":
            assert field["attributes"]["label"]
            ids.append(field["id"])
        if field["type"] == "dropdown":
            assert field["attributes"]["options"]
    assert len(ids) == len(set(ids))


def test_there_are_two_issue_forms() -> None:
    assert sorted(path.name for path in FORMS.glob("*.yml")) == [
        "bug_report.yml",
        "config.yml",
        "feedback.yml",
    ]
