"""Tests of dotted paths in the overrides of a configuration (ADR-0025)."""

import pytest

from gasp_sim.config.loader import ConfigError, _dotted_paths
from gasp_sim.experiment.gasp import GASP

INTENTIONS = "preset: [article, intentions]\nseed: 1\n"


def test_a_dotted_path_names_one_setting() -> None:
    assert _dotted_paths({"a.b": 1, "c": 2}, {}, frozenset(), "<text>") == (
        {"c": 2, "a": {"b": 1}},
        frozenset(),
    )
    loaded = GASP.parse(INTENTIONS, overrides=({"proxy.trigger.threshold": 0.25},))
    assert loaded.resolved()["proxy"]["trigger"]["threshold"] == 0.25


def test_a_dotted_path_changes_one_entry_of_a_table_replaced_as_a_whole() -> None:
    loaded = GASP.parse(INTENTIONS, overrides=({"message_types.question.social_risk": 0.2},))
    types = loaded.resolved()["message_types"]
    assert len(types) == 6
    assert types["question"]["social_risk"] == 0.2
    assert types["question"]["domain"] == "task"
    assert types["help_request"]["social_risk"] == 1.0


def test_a_dotted_path_may_name_a_whole_entry() -> None:
    loaded = GASP.parse(INTENTIONS, overrides=({"message_types.question": {"social_risk": 0.1}},))
    types = loaded.resolved()["message_types"]
    assert types["question"]["social_risk"] == 0.1 and types["question"]["domain"] == "task"


def test_the_whole_table_written_in_an_override_still_replaces_it() -> None:
    table = {"generic": {"domain": "unspecified", "source": "always", "lifetime": "consultation"}}
    loaded = GASP.parse(INTENTIONS, overrides=({"message_types": table},))
    assert list(loaded.resolved()["message_types"]) == ["generic"]


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"a..b": 1}, "a..b: is not a setting"),
        (
            {"message_types.nothing.social_risk": 0.5},
            "message_types → nothing: there is no 'nothing' to change in message_types",
        ),
        (
            {"proxy": {"trigger": {"threshold": 0.5}}, "proxy.trigger.threshold": 0.2},
            "proxy → trigger → threshold: is set twice",
        ),
        ({"team_size": 3, "team_size.x": 1}, "team_size: is set twice (by team_size.x)"),
    ],
)
def test_invalid_dotted_paths_are_reported(override: dict[str, object], message: str) -> None:
    with pytest.raises(ConfigError) as error:
        GASP.parse(INTENTIONS, overrides=(override,))
    assert message in str(error.value)
