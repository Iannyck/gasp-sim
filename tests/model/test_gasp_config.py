"""Tests of the configuration of the GASP model: defaults, presets, checks (step 6.1)."""

import textwrap
from pathlib import Path
from typing import Any

import pytest

from gasp_sim.api import GASP, ConfigError, config_json_schema, parse_config
from gasp_sim.experiment.gasp import check_windows
from gasp_sim.model.config import SPEECH_INTERCEPTS, WORK_INTERCEPT, GaspConfig, default_registry


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "run.yaml"
    path.write_text(textwrap.dedent(text), encoding="utf-8")
    return path


def test_defaults() -> None:
    loaded = parse_config("seed: 1\ndays: 1\n", GaspConfig, default_registry())
    resolved = loaded.resolved()
    assert resolved["team_size"] == 8
    assert resolved["psychological_safety"] == {"type": "uniform", "low": 0.0, "high": 1.0}
    assert resolved["rhythm"] == {"type": "synchronous", "period_hours": 0.5}
    assert resolved["reading"] == {"type": "recent", "hours": 0.5}
    assert resolved["perception"] == {
        "type": "individual_memory",
        "initial_mean": 0.5,
        "initial_sd": 0.1,
        "inertia_hours": None,
    }
    assert resolved["initial_climate"] == 0.5
    assert resolved["participation_window_hours"] == 0.5
    assert resolved["climate_rule"] == {"type": "ema", "inertia_hours": 16.0}
    assert resolved["expression"] == {
        "type": "logistic",
        "intercept": -1.27,
        "safety_weight": 2.0,
        "climate_weight": 2.0,
        "propensity_weight": 1.0,
        "fear_risk_weight": 2.0,
    }
    identity = {"low": 0.0, "high": 1.0}
    assert resolved["personality"] == {
        "type": "big_five",
        "traits": {
            "extraversion": {"type": "beta", "mean": 0.5, "sd": 0.15},
            "agreeableness": {"type": "beta", "mean": 0.5, "sd": 0.15},
            "neuroticism": {"type": "beta", "mean": 0.5, "sd": 0.15},
            "conscientiousness": {"type": "beta", "mean": 0.5, "sd": 0.15},
        },
        "proxy_sensitivity": identity,
        "reward_sensitivity": identity,
        "speak_propensity": identity,
        "fear_of_isolation": identity,
        "work_diligence": identity,
    }
    assert resolved["tasks"] == {"type": "none"}
    assert resolved["proxy"] == {
        "type": "gasp",
        "trigger": {"type": "silence", "silence_hours": 0.5},
        "celebrating_hours": 0.5,
        "evaluation_period_hours": None,
        "start_after_hours": 0.0,
    }
    assert resolved["reactions"] == {
        "courage": {"type": "climate", "weight": 0.4},
        "reinforcement": {"type": "climate", "weight": 0.0, "bystander_share": 0.0},
        "distraction": {"type": "share", "alert_share": 0.05, "reward_share": 0.05},
        "pretext": {"type": "none"},
    }


def test_article_preset() -> None:
    loaded = parse_config("preset: article\nseed: 1\n", GaspConfig, default_registry())
    config = loaded.config
    assert (config.hours, config.days, config.run_ticks()) == (50, None, 600)
    resolved = loaded.resolved()
    assert resolved["perception"] == {"type": "shared"}
    assert resolved["climate_rule"] == {"type": "ema", "inertia_hours": 0.5}
    assert resolved["proxy"]["type"] == "gasp"
    assert resolved["proxy"]["trigger"] == {
        "type": "participation",
        "threshold": 0.5,
        "window_hours": 0.5,
        "resume_margin": 0.0,
    }
    assert loaded.warnings == ()


