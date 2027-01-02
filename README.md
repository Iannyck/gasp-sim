# gasp-sim

[![CI](https://github.com/Iannyck/gasp-sim/actions/workflows/ci.yml/badge.svg)](https://github.com/Iannyck/gasp-sim/actions/workflows/ci.yml)

Python agent-based simulator testing whether a gamified affective social proxy (GASP, a
virtual pet) can break the spiral of silence in remote Agile teams. Configurable without
coding, extensible by developers.

> **Status: alpha, version 0.2.0 (a test version).** The GASP model runs with the
> affective proxy GASP and in its control condition (team, climate, typed messages and
> what members have to say, decisions to speak, the dog, the reactions of the members and
> their Big Five personalities, the social risk of messages), with or without simulated
> work, from a configuration file and the `gasp-sim` command, one run at a time or as
> experiments of paired runs, analysed with paired differences, intervals, figures,
> comparisons across cells, the results of every member or group of members, and the
> composition of the teams. An interface for researchers who do not code is not there yet.
> The parameters of the model are assumptions, not calibrated on data: its results are
> exploratory.
>
> **The default settings do not show the whole model:** simulated work and the pretext are
> off, so that the files of earlier studies keep their meaning and the default stays close to
> the article. Start from `examples/configs/work.yaml` for a team that works.

## Background

The simulator extends the Monte Carlo model of *Mitigating the Spiral of Silence in Remote
Agile Teams through Gamified Affective Social Proxies* (Vy, Imbeau & Bouchard, IEEE GEM
2026, accepted). It adds agents with different personalities, typed messages, simulated
tasks and per-agent work rhythms. The model is described with the ODD protocol, and every
structural decision is recorded as an Architecture Decision Record in [`docs/adr/`](docs/adr/).

## Installation

No programming is needed. The simulator runs on Linux, macOS and Windows.

1. **Download a release.** On the [Releases page](https://github.com/Iannyck/gasp-sim/releases),
   take the latest version (0.2.0) and download the archive *Source code (zip)*; unzip it.
2. **Install uv**, the tool that installs the simulator and the Python it needs, by
   following [its installation page](https://docs.astral.sh/uv/getting-started/installation/)
   (one command to paste in a terminal).
3. **Open a terminal in the unzipped folder** (on macOS, type `cd ` in the Terminal, then
   drag the folder into its window and press Enter; on Windows, right-click the folder and
   choose *Open in Terminal*), then run:

   ```bash
   uv sync
   uv run gasp-sim run examples/configs/article.yaml
   ```

   The first command installs the simulator, with Python 3.14 if your computer does not
   have it (once, a few minutes); the second runs one simulation and prints where its
   results are, in `results/`.

To follow the development version, or to work on the code, clone the repository instead
(see [CONTRIBUTING.md](CONTRIBUTING.md)).

The tests run on Linux, macOS and Windows. On Windows, the same commands work in
PowerShell. When the output of a command is redirected to a file, the arrow `→` of error
messages (`expression → climate_weight`) may show as `→`: only the display differs.

### A first experiment

```bash
uv run gasp-sim experiment examples/experiments/proxy_vs_control.yaml
```

This runs 100 teams without the dog and the same 100 teams with it (a few seconds to a
minute). The command ends by printing the directory of the experiment, after `results:`,
for example `results/proxy_vs_control-20261213-181723`. Analyse it with that name:

```bash
uv run gasp-sim analyze results/proxy_vs_control-20261213-181723
```

Among other lines, the analysis prints `gasp: +0.0824 [+0.0789, +0.0859]`: the mean
participation is 0.082 higher with the dog than in the same teams without it, with its
95 % interval. Tables and figures are in a new directory `analysis-...` inside the
experiment. The sections below explain the files, the settings and the measures.

### Opening the CSV files

The tables are CSV files with a comma between columns and a point as decimal mark (UTF-8).
Excel set to French expects semicolons and decimal commas: rather than opening a file
directly, use *Data > From Text/CSV* (*Données > À partir d'un fichier texte/CSV*), choose
the comma as delimiter, and if numbers are read as text, change the type of their columns
*using locale* English (United States) in the window that opens (*Transform Data*).
LibreOffice Calc asks for the separator and the decimal mark when it opens a CSV file.
Save a table that you sort or edit under another name, outside the directory of the
results: the analysis reads the files of `summary/` in the order they were written.

## Quick start (no coding required)

A run is described by a configuration file (YAML). Eight commented examples are in
[`examples/configs`](examples/configs/):

- `article.yaml`: the setting of the article's simulation, with the dog GASP (independent
  re-implementation: 8 members, 50 working hours, consultations every 30 minutes);
- `article_control.yaml`: the same setting without the dog (`proxy: none`), the control
  condition; with the same seed, both files give the same team and the same draws;
- `article_big_five.yaml`: the same setting with members of different personalities
  (Big Five), which lifts a limitation noted by the article;
- `article_intentions.yaml` and `article_two_stage.yaml`: the same setting with other
  speech models (see below);
- `tasks.yaml`: the default model with simulated work (see below);
- `work.yaml`: the same, with work linked to speech: blocked members may ask for help;
- `default.yaml`: every setting of the model with its default value and what it means.

```bash
uv run gasp-sim validate examples/configs/default.yaml             # check a file
uv run gasp-sim validate examples/configs/default.yaml --resolved  # every setting
uv run gasp-sim run examples/configs/article.yaml                  # run and record
uv run gasp-sim run examples/configs/article_control.yaml          # control condition
```

`gasp-sim run` creates a new directory in `results/` with the resolved configuration, a
manifest describing the run and every column, the tables (one row per message type,
consultation, message, intention, update of the climate, evaluation of the proxy and task)
and the summaries (per working day, per run, per member and per message type), in CSV. The
modelling assumptions are described in
[`docs/adr/0017-gasp-model-control-condition.md`](docs/adr/0017-gasp-model-control-condition.md)
(team, climate, decision to speak) and
[`docs/adr/0019-gasp-proxy-and-reactions.md`](docs/adr/0019-gasp-proxy-and-reactions.md)
(the proxy and the reactions of the members) and
[`docs/adr/0020-big-five-personality.md`](docs/adr/0020-big-five-personality.md)
(personalities) and
[`docs/adr/0021-message-types-intentions-and-expression-policies.md`](docs/adr/0021-message-types-intentions-and-expression-policies.md)
(what members have to say and what they dare to say) and
[`docs/adr/0022-social-risk-fear-of-isolation-and-speech-baseline.md`](docs/adr/0022-social-risk-fear-of-isolation-and-speech-baseline.md)
(the social risk of messages and the fear of isolation) and
[`docs/adr/0031-simulated-work.md`](docs/adr/0031-simulated-work.md) (tasks) and
[`docs/adr/0032-work-and-speech.md`](docs/adr/0032-work-and-speech.md) (help) and
[`docs/adr/0034-distraction-by-the-proxy.md`](docs/adr/0034-distraction-by-the-proxy.md)
(distraction) and
[`docs/adr/0035-pretext-given-by-the-proxy.md`](docs/adr/0035-pretext-given-by-the-proxy.md)
(pretext).

### Choosing a speech model

Members have *intentions* (what they have to say), of several types of messages, and
decide whether to *express* them (what they dare to say). Four speech models are presets,
combined with a setting in a list (`preset: [article, two_stage]`):

- `single_type`: one type, always present, the article's model (what `article` gives);
- `independent_types`: six types, always present, each expressed or not;
- `two_stage`: six types, always present; decide to speak, then say one thing;
- `intentions` (the default): six types that appear at a rate and wait at most 2 hours.

Each type has a *social risk*, from 0 to 1: asking for help and disagreeing are the most
exposed. A riskier message is less often expressed, the more so as the member fears
isolation (from neuroticism). Each speech model sets the baseline of speech so that an
average member speaks at about 38 % of their consultations. It does so with the
`logistic` probability: a preset of your own that chooses `linear` goes after the speech
model in the list.

Compare runs only with the same speech model: participation does not mean the same thing
from one model to another. To compare a team with and without a type of message, set the
rate of that type to 0 rather than removing it: the random draws of the other types then
stay the same. To switch the social risk off, set `fear_risk_weight: 0` in `expression`.

The columns about the alert of the proxy (`speech_with_alert`, `decisions_with_alert`...)
describe what happened: the alert comes when the climate is already low. The effect of
the proxy is the difference with the control condition, run with the same seed.

### Giving the members work to do

Simulated work is off by default. With `tasks: competence_gap`, each member works on one task
at a time. A task too hard for the competence of the member takes longer, blocks them more
often and fails more often; conscientious members fail less often. Free members take the next
task of the team, or one that suits them (`assignment: by_competence`), or have a list of
their own (`assignment: individual`).

With this setting alone, work does not change what members say. The preset `work` adds the
link (`preset: work`, or `preset: [article, work]`): a blocked member has something to ask,
the more competent colleagues who read the request have something to answer, and a finished
task is news to share. Whether they dare to write it is decided as for any other message.
An answer ends the blockage and lowers the risk of failure; it takes 15 minutes from the
one who answers.

The article has no tasks, and no value comes from data. In this model speaking helps work
*by construction*: it can tell how much silence costs under its assumptions, not that
silence has a cost in real teams. Results are in `tables/tasks.csv` (one row per task),
`summary/work.csv` (one row per member) and the column `reply_to` of `tables/messages.csv`.

The experiment `examples/experiments/work_and_silence.yaml` compares a team without the dog,
the same team if nobody ever writes, and the team with the dog. `gasp-sim analyze` gives the
tasks completed per member, the share of tasks that failed, the share of the time blocked,
the share of the blockages with a request for help, and the hours until the request.

The dog also has a cost: a member who sees it awake, sad or happy, loses a share of their
time at work until they next consult the channel (`reactions.distraction`, 5 % for the most
sensitive member, about half for an average one). It costs nothing while it sleeps. The
article names this limitation without giving any size, and **this share largely decides
whether the dog helps or harms the work**: do not draw a conclusion from one value. The
experiment `examples/experiments/distraction.yaml` runs several shares and shows where the
balance tips; to leave the distraction out, set `alert_share` and `reward_share` to 0.

By default, the sad dog gives members the **courage** to say what they already have to say. It
can also give them a **pretext** to say something else, small talk about the dog without social
risk: `reactions: {pretext: small_talk}`, off by default, with or without tasks. These messages
have a type of their own, `pretext`, so they can be told from the others in the results.
**Participation alone does not show which of the two is at work**: read `expression_rate` and
`help_request_share` beside it. The experiment `examples/experiments/pretext.yaml` compares them
([`docs/adr/0035-pretext-given-by-the-proxy.md`](docs/adr/0035-pretext-given-by-the-proxy.md)).

### Running an experiment

An *experiment file* runs many runs around one configuration file: several conditions
(for example without and with the dog), several values of some settings (a *grid*), and
many seeds. Two commented examples are in
[`examples/experiments`](examples/experiments/):

```yaml
name: proxy_vs_control
base: ../configs/article.yaml     # an ordinary configuration file
seeds: {first: 1, count: 100}     # 100 repetitions
conditions:                       # the same seeds in every condition: paired runs
  control: {proxy: none}
  gasp: {}
grid:                             # optional: every combination of these values
  reactions.courage.weight: [0.1, 0.2, 0.4]
```

```bash
uv run gasp-sim experiment examples/experiments/proxy_vs_control.yaml --dry-run  # check
uv run gasp-sim experiment examples/experiments/proxy_vs_control.yaml            # run
```

Settings of a condition or of the grid are merged over the base file as if they had been
written in it; `reactions.courage.weight` names one setting, and
`message_types.help_request.social_risk` changes one message type and keeps the others.
The seed of the base file is replaced by those of the experiment.

Settings that must change together form one axis of the grid, with a name and a group of
values for each step (here, consultations every 30 minutes or every hour, with the windows
that follow them):

```yaml
grid:
  consultation_period:
    labels: [30 min, 1 h]
    set:
      - {rhythm.period_hours: 0.5, participation_window_hours: 0.5, reading.hours: 0.5}
      - {rhythm.period_hours: 1, participation_window_hours: 1, reading.hours: 1}
```

A setting is written in one place only: a condition and the grid cannot both set it. One
exception: a condition may replace a component by another one, such as `proxy: none` in a
control condition while the grid varies `proxy.trigger.threshold`. As in a configuration
file, a component of another type replaces the whole block, so the threshold has no effect
in that condition; a warning says so when the experiment starts, and in its manifest
(ADR-0025). Runs are executed in parallel, on every available
processor but one (`--jobs N` to choose); the results are the same whatever the number of
processes.

The experiment creates a new directory in `results/` with `runs.csv` (one row per run: its
cell of the grid, condition, seed, status and main values), the summaries of every run
gathered in `summary/` (join them with `runs.csv` on `run_id`), and each run in `runs/`.
Runs are recorded at the `summary` level by default (`recording: {level: full}` in the
experiment file to keep every table). A run that fails does not stop the others; an
interrupted experiment is completed with `--resume` and its directory, for example
`--resume results/proxy_vs_control-20261213-181723`.

From your own Python script, call `run_experiment` under `if __name__ == "__main__":`:
runs are executed in separate processes, which import the script again.

### Analysing an experiment

```bash
uv run gasp-sim analyze results/proxy_vs_control-YYYYMMDD-HHMMSS
```

Replace `YYYYMMDD-HHMMSS` with the date and time in the name of your experiment, printed
after `results:` when it ended (in the commands of the example files too).

The analysis compares every condition with a *baseline* (the control condition), run by
run: the two runs of a repetition share their seed, so their difference comes from the
condition, not from the team drawn. It prints the paired difference of the main measure
(the mean participation for GASP) and writes, in a new directory `analysis-YYYYMMDD-HHMMSS`
inside the experiment:

- `paired_differences.csv`: for every measure, the mean difference `condition - baseline`,
  its 95 % Student interval, the share of runs where the condition is above, and for shares
  of events (participation, expression rate...) the same on the log-odds scale;
- `condition_means.csv`, `curves.csv` (per time window) and `run_values.csv` (every value
  of every run);
- `figures/`: curves over time, distributions per condition, paired differences, and the
  effect per message type ordered by social risk;
- `manifest.json`: the settings, the versions and the meaning of every column;
- with a grid, `cells.csv`: for every cell, side by side, the level of the baseline, the
  decline of participation and the paired differences, with the figures across cells
  `across_<measure>` (one axis) or the maps `map_<measure>_<condition>` (two axes or more).
  Maps show the values themselves: no threshold draws regions;
- with a reference cell (see below), `cell_differences.csv`: every cell against the
  reference cell, repetition by repetition (the runs of a repetition share their seed in
  every cell): the difference of level of each measure in each condition, and the
  difference of the gain of each condition over the baseline, which says whether the
  effect of a condition is larger in that cell (an interaction);
- `members.csv`: one row per member of every run, with the condition, the cell, the seed,
  the traits of the member (psychological safety, Big Five profile and the parameters
  derived from it), its speech and, with tasks, its work over the whole run;
- `member_differences.csv`: every member compared between each condition and the
  baseline in the runs of the same repetition: speech per consultation and messages, in
  both conditions, and their difference. A member is compared only when its traits are
  the same in both runs; if a condition changes how members are drawn, the difference is
  left empty and the command says so;
  With tasks, the tasks completed and the hours blocked are compared too;
- with groups of members (see below) and a reference cell, `member_cell_differences.csv`:
  every group in every cell against the same members in the reference cell, and with
  contrasts, `member_group_differences.csv`: two groups of the same cell, one against the
  other.

The settings are written in the experiment file, before the runs, so that they are not
chosen after seeing the results:

```yaml
analysis:
  baseline: control
  warmup_hours: 0      # hours excluded from the start of every run, in every condition
  figure_format: png   # or svg, pdf
  reference_cell: {expression.climate_weight: 0}   # with a grid: the cell compared with
  decline_start_hours: 2   # optional: start period of the decline (see below)
```

Options of the command (`--baseline`, `--warmup-hours`, `--format`, `--no-figures`,
`--reference-cell AXIS=VALUE`, repeated for every axis that varies, and
`--decline-start-hours H`) change them; the outputs then say that the settings differ from
those declared. Settings can also be given after the runs in a file, with
`--settings FILE`: a YAML file with keys of the section `analysis:` written at the top of
the file. They replace those of the experiment file, the options replace them, the outputs
say which settings changed, and a copy of the file is kept in the analysis
(`settings.yaml`). Keep the file beside the experiment file to run the analysis again.

The reference cell names the value, or the label, of every axis of the grid that varies;
there is none by default. A warm-up must end where a time window starts
(`recording: {window_hours: 0.5}` gives one window per cycle of consultations). The
intervals measure the uncertainty due to the random draws of the simulation, under the
assumptions of the model: with enough runs any difference, however small, has an interval
that excludes 0, so read the size of the differences first.

The same runs analysed on two computers give the same values, except sometimes in the last
digits of decimal numbers, such as the bounds of the intervals: mathematical functions can
round differently from one system, or one version of NumPy and SciPy, to another. To
compare two analyses, compare decimal numbers with a relative tolerance (1e-12 is ample),
not character by character.

A row of a comparison with no repetition compared says why in its last column, `reason`
(for example `no value in control` for the exposure to the proxy).

The decline of participation (`participation_decline`) is the participation of the first
time window minus that of the last fifth of the windows: with `recording: {window_hours:
0.5}`, the first cycle of consultations against the last fifth of the run. Measured on one
cycle, it is noisy: read it against a reference cell, whose runs share the same seeds
(`cell_differences.csv`). `decline_start_hours` makes the start period longer (for
example 2 hours, four cycles of 30 minutes); it must end where a time window starts. A
longer start helps when the climate changes slowly (the defaults of the simulator), but
in the setting of the article the climate changes within a few cycles and a longer start
hides part of the decline.

The measures compared across cells are, for GASP, the participation and its decline.
`cell_metrics` chooses others among the measures with one value per run, for example the
inequality of speech or the exposure to the proxy:

```yaml
cell_metrics: [participation, speech_gini_per_consultation, alert_exposure, waiting_share]
```

`alert_exposure` (share of the consultations at which the proxy gave its alert) and
`waiting_share` (share of the evaluations of the proxy after which the dog was sad) have no value without the proxy: read
them between cells in the same condition, not against the control condition.

**Groups of members.** When a grid changes some members only, the others are the same
people in every cell (same profile, same seed), and a difference of their speech comes from
the team around them. `member_groups` names groups of members by number (from 0), and
`member_contrasts` pairs of groups to compare in every cell:

```yaml
member_groups:
  introverts: [0, 1, 2, 3]
  colleagues: [4, 5, 6, 7]
member_contrasts: [[introverts, colleagues]]
```

With a reference cell, `member_cell_differences.csv` compares every group between each
cell and the reference cell: the difference of level in every condition, and the
difference of the gain of each condition over the baseline. `member_group_differences.csv`
compares the two groups of each contrast in the same runs (first minus second). Only the
members whose traits are the same in the runs compared are kept (the same person); the
others are counted in `excluded_members`. The mean of a group is taken in every run first,
then the interval over the repetitions. Speech per consultation is also given in
log-odds (`scale: logodds`).

**Composition of the teams.** When the members are drawn at random (`personality:
big_five`), every repetition is a different team, the same in every condition. The section
`composition` relates the gain of each team to its composition:

```yaml
composition:
  traits: [extraversion, agreeableness, neuroticism, psychological_safety]
  responses: [participation]          # by default, the primary metric
  models:
    spread: [agreeableness_mean, agreeableness_sd, psychological_safety_mean]
```

For every column of `traits`, six descriptors of the team are computed from its members
in the baseline: `_mean`, `_sd` (standard deviation over the members), `_min`, `_max`,
`_above_mean` (maximum minus mean) and `_below_mean` (mean minus minimum). The analysis
writes:

- `team_descriptors.csv`: one row per team, with its descriptors, the level of every
  response in the baseline and its gain in every other condition (enough for other
  analyses in a spreadsheet);
- `composition_correlations.csv`: the correlation of every descriptor with the level and
  the gain, with a 95 % interval;
- `composition_effects.csv`: every model of `models`, a linear regression of the level and
  of the gain on the descriptors it names, with its coefficients (per unit of the
  descriptor and per standard deviation between teams), their intervals, robust to unequal
  variances (HC3), the inflation factor of each coefficient and the R² of the model. A
  model that cannot be fitted (a descriptor constant over the teams, too few teams) says
  why in `status`. Two descriptors of a model related by more than |r| = 0.7 are named in
  a note.

With a grid, each cell is analysed apart. A team whose members differ between conditions
is left out and counted. These are relations within the model, under its assumptions:
some are set by construction (the gain grows with the agreeableness of the team, because
agreeableness sets the reaction to the alert).

The measures of the members (`members.csv`, `member_differences.csv`) cover the whole run:
they cannot exclude a warm-up. Experiments recorded before version 0.1 have no summary of
the traits of the members (`summary/agents.csv`): `members.csv` then has empty traits, and
`member_differences.csv` is not written.

By default, members start with nothing to say. With `initial_intentions: stationary` in
the configuration, each member starts with the intentions of a team that has been working
for a while (the stationary state of its intentions, in a neutral climate), so that the
start of a run is not a rise from silence.

### Sensitivity analyses

[`examples/experiments/sensitivity`](examples/experiments/sensitivity/README.md) holds the
experiment files of a first set of sensitivity analyses: one setting at a time around
three frames (the setting of the article, the same with the default speech model, the
defaults of the simulator), and maps of the decline of participation and of the gain of
GASP over two settings. Their report, with what the results of the model depend on, is
[`docs/explorations/sensitivity-analyses.md`](docs/explorations/sensitivity-analyses.md).

An example model for developers, with no scientific value, shows the engine on its own:
see [`examples/toy_chatter`](examples/toy_chatter/README.md).

## Reporting a problem or giving feedback

Open an [issue](https://github.com/Iannyck/gasp-sim/issues/new/choose): *Bug report* if
something fails or gives a result that looks wrong (please give the version, your system
and the command), *Feedback or question* for anything else. Comments on the assumptions of
the model are welcome.

## Citation

The citation metadata is in [CITATION.cff](CITATION.cff) (on GitHub: "Cite this
repository"). Cite the version you used: each release has a tag (`v0.2.0`) that names one
commit and never moves, and the manifest of every run records the version of the
simulator. In BibTeX, the software:

```bibtex
@software{gasp_sim,
  author  = {{Capybaravy}},
  title   = {gasp-sim},
  version = {0.2.0},
  year    = {2027},
  url     = {https://github.com/Iannyck/gasp-sim/releases/tag/v0.2.0},
  note    = {Agent-based simulator of a gamified affective social proxy against the
             spiral of silence},
}
```

If you used a version that is not a release, state its commit. The paper the simulator extends
(accepted; pages and DOI will be added once it is published):

```bibtex
@inproceedings{vy2026mitigating,
  author    = {Vy, Thi Huyen and Imbeau, Gilles and Bouchard, Bruno},
  title     = {Mitigating the Spiral of Silence in Remote Agile Teams through Gamified
               Affective Social Proxies},
  booktitle = {IEEE GEM 2026},
  year      = {2026},
  note      = {Accepted},
}
```

## License

[MIT](LICENSE)