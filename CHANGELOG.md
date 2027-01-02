# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the
project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.0] - 2027-01-02

This version adds simulated work, which the speech of the members can help or slow down, and
two other reactions to the dog: it distracts members from their work, and it can give them a
pretext to write. The article has none of them but the distraction, which it names among its
limitations without giving any size: they are assumptions of this project, without empirical
values.

Simulated work is off by default, and so is the pretext; the distraction has no effect without
tasks. A configuration written for version 0.1 therefore gives the same results, with new
columns: every case of the studies made with version 0.1.0 keeps its settings (ADR-0030).

### Added

- Simulated work, off by default (`tasks: none`): with `tasks: competence_gap`,
  each member works on one task at a time; the gap between the difficulty of the task and
  the competence of the member decides how long it takes, whether they become blocked and
  whether it fails. The next task comes from the list of the team, in order or by
  competence, or from a list for each member (`assignment`). Table `tasks`, summary `work`,
  example `examples/configs/tasks.yaml`, extension points `task_model` and
  `task_assignment` (ADR-0031).
- Work linked to speech, with the preset `work`: a blocked member may ask for help, more
  competent colleagues who read the request may answer, and a finished task gives news. An
  answer ends the blockage and lowers the risk that the task fails; it takes time from the
  one who answers. Sources of intentions `blocked`, `request_read` and `task_finished`,
  lifetime `until_resolved`, status `resolved`, extension point `help_model`
  (`tasks.help`), example `examples/configs/work.yaml` (ADR-0032).
- The analysis compares work between conditions: tasks completed per member, share of tasks
  that failed, share of the time blocked, share of the blockages with a request for help and
  hours until the request; `members.csv` and the comparisons of members include their work.
  Example experiment `examples/experiments/work_and_silence.yaml`. Kind of metric `RowMean`
  (ADR-0033).
- The sad dog can give members a pretext to write: small talk about it, without social risk, at
  most once per member and per episode (`reactions.pretext: small_talk`, off by default). These
  messages have the type `pretext`, which a configuration can no longer declare itself when the
  reaction is on. Extension point `pretext`, example experiment
  `examples/experiments/pretext.yaml` (ADR-0035).
- The proxy distracts members from their work: a member who sees it awake (sad or happy) at a
  consultation loses a share of their time at work until the next one, in proportion to their
  sensitivity (`reactions.distraction`, shares of 0.05 by default). No effect without tasks.
  Extension point `distraction`, column `distracted_hours` at the end of `tasks` and `work`,
  metric `distracted_time_share`, example experiment `examples/experiments/distraction.yaml`
  (ADR-0034).
- Columns about help at the end of `messages` (`reply_to`), `tasks`, `work` and `types`
  (`resolved`).
- Conscientiousness, drawn for each member (`traits.conscientiousness`) or given in `listed`
  (optional, 0.5), and the diligence at work that comes from it (`work_diligence`); they only
  have an effect with tasks. The draws of the other traits do not change (ADR-0031).
- Columns `conscientiousness`, `work_diligence` and `competence` at the end of `agents`
  (table and summary).

### Changed

- The analysis leaves out the metrics whose summary the experiment does not have: recorded by
  an earlier version (the command says so) or without any row (no tasks). The manifest lists
  them (`metrics_left_out`). The tables of results without tasks are the same as before
  (ADR-0033).
- The metric `silence_share` counts the intentions that had no point any more (`resolved`),
  which only exist with the preset `work`.
- With tasks, `blocked_time_share` counts the hours lost to the proxy among the hours of the
  members.
- The reference runs of the tests have these new columns and files; every former value is the
  same.

## [0.1.1] - 2027-01-01

Same model as version 0.1.0: the same configuration and the same seed give the same results,
and a study made with version 0.1.0 does not have to be run again. This version reduces the
memory taken by large experiments and by their analysis, and adds tools to the analysis:
groups of members, settings given after the runs, exposure to the proxy, and the gain
related to the composition of the teams. It also holds the plans, files and reports of three
studies made with version 0.1.0. Its number says that the model is that of 0.1.0: under
Semantic Versioning, added functions would call for 0.2.0, a number kept for the simulated
tasks, which will change the model.

### Added

- Every case of the studies (722, sensitivity analyses included) is compared by the tests
  with its configuration in version 0.1.0, and two runs with their results in that version
  (`tests/studies`). A default that changes, or a new setting that is active by default, can
  no longer change the meaning of a study unnoticed (ADR-0030).