INTENTION = {
    "source": {"type": "rate", "per_hour": 0.5},
    "lifetime": {"type": "hours", "hours": 2.0},
}
SIX = {
    "help_request": "task",
    "disagreement": "task",
    "question": "task",
    "help_response": "task",
    "status_update": "task",
    "socio_emotional": "socio_emotional",
}
RISKS = {
    "help_request": 1.0,
    "disagreement": 1.0,
    "question": 0.6,
    "help_response": 0.3,
    "status_update": 0.3,
    "socio_emotional": 0.1,
}
ALWAYS = {"source": {"type": "always"}, "lifetime": {"type": "consultation"}}
GENERIC = {"generic": {"domain": "unspecified", "social_risk": 0.0, **ALWAYS}}


def six(kind: dict[str, object]) -> dict[str, object]:
    return {
        code: {"domain": domain, "social_risk": RISKS[code], **kind} for code, domain in SIX.items()
    }


def speech(text: str) -> tuple[dict[str, object], dict[str, object]]:
    resolved = parse_config(text, GaspConfig, default_registry()).resolved()
    return resolved["message_types"], resolved["expression_policy"]


def test_the_default_speech_model_is_intentions() -> None:
    types, policy = speech("seed: 1\ndays: 1\n")
    assert types == six(INTENTION)
    assert policy == {"type": "independent"}
    assert speech("preset: intentions\nseed: 1\ndays: 1\n") == (types, policy)


@pytest.mark.parametrize(
    ("presets", "types", "policy"),
    [
        ("article", GENERIC, "independent"),
        ("single_type", GENERIC, "independent"),
        ("[article, independent_types]", six(ALWAYS), "independent"),
        ("[article, two_stage]", six(ALWAYS), "gate_then_choose"),
        ("[article, intentions]", six(INTENTION), "independent"),
    ],
)
def test_speech_models_are_presets(presets: str, types: object, policy: str) -> None:
    assert speech(f"preset: {presets}\nseed: 1\ndays: 1\n") == (types, {"type": policy})


@pytest.mark.parametrize(
    ("presets", "intercept"),
    [
        ("", -1.27),
        ("article", -0.5),
        ("single_type", -0.5),
        ("two_stage", -0.5),
        ("independent_types", -2.0),
        ("intentions", -1.27),
        ("[article, independent_types]", -2.0),
        ("[article, intentions]", -1.27),
        ("[intentions, article]", -0.5),
    ],
)
def test_each_speech_model_sets_its_intercept(presets: str, intercept: float) -> None:
    text = (f"preset: {presets}\n" if presets else "") + "seed: 1\ndays: 1\n"
    expression = parse_config(text, GaspConfig, default_registry()).resolved()["expression"]
    assert expression["type"] == "logistic"
    assert expression["intercept"] == intercept


def test_a_speech_model_keeps_the_other_weights_of_the_setting() -> None:
    text = "preset: [article, intentions]\nseed: 1\nexpression: {safety_weight: 3}\n"
    expression = parse_config(text, GaspConfig, default_registry()).resolved()["expression"]
    assert (expression["intercept"], expression["safety_weight"]) == (-1.27, 3.0)


def test_the_message_types_of_a_file_replace_those_of_the_presets() -> None:
    text = "preset: [article, intentions]\nseed: 1\nmessage_types: {question: {domain: task}}\n"
    types, _ = speech(text)
    assert types == {"question": {"domain": "task", "social_risk": 0.0, **ALWAYS}}


def test_a_combined_preset_keeps_the_setting_of_the_first_one() -> None:
    loaded = parse_config("preset: [article, two_stage]\nseed: 1\n", GaspConfig, default_registry())
    assert loaded.config.hours == 50
    assert loaded.resolved()["perception"] == {"type": "shared"}


