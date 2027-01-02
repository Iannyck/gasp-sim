"""Public API of gasp-sim for model and extension developers.

Only the names exported here are covered by semantic versioning (dev-conventions §9.5,
ADR-0008). Everything else, including the modules of :mod:`gasp_sim.core`, may change
without notice between minor versions.
"""

from gasp_sim.analysis.core import AnalysisError, AnalysisResult
from gasp_sim.analysis.members import MemberSummaries
from gasp_sim.analysis.metrics import (
    Gini,
    Metric,
    MetricError,
    PeriodChange,
    PeriodMean,
    Ratio,
    RunTables,
    RunValue,
    WeightedMean,
)
from gasp_sim.analysis.settings import AnalysisSettings
from gasp_sim.config.base import (
    ComponentParameters,
    ConfigSection,
    ExactHours,
    Hours,
    ReplacedWhole,
)
from gasp_sim.config.loader import (
    ConfigError,
    ConfigIssue,
    LoadedConfig,
    load_config,
    merge,
    parse_config,
)
from gasp_sim.config.schema import (
    RecordingSettings,
    RunSettings,
    Slot,
    TimeSettings,
    bind_schema,
    config_json_schema,
)
from gasp_sim.core.clock import Clock, DurationRoundingWarning, TimeGrid
from gasp_sim.core.context import StepContext
from gasp_sim.core.deferred import DeferredLog, LogEntry
from gasp_sim.core.events import EventBus, EventHandle, EventQueue, ScheduledEvent, Subscription
from gasp_sim.core.phases import FunctionPhase, Phase
from gasp_sim.core.rng import BIT_GENERATOR, RandomStreams, StreamMode, StreamScope, StreamSpec
from gasp_sim.core.simulation import (
    DayStarted,
    Simulation,
    SimulationFailedError,
    SimulationFinishedError,
    StepCompleted,
)
from gasp_sim.experiment.analyze import ExperimentAnalysis, analyze_experiment
from gasp_sim.experiment.batch import (
    Experiment,
    ExperimentError,
    ExperimentResult,
    RunOutcome,
    check_experiment,
    load_experiment,
    run_experiment,
)
from gasp_sim.experiment.definition import ModelDefinition
from gasp_sim.experiment.gasp import GASP
from gasp_sim.experiment.single import RunFailedError, RunResult, run_single
from gasp_sim.model.climate import CLIMATE_RULE, ClimateRule
from gasp_sim.model.config import PLUGIN_GROUP, GaspConfig
from gasp_sim.model.distributions import DISTRIBUTION, Distribution
from gasp_sim.model.expression import EXPRESSION_PROBABILITY, ExpressionProbability, SpeakerView
from gasp_sim.model.helping import HELP_MODEL, HelpModel
from gasp_sim.model.intentions import (
    INTENTION_LIFETIME,
    INTENTION_SOURCE,
    EventSource,
    IntentionLifetime,
    IntentionSource,
    MessageType,
)
from gasp_sim.model.perception import CLIMATE_PERCEPTION, ClimatePerception, Perceived
from gasp_sim.model.personality import PERSONALITY_MAPPER, PersonalityMapper, Traits
from gasp_sim.model.policies import EXPRESSION_POLICY, Candidate, Expression, ExpressionPolicy
from gasp_sim.model.proxy import (
    AFFECTIVE_PROXY,
    PROXY_TRIGGER,
    AffectiveProxy,
    ChannelActivity,
    ProxyState,
    ProxyTrigger,
    Signal,
)
from gasp_sim.model.reactions import (
    COURAGE,
    DISTRACTION,
    PRETEXT_REACTION,
    REINFORCEMENT,
    Courage,
    Distraction,
    Pretext,
    Reinforcement,
)
from gasp_sim.model.reading import READING_HABIT, Reading, ReadingHabit
from gasp_sim.model.rhythms import WORK_RHYTHM, WorkRhythm
from gasp_sim.model.tasks import TASK_ASSIGNMENT, TASK_MODEL, TaskAssignment, TaskModel
from gasp_sim.recording.recorder import RunRecorder
from gasp_sim.recording.tables import Aggregator, ObservationTable, Period, SummaryTable
from gasp_sim.registry import (
    Component,
    ExtensionPoint,
    PluginError,
    PluginRecord,
    Preset,
    RegistrationError,
    Registry,
    RegistryError,
    UnknownNameError,
)