- The plan of the study of compositions (how the effect of the proxy depends on the
  personalities in the team), written before any run:
  `docs/explorations/composition-study-plan.md`, and its 8 experiment files in
  `examples/experiments/compositions/` (76 000 runs, to be run with version 0.1.0), with
  two base files of frames, a README and a test of the files. No setting of the simulator
  is changed.
- Settings of an analysis given after the runs: `gasp-sim analyze DIR --settings FILE`
  (`analyze_experiment(..., settings_file=...)`), a YAML file with keys of the section
  `analysis:`, merged over the settings declared in the experiment file; the options
  replace it. The outputs list the settings changed after the runs, the manifest gives the
  file (`settings_file`) and a copy is written in the analysis (`settings.yaml`)
  (ADR-0027).
- Groups of members (`member_groups`, by number) and contrasts between groups
  (`member_contrasts`). With a reference cell, `member_cell_differences.csv` compares every
  group between every cell and the reference cell (level in every condition, gain over the
  baseline); `member_group_differences.csv` compares two groups in the same runs. Only
  members whose traits are the same in the runs compared are kept; the mean of a group is
  taken in every run first, then the Student interval over the repetitions; shares are
  also compared in log-odds. They apply to experiments recorded with version 0.1.0
  (ADR-0027).
- Setting `cell_metrics`: the metrics compared across the cells of a grid (`cells.csv`,
  `cell_differences.csv` and the figures across cells), among those with one value per run;
  by default those of the model, unchanged (ADR-0027).
- Metrics of GASP `alert_exposure` (consultations with the alert of the proxy, divided by
  the consultations) and `waiting_share` (share of the evaluations of the proxy after which
  it was waiting), over the whole run, without value when there is no proxy (ADR-0027).
- The settings of the analysis of the study of compositions given after the runs
  (`examples/experiments/compositions/analysis/`, one file for each of A1, A2, A3, B1 and
  the two files of option O1): groups of members, contrasts and the metrics compared
  across cells, for the contrasts P1, P3, P4 and P6 of its plan and the exposure to the
  proxy; the test of the files of the study checks them.
- The report of the results of the study of compositions:
  `docs/explorations/composition-study-results.md` (results of the model of version 0.1.0
  under its assumptions; tables only, with the commands that give the figures).
- The settings of the analysis of plan C of the study of compositions given after the
  runs (`examples/experiments/compositions/analysis/c_random_teams.yaml`): the section
  `composition` with the models M1 (means and spreads) and M2 (means and extreme members)
  of its plan; the README of the study says how to read the three tables.
- The plan of the robustness study of compositions, written before any run:
  `docs/explorations/robustness-study-plan.md`, and its 14 experiment files in
  `examples/experiments/robustness/` (84 000 runs, to be run with version 0.1.0): plans A1
  and A2 of the study of compositions with one setting of frame P changed at a time
  (perception of the climate, weight of the climate, weight of the courage) or other values
  of the compositions, with a README and a test of the files. No setting of the simulator
  is changed.
- The report of the results of the robustness study of compositions:
  `docs/explorations/robustness-study-results.md` (84 000 runs with version 0.1.0; tables
  only, with the commands that give the figures).
- The plan of the study of size, threshold and safety, written before any run:
  `docs/explorations/size-threshold-safety-study-plan.md`, and its 5 experiment files in
  `examples/experiments/size_threshold_safety/` (74 000 runs, to be run with version
  0.1.0): size of the team and threshold of the dog, with two weights of the climate as a
  targeted robustness check, distribution of psychological safety, and reinforcement
  (exploratory); with the settings of the analyses, a script that computes the sizes
  expected from the formulas of the model without the simulator, a README and a test of the
  files. No setting of the simulator is changed.
- The report of the results of the study of size, threshold and safety:
  `docs/explorations/size-threshold-safety-study-results.md` (74 000 runs with version
  0.1.0; tables only, with the commands that give the figures).
- `MemberSummaries.proportions` (columns compared that are shares), `Ratio(...,
  empty="no_value")` (an empty cell gives no value rather than 0),
  `ModelDefinition.single_value_metrics()` and `ExperimentAnalysis.settings_file`
  (ADR-0027).