@pytest.mark.parametrize(
    ("types", "message"),
    [
        ("{}", "message_types: give at least one message type"),
        ("{Help: {domain: task}}", "message_types: invalid code 'Help': a code starts with"),
        ("{2a: {domain: task}}", "message_types: invalid code '2a'"),
        ("{a: {source: always}}", "message_types → a → domain: required setting is missing"),
        ("{a: {domain: tasks}}", "message_types → a → domain: must be one of: 'task', "),
        ("{a: {domain: task, source: often}}", "unknown intention_source 'often'"),
        (
            "{a: {domain: task, source: {type: rate, per_hour: -1}}}",
            "message_types → a → source → per_hour: must be at least 0 (got -1)",
        ),
        (
            "{a: {domain: task, source: {type: rate, per_hour: 1}, lifetime: {type: hours, "
            "hours: 0.1}}}",
            "message_types → a → lifetime → hours: must be a whole number of 5-minute ticks",
        ),
        ("{a: {domain: task, lifetime: {type: hours, hours: 0}}}", "must be greater than 0"),
        ("{a: {domain: task, sorce: always}}", "unknown setting; did you mean 'source'?"),
        ("{a: {domain: task, social_risk: 1.5}}", "message_types → a → social_risk: must be at"),
        ("{a: {domain: task, social_risk: -0.1}}", "message_types → a → social_risk: must be at"),
    ],
)
def test_message_types_are_checked(types: str, message: str) -> None:
    with pytest.raises(ConfigError) as caught:
        parse_config(f"seed: 1\ndays: 1\nmessage_types: {types}\n", GaspConfig, default_registry())
    assert any(message in str(issue) for issue in caught.value.errors), caught.value.errors


def test_a_source_always_present_needs_a_lifetime_of_one_consultation(tmp_path: Path) -> None:
    text = """\
        seed: 1
        days: 1
        message_types:
          a: {domain: task, source: always, lifetime: {type: hours, hours: 1}}
          b: {domain: task, source: {type: rate, per_hour: 0}, lifetime: {type: hours, hours: 1}}
        """
    with pytest.raises(ConfigError) as caught:
        GASP.load(write(tmp_path, text))
    [issue] = caught.value.errors
    assert issue.path == ("message_types", "a", "lifetime")
    assert "use 'lifetime: consultation'" in issue.message


def test_a_rate_of_zero_switches_a_type_off() -> None:
    text = (
        "seed: 1\ndays: 1\nmessage_types: {a: {domain: task, source: {type: rate, per_hour: 0}}}\n"
    )
    types, _ = speech(text)
    assert types == {
        "a": {
            "domain": "task",
            "social_risk": 0.0,
            "source": {"type": "rate", "per_hour": 0.0},
            "lifetime": {"type": "consultation"},
        }
    }


def test_article_threshold_preset() -> None:
    loaded = parse_config("preset: article_threshold\nseed: 1\n", GaspConfig, default_registry())
    assert loaded.resolved()["climate_rule"] == {
        "type": "threshold",
        "threshold": 0.5,
        "rate_per_hour": 0.1,
    }
    assert loaded.config.hours == 50


def test_a_file_can_change_the_length_of_a_preset_in_either_unit() -> None:
    registry = default_registry()
    in_days = parse_config("preset: article\nseed: 1\ndays: 3\n", GaspConfig, registry)
    assert (in_days.config.days, in_days.config.hours) == (3, None)
    in_hours = parse_config("preset: article\nseed: 1\nhours: 10\n", GaspConfig, registry)
    assert in_hours.config.hours == 10


def test_parameters_are_checked() -> None:
    text = """\
        seed: 1
        days: 1
        team_size: 2
        psychological_safety: {type: beta, mean: 0.5, sd: 0.6}
        expression: {type: linear}
        climate_rule: {type: ema, inertia_hours: 0}
        """
    with pytest.raises(ConfigError) as caught:
        parse_config(textwrap.dedent(text), GaspConfig, default_registry())
    errors = [str(issue) for issue in caught.value.errors]
    assert "team_size: must be at least 3 (got 2)" in errors
    assert any(error.startswith("psychological_safety: sd must be smaller") for error in errors)
    assert any(error.startswith("expression → intercept: required setting") for error in errors)
    assert "climate_rule → inertia_hours: must be greater than 0 (got 0)" in errors


