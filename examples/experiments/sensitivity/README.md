# Sensitivity analyses (step 7c2)

These experiment files explore the settings marked as modelling assumptions
([HYPOTHÈSE] in the model specification): how the results of the model change when one of
them changes, and where in a map of two settings the spiral of silence appears and where
the proxy GASP corrects it. Their results are those of the model under its assumptions,
not empirical findings. The report is `docs/explorations/sensitivity-analyses.md`.

Every file compares the control condition (no proxy) with GASP, with seeds 1 to 100. The
seeds are paired: repetition *r* has the same team in every condition and every cell, so
that differences come from the settings, not from the teams drawn (ADR-0023).

**The reference version of these analyses is 0.1.0**: they were run just before it was
released, with the same model. In later versions, a test checks that every case keeps the
settings it has in version 0.1.0 (ADR-0030).

## Frames

Each exploration is run around one or more of three frames:

| Frame | Base | What it is |
|---|---|---|
| A | `../configs/article.yaml` | The preset `article`: the independent re-implementation of the simulation of the article, with its single message type (risk 0). Social risks, rates and lifetimes have no effect there. |
| AI | `frames/article_intentions_stationary.yaml` | The setting of the article with the default speech model `intentions` (six message types with their social risks). |
| D | `frames/default_stationary.yaml` | The defaults of version 0.1.0 (Big Five, individual memory of the climate, silence trigger, 10 days). |

In frames AI and D members start from the stationary state of their intentions
(`initial_intentions: stationary`, ADR-0025): with an empty start, nobody has anything to
say at the first consultation, the participation of the first cycle is 0 and the decline
of participation is negative by construction. The default of the simulator is still
`empty`; `e1/initial_intentions_*.yaml` compares the two.

The file of frame D names the speech model (`preset: intentions`) and its components with
their default values. A setting changed by the grid of an experiment is merged into what
the file or a preset wrote, not into the defaults of the simulator: without these lines,
`expression.climate_weight` would need a block with a `type`, and
`message_types.question.social_risk` a type `question` written somewhere (ADR-0018,
ADR-0021). Its resolved configuration is that of `../configs/default.yaml` in version 0.1.0,
apart from the start.

## The benchmark of speech

Rates, lifetimes, `fear_risk_weight` and the rhythm change how often the average member
speaks; the intercept of each speech model was set for the default values, so that the
average member speaks at about 38 % of their consultations (ADR-0022). Each of these
settings is therefore explored twice:

- *intercept unchanged* (`rate_*.yaml`, ...): the total effect of the setting, including
  the change of the level of speech;
- *benchmark kept* (`rate_benchmark_*.yaml`, ...): the intercept changes with the setting
  so that the average member still speaks at about 38 % of their consultations; the effect
  of the setting at an equal level of speech.

The intercepts were computed exactly from the stationary state of the intentions, as in
`tests/model/test_speech_baseline.py`. At 0.1 intention per hour and per type, the
benchmark cannot be reached (members rarely have anything new to say), so that value is
only in the files with the intercept unchanged.

## Files

| Exploration | Files | Runs |
|---|---|---|
| E1: one setting at a time | `e1/*.yaml` (28 files) | 24 400 |
| E2: decline of participation in the control condition, maps | `e2/decline_map_{a,ai,d}.yaml` | 15 000 |
| E3: gain of GASP, map of the threshold of the dog and the weight of courage | `e3/gain_map_{a,ai}.yaml` | 9 600 |

## Running them

One file:

    uv run gasp-sim experiment examples/experiments/sensitivity/e1/climate_weight_a.yaml
    uv run gasp-sim analyze results/e1_climate_weight_a-YYYYMMDD-HHMMSS

Every file, in a shell (Linux, macOS):

    for f in examples/experiments/sensitivity/e*/*.yaml; do uv run gasp-sim experiment "$f"; done

Every file, in PowerShell (Windows):

    Get-ChildItem examples/experiments/sensitivity/e*/*.yaml | ForEach-Object { uv run gasp-sim experiment $_.FullName }

The 49 000 runs took 37 minutes on two processes when they were explored (frame A about
0.06 s per run and process, AI 0.08 s, D 0.13 s), and the 33 analyses about 8 minutes;
`gasp-sim experiment` uses every processor but one, or `--jobs N`. To try a file
quickly, copy it and lower `count` in `seeds`.

## Reading them

- `cells.csv` (one row per cell and condition) gives, for the participation and its
  decline, the level of the control condition, that of GASP and their paired difference.
  The maps show continuous values, without thresholds that would draw regions
  (ADR-0025).
- `paired_differences.csv` gives every metric per cell, including the mean social risk of
  the messages expressed and the rate of expression of each message type, on both the
  absolute scale and in log-odds (ADR-0024).
- The decline of participation is the participation of the first cycle minus that of the
  last fifth of the run: positive when participation falls. Measured on one cycle, it is
  noisy; compare cells of the same file (they share their seeds) rather than reading one
  cell against 0 (see section 1 of the report).
- Intervals measure the uncertainty of the random draws under the assumptions of the
  model, not the existence of an effect in real teams; with enough runs any difference has
  an interval that excludes 0. Read the size of a difference first.