__all__ = [
    "AFFECTIVE_PROXY",
    "BIT_GENERATOR",
    "CLIMATE_PERCEPTION",
    "CLIMATE_RULE",
    "COURAGE",
    "DISTRACTION",
    "DISTRIBUTION",
    "EXPRESSION_POLICY",
    "EXPRESSION_PROBABILITY",
    "GASP",
    "HELP_MODEL",
    "INTENTION_LIFETIME",
    "INTENTION_SOURCE",
    "PERSONALITY_MAPPER",
    "PLUGIN_GROUP",
    "PRETEXT_REACTION",
    "PROXY_TRIGGER",
    "READING_HABIT",
    "REINFORCEMENT",
    "TASK_ASSIGNMENT",
    "TASK_MODEL",
    "WORK_RHYTHM",
    "AffectiveProxy",
    "Aggregator",
    "AnalysisError",
    "AnalysisResult",
    "AnalysisSettings",
    "Candidate",
    "ChannelActivity",
    "ClimatePerception",
    "ClimateRule",
    "Clock",
    "Component",
    "ComponentParameters",
    "ConfigError",
    "ConfigIssue",
    "ConfigSection",
    "Courage",
    "DayStarted",
    "DeferredLog",
    "Distraction",
    "Distribution",
    "DurationRoundingWarning",
    "EventBus",
    "EventHandle",
    "EventQueue",
    "EventSource",
    "ExactHours",
    "Experiment",
    "ExperimentAnalysis",
    "ExperimentError",
    "ExperimentResult",
    "Expression",
    "ExpressionPolicy",
    "ExpressionProbability",
    "ExtensionPoint",
    "FunctionPhase",
    "GaspConfig",
    "Gini",
    "HelpModel",
    "Hours",
    "IntentionLifetime",
    "IntentionSource",
    "LoadedConfig",
    "LogEntry",
    "MemberSummaries",
    "MessageType",
    "Metric",
    "MetricError",
    "ModelDefinition",
    "ObservationTable",
    "Perceived",
    "Period",
    "PeriodChange",
    "PeriodMean",
    "PersonalityMapper",
    "Phase",
    "PluginError",
    "PluginRecord",
    "Preset",
    "Pretext",
    "ProxyState",
    "ProxyTrigger",
    "RandomStreams",
    "Ratio",
    "Reading",
    "ReadingHabit",
    "RecordingSettings",
    "RegistrationError",
    "Registry",
    "RegistryError",
    "Reinforcement",
    "ReplacedWhole",
    "RunFailedError",
    "RunOutcome",
    "RunRecorder",
    "RunResult",
    "RunSettings",
    "RunTables",
    "RunValue",
    "ScheduledEvent",
    "Signal",
    "Simulation",
    "SimulationFailedError",
    "SimulationFinishedError",
    "Slot",
    "SpeakerView",
    "StepCompleted",
    "StepContext",
    "StreamMode",
    "StreamScope",
    "StreamSpec",
    "Subscription",
    "SummaryTable",
    "TaskAssignment",
    "TaskModel",
    "TimeGrid",
    "TimeSettings",
    "Traits",
    "UnknownNameError",
    "WeightedMean",
    "WorkRhythm",
    "analyze_experiment",
    "bind_schema",
    "check_experiment",
    "config_json_schema",
    "load_config",
    "load_experiment",
    "merge",
    "parse_config",
    "run_experiment",
    "run_single",
]