def test_windows_shorter_than_the_consultation_period_are_warned_about(tmp_path: Path) -> None:
    text = """\
        seed: 1
        days: 1
        rhythm: {type: synchronous, period_hours: 1}
        participation_window_hours: 0.5
        reading: {type: recent, hours: 0.25}
        """
    loaded = GASP.load(write(tmp_path, text))
    assert [str(issue) for issue in loaded.warnings] == [
        "participation_window_hours: the participation window (0.5 h) is shorter than the "
        "time between two consultations (1 h): it will often be empty, that is a "
        "participation of 0",
        "reading: the reading window (0.25 h) is shorter than the time between two "
        "consultations (1 h): it will often be empty, that is a participation of 0",
        "proxy → trigger: the window of the proxy (0.5 h) is shorter than the time between "
        "two consultations (1 h): it will often be empty, and the proxy will see a silence "
        "that is only due to the rhythm",
    ]


def test_a_proxy_window_shorter_than_the_consultation_period_is_warned_about(
    tmp_path: Path,
) -> None:
    text = """\
        seed: 1
        days: 1
        rhythm: {type: synchronous, period_hours: 1}
        participation_window_hours: 1
        reading: {type: recent, hours: 1}
        proxy: {type: gasp, trigger: {type: participation, window_hours: 0.5}}
        """
    loaded = GASP.load(write(tmp_path, text))
    assert [str(issue) for issue in loaded.warnings] == [
        "proxy → trigger: the window of the proxy (0.5 h) is shorter than the time between "
        "two consultations (1 h): it will often be empty, and the proxy will see a silence "
        "that is only due to the rhythm",
    ]


def test_windows_without_fixed_length_are_not_checked() -> None:
    loaded = parse_config(
        "seed: 1\ndays: 1\nreading: {type: unread}\nproxy: none\n",
        GaspConfig,
        default_registry(),
    )
    assert check_windows(loaded) == []


def test_reinforcement_needs_an_impression_of_ones_own(tmp_path: Path) -> None:
    text = "preset: article\nseed: 1\nreactions: {reinforcement: {type: climate, weight: 0.2}}\n"
    with pytest.raises(ConfigError) as caught:
        GASP.load(write(tmp_path, text))
    assert [str(issue) for issue in caught.value.errors] == [
        "reactions → reinforcement: the reinforcement changes the impression of each member, "
        "but the perception 'shared' keeps none: set 'weight' to 0, or use a perception with "
        "an impression of one's own (for example 'individual_memory')"
    ]
    loaded = GASP.load(write(tmp_path, text + "perception: individual_memory\n"))
    assert loaded.config.reactions.reinforcement.weight == 0.2


def test_rounded_windows_are_warned_about_once(tmp_path: Path) -> None:
    loaded = GASP.load(write(tmp_path, "seed: 1\ndays: 1\nparticipation_window_hours: 0.52\n"))
    assert [str(issue) for issue in loaded.warnings] == [
        "participation_window_hours: 0.52 h is not a whole number of 5-minute ticks; rounded "
        "to 6 ticks (0.5 h)"
    ]


def test_json_schema_lists_every_component() -> None:
    schema = config_json_schema(GaspConfig, default_registry())
    assert set(schema["properties"]["perception"]["discriminator"]["mapping"]) == {
        "shared",
        "individual_memory",
    }
    ema = schema["$defs"]["ClimateRuleEma"]["properties"]["inertia_hours"]
    assert "half of the former value" in ema["description"]


def test_the_unbound_schema_holds_a_placeholder_for_the_reactions() -> None:
    """The defaults of the reactions come from the components once the schema is bound."""
    factory = GaspConfig.model_fields["reactions"].default_factory
    assert factory is not None
    assert factory() is None  # type: ignore[call-arg]
    bound = parse_config("seed: 1\ndays: 1\n", GaspConfig, default_registry())
    assert bound.config.reactions is not None


EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "configs"


