"""Tests of the overrides merged over a configuration file (ADR-0023)."""

from typing import Any

import pytest

from gasp_sim.config.loader import ConfigError, parse_config, read_yaml
from gasp_sim.model.config import GaspConfig, default_registry


def resolved(text: str, *overrides: dict[str, Any]) -> dict[str, Any]:
    loaded = parse_config(text, GaspConfig, default_registry(), overrides=overrides)
    return loaded.resolved()


BASE = "preset: article\nseed: 1\n"


def test_an_override_is_merged_as_if_written_in_the_file() -> None:
    written = resolved(BASE + "reactions: {courage: {weight: 0.3}}\n")
    overridden = resolved(BASE, {"reactions": {"courage": {"weight": 0.3}}})
    assert overridden == written
    assert overridden["reactions"]["courage"] == {"type": "climate", "weight": 0.3}


def test_overrides_apply_in_order() -> None:
    first, second = {"team_size": 4}, {"team_size": 6}
    assert resolved(BASE, first, second)["team_size"] == 6


def test_an_override_may_use_short_forms() -> None:
    assert resolved(BASE, {"proxy": "none"})["proxy"] == {"type": "none"}


def test_an_override_without_type_keeps_the_component_of_a_short_form_of_the_file() -> None:
    text = BASE + "reactions: {courage: log_odds}\n"
    courage = resolved(text, {"reactions": {"courage": {"weight": 0.5}}})["reactions"]["courage"]
    assert courage == {"type": "log_odds", "weight": 0.5}


def test_an_override_of_another_component_replaces_the_block() -> None:
    courage = resolved(BASE, {"reactions": {"courage": {"type": "fear"}}})["reactions"]["courage"]
    assert courage == {"type": "fear", "weight": 0.8}


def test_an_override_replaces_the_presets_of_the_file() -> None:
    config = resolved(BASE, {"preset": ("article", "intentions")})
    assert config["preset"] == ["article", "intentions"]
    assert config["expression"]["intercept"] == -1.27


def test_an_override_replaces_the_message_types_as_a_whole() -> None:
    types = {"question": {"domain": "task", "source": "always", "lifetime": "consultation"}}
    config = resolved(BASE, {"message_types": types})
    assert list(config["message_types"]) == ["question"]


def test_an_override_of_the_length_replaces_it_in_either_unit() -> None:
    config = resolved(BASE, {"days": 2})
    assert (config["days"], config["hours"]) == (2, None)


def test_an_override_cannot_change_the_plugins() -> None:
    with pytest.raises(ConfigError, match="plugins: cannot be changed by an override"):
        resolved(BASE, {"plugins": ("x",)})


def test_errors_of_an_override_are_located() -> None:
    with pytest.raises(ConfigError, match="reactions → courage → weight"):
        resolved(BASE, {"reactions": {"courage": {"weight": -1.0}}})


def test_read_yaml_is_strict() -> None:
    assert read_yaml("a: [1, 2]\n", "x") == {"a": (1, 2)}
    with pytest.raises(ConfigError, match="is set twice"):
        read_yaml("a: 1\na: 2\n", "x")