- The gain of each team related to its composition: section `composition` of the
  settings of the analysis (`traits`, `responses`, `models`). For every team (a cell and a
  repetition, the same team in every condition), six descriptors of each column of the
  members (mean, standard deviation over the members, minimum, maximum, maximum minus mean,
  mean minus minimum) in `team_descriptors.csv`, with the level and the gain of every
  response; the correlation of every descriptor with them in
  `composition_correlations.csv` (interval from Fisher's transformation); linear models in
  `composition_effects.csv` (ordinary least squares, HC3 standard errors, Student
  intervals, coefficients per unit and per standard deviation, inflation factors, R², a
  status when a model cannot be fitted). They apply to experiments recorded with version
  0.1.0 (ADR-0028).
- A column `reason` at the end of `cell_differences.csv`, `member_cell_differences.csv`
  and `member_group_differences.csv`: why a row has no repetition compared, empty
  otherwise (ADR-0028).

### Changed

- The READMEs of the studies and of the sensitivity analyses name version 0.1.0 as their
  reference version, and their frames P and D are described as the defaults of that version
  (comments only, no setting changes). The tests that compared these frames with the current
  defaults are removed (ADR-0030).
- The report of the results of the study of compositions is revised after the robustness
  study: a positive gain of the proxy is set by construction (members react to the dog by
  assumption), and the size of the gain and of the reduction of the Gini are values of
  frame P; no number changes.
- The same report is revised after the study of size, threshold and safety: an anxious
  member hardly reaches the others in teams of 8 and 12, with a reservation for teams of 4,
  and the targeting of quiet teams depends on the threshold of the dog; no number changes.
- Analyses of GASP have rows for the two metrics of the exposure to the proxy in
  `condition_means.csv`, `paired_differences.csv` and `run_values.csv`; the other rows are
  unchanged. A metric without any pair in a cell (no value in the baseline) is left out of
  the figure `differences`; in the figures across cells, a panel without difference says
  why, and a map shows the condition itself (ADR-0027).
- `gasp-sim analyze` checks groups of members and the composition before creating the
  directory of the analysis: settings refused leave no directory behind (ADR-0028).
- README, analysis: a paragraph split in two, and how to compare two analyses of the same
  runs on different computers (a relative tolerance, the last digits can differ).

### Fixed

- `gasp-sim analyze` no longer keeps the summaries of every run in memory: they are read one
  run at a time, and only the values of the metrics, the curves and the summaries of the
  members are kept. On 24 000 runs with windows of 30 minutes (3.84 million rows), it takes
  0.9 GB instead of 5.9 GB. The tables and figures are the same, byte for byte, and metrics
  written by extensions work unchanged. A summary whose rows are no longer in the order of
  the runs (a file sorted in a spreadsheet) is now refused, with the command that writes
  it again (ADR-0029).
- `gasp-sim experiment` no longer keeps the summaries of every run in memory when it
  gathers them at the end: one run is read and written at a time, so the memory taken by
  this step does not grow with the number of rows. An experiment of 24 000 runs with
  windows of 30 minutes had been stopped for lack of memory at that point on a computer
  with 8 GB, once its runs were completed. The files are the same, byte for byte.

## [0.1.0] - 2026-12-13

First test version, published on GitHub for colleagues to try (not on PyPI). It runs the
GASP model of the affective proxy against its control condition: a team whose climate
follows its participation, members with Big Five personalities who have things to say
(typed messages with a social risk) and decide whether to say them, the dog GASP and the
reactions of the members; one run at a time or experiments of paired runs, analysed with
paired differences, intervals, figures, comparisons across the cells of a grid and the
results of every member. Simulated tasks, the other reactions to the proxy (pretext,
distraction) and the interface for researchers who do not code come in later versions.
The results of the model are exploratory: its parameters are assumptions, not calibrated
on data (see the Architecture Decision Records in `docs/adr/`). Since everything is new in a first
version, the sections below list what was built step by step; "Changed" and "Fixed"
describe changes made during development.

### Added

- Release of version 0.1.0: issue forms for bug reports and for feedback or questions
  (`.github/ISSUE_TEMPLATE/`); a test that the version is the same in `pyproject.toml` and
  `CITATION.cff`, that a released version has its section in this file, and that the issue
  forms are valid YAML; a section of the README for researchers (installation from the
  archive of a release, a first experiment, reading the CSV files in Excel set to French,
  reporting a problem); the release procedure in `CONTRIBUTING.md`.

- Results of the members and comparisons between cells (ADR-0026):
  - summary `agents` (`summary/agents.csv`), one row per member as at the start of the
    run: the columns of the table `agents` without the time, recorded at both levels and
    concatenated by experiments, so that the traits of the members are kept at the level
    `summary`. The reference runs gain this file; their other files are unchanged;
  - `ModelDefinition.members` (`MemberSummaries`: the summary of the traits, the
    summaries of the results, the columns compared); GASP declares `agents`, `agent_run`,
    and compares speech per consultation and messages;
  - `gasp-sim analyze` writes `members.csv` (one row per member of every completed run:
    condition, cell, repetition, seed, traits, results) and `member_differences.csv`
    (every member, condition - baseline, in the runs of the same repetition; empty when
    the traits of the member differ between the two runs, and reported);
  - analysis setting `reference_cell` and option `--reference-cell AXIS=VALUE`: every
    cell is compared with the reference cell in `cell_differences.csv`, repetition by
    repetition, for the metrics across cells: difference of level in every condition and
    difference of the gains over the baseline (an interaction). Checked before the runs
    when declared in the experiment file;
  - analysis setting `decline_start_hours` and option `--decline-start-hours H`: length of
    the start period of the metrics of kind `PeriodChange` (the decline of participation),
    after the warm-up; the default (the first time window) is unchanged.
- Continuous integration also runs the tests on Windows (Python 3.14), as decided for
  version 0.1 (ADR-0023).
- A first set of sensitivity analyses (step 7c2): 33 experiment files in
  `examples/experiments/sensitivity/` (one setting at a time around three frames, maps of
  the decline of participation and of the gain of GASP), with a README, two base files of
  frames that start from the stationary state of the intentions, and the report
  `docs/explorations/sensitivity-analyses.md` (a new section of the documentation,
  "Explorations"). No setting of the simulator is changed.
- Tools for sensitivity analyses (ADR-0025):
  - axes of linked values in the grid of an experiment: a named axis whose values are
    groups of settings that vary together (`set`, optional `labels`); its column in
    `runs.csv` holds the label;
  - dotted paths in overrides (cells of the grid, conditions); a path that enters a table
    replaced as a whole changes one existing entry, such as
    `message_types.help_request.social_risk`;
  - a condition may replace a component that the grid varies inside (`proxy: none` with a
    grid over `proxy.trigger.threshold`): the values of the grid have no effect in that
    condition, and a warning says so;
  - metric kind `PeriodChange` (start minus end of a measure per window) and the GASP
    metric `participation_decline`;
  - `ModelDefinition.cell_metrics` (GASP: participation and its decline), the table
    `cells.csv` and the figures across cells (`across_<metric>` along one axis, maps
    `map_<metric>_<condition>` over two axes, one per combination of the others);
  - setting `initial_intentions: empty | stationary` (default `empty`): with `stationary`,
    each member starts in the stationary state of its intentions, drawn from the new
    random stream `initial_intentions` (identifier 9).


- Analysis of experiments (ADR-0024): command `gasp-sim analyze DIRECTORY [--baseline NAME]
  [--warmup-hours H] [--format png|svg|pdf] [--figures/--no-figures]` and API
  `analyze_experiment`. Every condition is compared with a baseline, run by run (paired
  by seed): mean difference with its 95 % Student interval and the share of pairs above
  the baseline, on the scale of each metric and, for proportions, in log-odds; means per
  condition; curves per time window; a warm-up excluded from every run of every condition
  by the metrics per window. Outputs in `analysis-<date>-<time>/` inside the experiment:
  `paired_differences.csv`, `condition_means.csv`, `curves.csv`, `run_values.csv`,
  `manifest.json` and `figures/` (curves, distributions, paired differences, effect per
  message type ordered by social risk), identical when an analysis is repeated.
- Section `analysis:` of experiment files (`baseline`, `warmup_hours`, `figures`,
  `figure_format`), declared before the runs; the outputs say when the command changed it.
- Metrics declared by a model (`ModelDefinition.metrics`, `primary_metric`): kinds
  `PeriodMean`, `RunValue`, `Ratio`, `WeightedMean`, `Gini`. GASP compares participation,
  speech per consultation, messages per member, perceived climate, the mean social risk of
  the messages expressed, the expression rate and the silence share per message type, and
  two Gini coefficients of speech.
- The example experiments set time windows of 30 minutes (one per cycle) and the baseline
  `control`.
- Experiments (ADR-0023): an experiment file runs paired runs around a configuration
  file, with conditions, a grid of settings (dotted paths such as
  `reactions.courage.weight`) and seeds (`{first, count}` or a list), the same in every
  condition and cell. Command `gasp-sim experiment FILE [--output DIR] [--jobs N]
  [--resume DIR] [--dry-run]`; API `load_experiment`, `check_experiment`,
  `run_experiment`. Every case is checked before anything runs; runs are executed in
  processes started with `spawn` (by default the available processors but one); files are
  identical whatever the number of processes. Outputs: `runs.csv`, the summaries of every
  run concatenated in `summary/`, each run in `runs/`, a manifest; `summary` level by
  default. A failed run does not stop the others; an interrupted experiment is resumed.
- Examples `examples/experiments/proxy_vs_control.yaml` and `speech_models.yaml`, the runs
  of the explorations of steps 6.2 and 6.4b.
- Configuration overrides: `load_config`, `parse_config`, `ModelDefinition.load` and
  `ModelDefinition.parse` take settings merged over those of the file as if written in it;
  `read_yaml` reads YAML as configuration files are read; `software_versions` gives the
  versions written in manifests.
- Continuous integration also runs the tests on macOS (Python 3.14); the job names of
  the Linux tests are unchanged.
- `.gitattributes`: Unix line endings in the working tree on every platform, so that
  reference files compare byte for byte on Windows checkouts too.

- Social risk of message types (ADR-0022): `social_risk`, from 0 to 1 (0 by default), a
  fixed property of each type. The six default types: `help_request` 1.0, `disagreement`
  1.0, `question` 0.6, `help_response` 0.3, `status_update` 0.3, `socio_emotional` 0.1
  (modelling assumptions; the order rests on the literature on psychological safety and
  voice, the values are to be explored); `generic` 0.
- Fear of isolation (ADR-0022): `big_five` draws neuroticism (slot `traits.neuroticism`,
  from the fifth personality seed, so extraversion and agreeableness keep their draws);
  `fear_of_isolation` is a range of neuroticism; `fixed` gives 0.5.
- The probability of expressing a message falls with `fear_risk_weight × fear × risk`
  (`fear_risk_weight` 2 for `logistic`, 0 for `linear`); one probability per type. The
  probability of speaking, used by the gate of `gate_then_choose`, is the one of a message
  of risk 0.
- Courage `fear` (weight 0.8): the alert lowers the fear of isolation with which a member
  decides; it helps most with risky messages. `climate` stays the default.
- Outputs: `neuroticism` and `fear_of_isolation` in `agents`; `mean_neuroticism` in
  `windows` and `run`; `social_risk` in `message_types` and `types`; `decision_fear` in
  `consultations`; `alert_decisions` and `expressed_with_alert` in `intentions`;
  `decisions`, `decisions_with_alert`, `expressed_with_alert` and `expressed_without_alert`
  in `types`. The columns about the alert are descriptive: the effect of the proxy is
  measured against the paired control condition.
- `FearCourage` in `gasp_sim.model.reactions`; `SOCIAL_RISKS` and `SPEECH_INTERCEPTS` in
  `gasp_sim.model.config`.

- Message types and intentions (ADR-0021, refining ADR-0004): `message_types` gives each
  type a code, a domain (`task`, `socio_emotional`, `unspecified`), the source of its
  intentions (`always`, or `rate` with `per_hour`) and their lifetime (`consultation`, or
  `hours`). A member has at most one pending intention per type; a new one replaces the
  pending one. A rate of 0 switches a type off without shifting the draws of the others.
- Expression policies (ADR-0021): `expression_policy: independent` (default; each pending
  intention expressed or not) or `gate_then_choose` (decide to speak, then express one).
- Speech models as presets: `single_type` (the article's), `independent_types`,
  `two_stage` and `intentions` (the default: six types at 0.5 per working hour, pending
  for at most 2 hours). The six default types are a simplified adaptation inspired by
  Bales (1950); their rates and lifetimes are modelling assumptions without empirical
  basis yet.
- A list of presets, applied in order: `preset: [article, two_stage]`. A field marked
  `ReplacedWhole` (`message_types`) is replaced as a whole by a later preset or the file.
- Components inside the sections of a mapping of named sections (`dict[str, Section]`),
  with short forms, error locations, duration checks and resolved configuration.
- End of a run in the engine: `Simulation(end_phases=...)` and `Simulation.finish()`, which
  runs them once at the first tick not executed; `run_single` calls it. A finished
  simulation cannot step again (`SimulationFinishedError`).
- Outputs: tables `message_types` and `intentions` (one row per intention: how it ended,
  its age, the occasions let pass, the message that expressed it; intentions still pending
  are reported at the end of the run); summary `types` (intentions and share of silence by
  type); columns `pending_intentions`, `messages_sent` and `gate_passed` in
  `consultations`, `intention` and `intention_age_hours` in `messages`.
- Example files `article_intentions.yaml` and `article_two_stage.yaml` and their
  reference runs; new random stream `intentions` (identifier 8).
- Public API: the extension points `intention_source`, `intention_lifetime` and
  `expression_policy` and their protocols, `MessageType`, `ReplacedWhole`,
  `SimulationFinishedError`.

- Big Five personality (ADR-0020): `personality: big_five` (default) draws extraversion
  and agreeableness for each member (beta distribution of mean 0.5 and standard deviation
  0.15 by default, or any distribution), each trait from its own random sub-stream;
  `personality: listed` gives the profile of each member. Each parameter is a linear
  function of its trait (`low`, `high`): `proxy_sensitivity` from agreeableness,
  `reward_sensitivity` and `speak_propensity` from extraversion.
- Propensity to speak in the probability of speaking: `propensity_weight` (1 for
  `logistic`, 0 for `linear`); `fixed` has a neutral `speak_propensity` of 0.5.
- Outputs: `extraversion`, `agreeableness` and `speak_propensity` in the table `agents`;
  `mean_extraversion` and `mean_agreeableness` in the summaries `windows` and `run`.
- Example file `examples/configs/article_big_five.yaml` and its reference run.
- A configuration whose `listed` personality does not give one profile per member is
  refused by `gasp-sim validate`.
- `Registry.create` also builds the components declared in a section of the parameters of
  a component, and passes them to the factory under their path (`"traits.extraversion"`).

- The affective proxy (ADR-0019): `proxy: gasp` (default) or `proxy: none` (control
  condition). GASP naps, waits (sad) when its trigger fires and celebrates (happy) when
  communication resumes; triggers `silence` (default, 0.5 hour without any message) and
  `participation` (share of members who wrote during a window below a threshold);
  `celebrating_hours`, `evaluation_period_hours`, `start_after_hours`. The proxy does not
  react before it has observed a full window.
- Reactions of the members (ADR-0019): `reactions.courage` (`climate`, default 0.2, or
  `log_odds`) raises the decision to speak when the alert is seen;
  `reactions.reinforcement` (`climate`, off by default) moves the impression of the climate
  towards 1 once per episode, fully for authors and by `bystander_share` for the others.
- `personality: fixed` gives every member a `proxy_sensitivity` and a
  `reward_sensitivity` (1 by default).
- Outputs: table `proxy_states` (empty without proxy); columns `alert_seen`,
  `reward_seen`, `reward_role` and `decision_climate` in `consultations`, sensitivities in
  `agents`, exposure to the proxy and time in each state in the summaries.
- Example file `examples/configs/article_control.yaml` (the control condition of
  `article.yaml`).
- Reference runs of `article.yaml` and `article_control.yaml` (seed 42), compared at every
  test run; update them on purpose with `uv run python -m tests.regression.reference_runs`.
- Public API: the extension points `affective_proxy`, `proxy_trigger`,
  `personality_mapper`, `courage` and `reinforcement` and their protocols.

- Short forms of components (ADR-0018): a component whose settings keep their defaults
  can be written by its name alone (`perception: shared`), also inside components and in
  presets; it keeps the settings the preset gives to the same component.
- Components inside components (ADR-0018): the parameters of a component may contain
  slots, with the same validation, error locations, preset merging, duration checks,
  resolved configuration and JSON Schema as at the top level; `Registry.create` builds
  them first and passes them to the factory.
- Components and presets cannot be named `yes`, `no`, `on`, `off`, `true`, `false` or
  `null`, which YAML reads as booleans or null.

- GASP model, control condition (`gasp_sim.model`, ADR-0017): team of 3 to 12 members,
  team channel, reading habits (`recent`, `unread`, `last_messages`), perception of the
  climate (`shared`, `individual_memory`), climate rules (`ema` with an inertia in hours,
  `threshold`), probability of speaking (`logistic`, `linear`), distributions (`uniform`,
  `beta`, `constant`), synchronous rhythm; presets `article` and `article_threshold`;
  tables `agents`, `consultations`, `messages`, `climate` and summaries `windows`, `run`,
  `agent_run`. `gasp-sim validate` and `gasp-sim run` now run it.
- Example configuration files `examples/configs/article.yaml` and
  `examples/configs/default.yaml`.
- `ModelDefinition.checks`: warnings that only a model can give (here, time windows
  shorter than the time between two consultations).
- A run length given by a file (`days` or `hours`) replaces that of its preset.
- Import rule: the GASP model never reads configuration files.

- Command line (ADR-0016): `gasp-sim validate CONFIG [--resolved]` and
  `gasp-sim run CONFIG [--output DIR] [--run-id ID]`; runs are recorded in `results/` by
  default.
- Model definitions and single runs (`gasp_sim.experiment`, ADR-0016): `ModelDefinition`
  (schema, registry, installed plugins, build, tables, summaries, headline values) and
  `run_single`, with `RunResult` and `RunFailedError`.
- Run length in working hours: `hours`, as an alternative to `days` (exactly one of the
  two); `RunSettings.run_ticks()`.
- Records of loaded plugins (`PluginRecord`): kind, and name and version of the installed
  package that provides the plugin.
- `RunRecorder.run_rows`: rows of the summaries of the whole run.
- Optional durations (`Hours | None`, `ExactHours | None`) are checked like other
  durations.

- Recording of outputs (`gasp_sim.recording`, ADR-0015): models publish observations on
  the notification bus; a run recorder writes one CSV table per observation type (level
  `full`), summary tables computed during the run by aggregators (levels `full` and
  `summary`, per time window and per run), the resolved configuration and a JSON manifest
  (status, versions, seed, settings, and the definition of every column), in one directory
  per run. Rows are written at the end of every simulated day; a failed run is marked as
  such without hiding the error.
- `recording:` block in the common run settings (`level`, `window_hours`).
- Toy chatter example: observations `Decision` and `MessageSent`, tables
  `consultations` and `messages`, summaries `windows` and `run`, and `run.py --output DIR`.
- Configuration files (`gasp_sim.config`, ADR-0014): YAML files validated strictly
  against a pydantic schema, with every problem listed at once with its location and the
  rule broken (unknown settings with suggestions, no silent conversion, settings written
  twice, durations that are not whole numbers of ticks); rounded durations reported as
  warnings; presets merged with the file; resolved, frozen configuration that loads back
  identically; JSON Schema export including the parameters of every component.
- Registry of extension points, components and presets (`gasp_sim.registry`, ADR-0014),
  filled by built-in code, installed plugins (entry points) and local plugins listed in a
  configuration file; registering a name twice is an error.
- Settings common to every run (`RunSettings`: seed, length in days or hours, stream
  mode, time grid, preset, plugins) and duration fields `Hours` and `ExactHours`.
- New dependencies: pydantic and PyYAML.
- Toy chatter example: replaceable speaking rule (`constant`, `feedback`), configuration
  schema, preset `no_feedback`, example plugin adding a `threshold` rule, three example
  files, and `run.py` now runs a configuration file (its reference run is unchanged).
- Day-start phases (`Simulation(day_start_phases=...)`): run at the first tick of each
  working day with their own step context, before the events of that tick are released
  (ADR-0013).
- `Simulation.run_days(days)`.
- Example model `examples/toy_chatter` (toy model, no scientific value) written with the
  public API only, with tests and a first check that named and single random-stream
  modes give statistically equivalent results (ADR-0002).
- Engine simulation loop (`gasp_sim.core.simulation`): phases run in order at every
  tick, `DayStarted` published before the events of the first tick of each day,
  `StepCompleted` after each tick, failed simulations cannot be resumed.
- Step context (`gasp_sim.core.context`), phase interface (`gasp_sim.core.phases`) and
  deferred logs (`gasp_sim.core.deferred`) guaranteeing synchronous perception.
- First public API (`gasp_sim.api`) for model and extension developers.
- Engine events (`gasp_sim.core.events`): queue of future events released tick by tick
  in total order (tick, priority, order of scheduling), lazy cancellation by handle, and a
  synchronous notification bus delivering to subscribers in order of subscription.
- Engine random streams (`gasp_sim.core.rng`): named streams derived from one run seed
  by explicit keys, per-agent substreams, pinned PCG64DXSM bit generator, single-stream
  verification mode.
- Engine clock (`gasp_sim.core.clock`): 5-minute ticks and 8-hour working days by
  default, day boundaries, conversion of durations from hours to ticks with a warning on
  rounding.
- Pytest treats unexpected warnings as errors.
- Project skeleton: `src/` layout with the `gasp_sim` package and its subpackages,
  `gasp-sim --version` command, smoke tests.
- Development tooling: uv with a committed lockfile, hatchling, ruff, mypy (strict),
  pytest with coverage, Hypothesis profiles, import-linter layer rules, pre-commit hooks.
- Continuous integration on GitHub Actions (lint, types, layer rules, tests on Python
  3.12 to 3.15, documentation build).
- Sphinx documentation with MyST and numpydoc, including the Architecture Decision
  Records 0001 to 0022.
- README: current status, how to run the example model, and BibTeX entries for the
  software and the paper.

### Changed

- Development status: Alpha (was Pre-Alpha). The README cites a release by its tag and
  commit.
- Experiments (ADR-0025): a condition that replaces a component the grid varies inside is
  accepted with a warning; before, it was refused when written as a short form
  (`proxy: none`), and accepted without a word when written as a group with another
  `type`. The resolved configuration has a new setting, `initial_intentions` (`empty`), and
  the reference runs change only by it.
- **New dependencies:** scipy (Student intervals) and matplotlib (figures) (ADR-0024).
- Summaries `windows` and `run`: new last column `climate_updates`, the number of updates of
  the climate over which the mean participation is taken; the other columns do not change.
- `ModelDefinition` has two new fields, `metrics` and `primary_metric` (empty by default).

- **Each speech model sets its intercept** (ADR-0022), so that an average member speaks
  at about 38 % of their consultations: `single_type` and `two_stage` −0.5,
  `independent_types` −2.0, `intentions` −1.27 (the new default of `logistic`). A speech
  preset sets `expression: {type: logistic, intercept: ...}`: give it before a preset that
  chooses `linear`. Files without preset change results (intercept, risks, neuroticism);
  files with the `article` preset do not (new columns only); `article_intentions.yaml`
  changes, `article_two_stage.yaml` keeps its participation but chooses other types.
- **Extension API:** the `Courage` protocol has a new method `fear_of_isolation(fear, *,
  alert, sensitivity)`; a courage written by an extension must add it.
- `listed` personalities require `neuroticism` in every profile.
- `consultations.probability` is the probability of a message of risk 0 (the same as
  before with the single type `generic`).
- **The default speech model is `intentions`** (ADR-0021): files without preset change
  results. With the values of this step, the default model shows no decline of
  participation in the control condition and almost no effect of the proxy; this is a
  known state of step 6.4a, to be revisited with the social risk and the intercept in
  step 6.4b. Files with the `article` preset give the same results as before (new columns
  and tables only).
- `speech_per_consultation` in `agent_run` counts the consultations at which a member
  wrote, not their messages (the same with a single type).
- `preset` accepts a list of names; an invalid value now reads "must be the name of a
  preset or a list of preset names".
- The default personality is `big_five`, and the default courage weight is 0.4 (`log_odds`:
  0.8): files without preset change results; files with the `article` preset do not.
- The default standard deviation of the `beta` distribution is 0.15 (was 0.1).
- **The `article` preset now includes the proxy GASP** (participation trigger, threshold
  0.5). Add `proxy: none` to a file that uses it to run the control condition, which gives
  the same results as before.
- Extension API: the perception protocol has a new method `keeps_impression()`;
  `ModelDefinition.checks` may raise `ConfigError` for settings that cannot work together.
- Error messages say "an" before names starting with a vowel ("choose an
  affective_proxy").

### Fixed

- `CONTRIBUTING.md` still said that Windows was not tested.
- Windows: `config.yaml` of a run is written with Unix line endings, like every other file,
  so that it is identical on every system; the figures listed in the manifest of an
  analysis use forward slashes (`figures/curves.png`) on every system; the default number
  of processes of an experiment, and any number given, is limited to 61 on Windows, the
  most a process pool accepts there (`WINDOWS_MAX_PROCESSES`); `gasp-sim run` reports a
  directory of the run that already exists in the same words on every system ("the
  directory of the run already exists: ...") instead of the message of the system; the
  script of the toy chatter shows a path on another drive whole instead of failing.
- Figures of an analysis could differ in the last digits of positions (1e-10 of a point)
  when two analyses ran in one process; the positions of the axes are now rounded and the
  files are identical again (ADR-0025).

[Unreleased]: https://github.com/Iannyck/gasp-sim/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/Iannyck/gasp-sim/releases/tag/v0.2.0
[0.1.1]: https://github.com/Iannyck/gasp-sim/releases/tag/v0.1.1
[0.1.0]: https://github.com/Iannyck/gasp-sim/releases/tag/v0.1.0