@pytest.mark.parametrize(
    "name",
    [
        "article.yaml",
        "article_big_five.yaml",
        "article_control.yaml",
        "article_intentions.yaml",
        "article_two_stage.yaml",
        "default.yaml",
        "tasks.yaml",
        "work.yaml",
    ],
)
def test_example_files_are_valid_without_warnings(name: str) -> None:
    assert GASP.load(EXAMPLES / name).warnings == ()


def test_the_default_example_shows_the_defaults() -> None:
    shown = GASP.load(EXAMPLES / "default.yaml").resolved()
    defaults = parse_config("seed: 42\ndays: 10\n", GaspConfig, default_registry()).resolved()
    assert shown == defaults


def test_the_tasks_example_shows_the_defaults_of_work_and_changes_nothing_else() -> None:
    shown = GASP.load(EXAMPLES / "tasks.yaml").resolved()
    defaults = parse_config(
        "seed: 42\ndays: 10\ntasks: competence_gap\n", GaspConfig, default_registry()
    ).resolved()
    assert shown == defaults


def test_the_work_example_shows_the_preset_and_changes_nothing_else() -> None:
    shown = GASP.load(EXAMPLES / "work.yaml").resolved()
    preset = parse_config(
        "preset: work\nseed: 42\ndays: 10\n", GaspConfig, default_registry()
    ).resolved()
    assert shown == preset


def test_the_work_preset_changes_three_types_the_intercept_and_the_tasks_only() -> None:
    def resolved(text: str) -> dict[str, Any]:
        return parse_config(text, GaspConfig, default_registry()).resolved()

    work = resolved("preset: work\nseed: 42\ndays: 10\n")
    default = resolved("seed: 42\ndays: 10\n")
    assert work.pop("tasks")["type"] == "competence_gap"
    default.pop("tasks")
    types, others = work.pop("message_types"), default.pop("message_types")
    changed = {code for code in types if types[code] != others[code]}
    assert changed == {"help_request", "help_response", "status_update"}
    for code in types:
        for setting in ("domain", "social_risk"):
            assert types[code][setting] == others[code][setting]
    assert work.pop("expression") == {**default.pop("expression"), "intercept": WORK_INTERCEPT}
    assert (work.pop("preset"), default.pop("preset")) == ("work", None)
    assert work == default


def test_the_big_five_example_differs_from_the_article_by_the_personality_only() -> None:
    article = GASP.load(EXAMPLES / "article.yaml").resolved()
    big_five = GASP.load(EXAMPLES / "article_big_five.yaml").resolved()
    assert big_five.pop("personality")["type"] == "big_five"
    article.pop("personality")
    assert big_five == article


def test_the_control_example_differs_from_the_article_by_the_proxy_only() -> None:
    article = GASP.load(EXAMPLES / "article.yaml").resolved()
    control = GASP.load(EXAMPLES / "article_control.yaml").resolved()
    assert control.pop("proxy") == {"type": "none"}
    article.pop("proxy")
    assert control == article


@pytest.mark.parametrize(
    ("name", "policy"),
    [("article_intentions.yaml", "independent"), ("article_two_stage.yaml", "gate_then_choose")],
)
def test_the_speech_examples_differ_from_the_article_by_the_speech_model_only(
    name: str, policy: str
) -> None:
    article = GASP.load(EXAMPLES / "article.yaml").resolved()
    other = GASP.load(EXAMPLES / name).resolved()
    assert list(other.pop("message_types")) == [
        "help_request",
        "disagreement",
        "question",
        "help_response",
        "status_update",
        "socio_emotional",
    ]
    assert other.pop("expression_policy") == {"type": policy}
    assert list(article.pop("message_types")) == ["generic"]
    article.pop("expression_policy")
    speech = name.removeprefix("article_").removesuffix(".yaml")
    assert other.pop("preset") == ["article", speech]
    article.pop("preset")
    # The speech model also sets its intercept, with the other weights of the setting.
    assert other["expression"].pop("intercept") == SPEECH_INTERCEPTS[speech]
    article["expression"].pop("intercept")
    assert other == article
