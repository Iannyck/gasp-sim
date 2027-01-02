# Study of compositions

These experiment files study how the effect of the proxy GASP depends on the composition of
the team in terms of personality. The plan of the study, with its questions, hypotheses and
criteria written before any run, is `docs/explorations/composition-study-plan.md`; the
results are in `docs/explorations/composition-study-results.md`. They are results of the
model under its assumptions, not empirical findings.

**The reference version of the study is 0.1.0**: its runs were made with it. To be sure of
the same results, use it or version 0.1.1, which has the same model and needs much less
memory for large experiments. Earlier versions do not record the traits of the members at
the level `summary` (`summary/agents.csv`, ADR-0026), which the reading of the results
needs. Version 0.2.0 adds simulated work and other reactions to the dog, which these files do
not use; a test checks that every case keeps the settings it has in version 0.1.0
(ADR-0030).

Every file compares the control condition (no proxy) with GASP. Seeds are paired:
repetition *r* has the same team in every condition and every cell, so that differences
come from the settings, not from the teams drawn (ADR-0023).

## Frames

| Frame | File | What it is |
|---|---|---|
| P | `frames/frame_p.yaml` | The defaults of version 0.1.0 (speech model `intentions`, individual memory of the climate, 10 days, Big Five), with a stationary start of the intentions and the dog sad when fewer than half of the members wrote in the last 30 minutes. Used by plans A, B and C. |
| AI | `frames/frame_ai.yaml` | The setting of the article with the speech model `intentions` and personalities (option O1, exploratory). |

## Files

| File | Question | Cells | Conditions | Runs |
|---|---|---|---|---|
| `a1_anxious_member.yaml` | Q1: one anxious member | neutral, one anxious, two anxious | control, gasp, gasp_fear | 9 000 |
| `a2_introverts_colleagues.yaml` | Q2: introverts and their colleagues | introverted, neutral, extraverted colleagues | control, gasp, gasp_fear | 9 000 |
| `a3_spread_hand_made.yaml` | Q3: one trait split at an equal mean | neutral, split E, split N, split A | control, gasp | 8 000 |
| `b1_spread.yaml` | Q3: spread of a trait in populations | reference, then E, N or A constant or wide | control, gasp | 14 000 |
| `b2_means.yaml` | exploratory: mean of a trait | reference, then E, N or A at 0.35 or 0.65 | control, gasp | 14 000 |
| `c_random_teams.yaml` | exploratory: teams drawn | one | control, gasp | 4 000 |
| `o1_a1_anxious_member_ai.yaml` | option O1: A1 in frame AI | as A1 | as A1 | 9 000 |
| `o1_a2_introverts_colleagues_ai.yaml` | option O1: A2 in frame AI | as A2 | as A2 | 9 000 |

76 000 runs in all: about 0.13 s per run and process in frame P and 0.08 s in frame AI,
that is about 2.5 hours of one process; `gasp-sim experiment` uses every processor but one,
or `--jobs N`. Plans A and B use seeds 10001 to 11000, plan C 10001 to 12000.

In plan A the teams are written member by member (personality `listed`), and only some
members change from one cell to the next: the others are the same people in every cell, so
that a difference in their speech emerges from the model (through the climate and the dog)
rather than from the links from traits to parameters. See section 1 of the plan.

## Running them

Check a file without running it:

    uv run gasp-sim experiment examples/experiments/compositions/a1_anxious_member.yaml --dry-run

Every file, in a shell (Linux, macOS):

    for f in examples/experiments/compositions/*.yaml; do uv run gasp-sim experiment "$f"; done
    for d in results/compositions_*; do uv run gasp-sim analyze "$d"; done

Every file, in PowerShell (Windows):

    Get-ChildItem examples/experiments/compositions/*.yaml | ForEach-Object { uv run gasp-sim experiment $_.FullName }

The settings of the analysis given after the runs are in `analysis/`, one file per
experiment that needs them (A1, A2, A3, B1, C and the two files of option O1). They need
version 0.1.1 or later (ADR-0027, and ADR-0028 for plan C); the runs themselves can be
those of version 0.1.0. In a shell, each file analyses the experiment of the same name:

    for s in examples/experiments/compositions/analysis/*.yaml; do
      uv run gasp-sim analyze results/compositions_$(basename "$s" .yaml)-* --settings "$s"
    done

The runs are deterministic: the same files give the same numbers, whatever the number of
processes.

### Pilot

The plan starts with a pilot on seeds 1 to 20, a check of the files only (a file may change
only for a technical reason; its numbers are not reported). In a shell, this writes copies
with 20 seeds in a folder `pilot/`, runs them, and leaves the files of the study unchanged:

    cd examples/experiments/compositions
    mkdir -p pilot
    for f in *.yaml; do
      sed -e 's/first: 10001, count: [0-9]*/first: 1, count: 20/' \
          -e 's/^name: compositions_/name: pilot_compositions_/' \
          -e 's#^base: frames/#base: ../frames/#' "$f" > "pilot/$f"
    done
    cd ../../..
    for f in examples/experiments/compositions/pilot/*.yaml; do uv run gasp-sim experiment "$f"; done

Delete the folder `pilot/` afterwards; it is not part of the study.

## Reading them

- `cell_differences.csv` compares every cell with the reference cell of its file
  (`reference_cell` in the section `analysis:`), repetition by repetition: difference of
  level in each condition and difference of the gains over the control condition, an
  interaction ("does the proxy help more in this composition?").
- `members.csv` gives the traits and the speech of every member of every run;
  `member_differences.csv` every member, GASP minus control, in the same repetition.
- The groups of members and the other measures of the plan were added to
  `gasp-sim analyze` after the runs (ADR-0027): the files of `analysis/` give them with
  `--settings` (see "Running them"). `member_cell_differences.csv` then compares the
  unchanged members of a cell with the same members in the reference cell (contrasts P1
  and P3), `member_group_differences.csv` two groups of the same cell (contrast P4), and
  `cell_differences.csv` also compares the inequality of speech per consultation (contrast
  P6) and the exposure to the proxy (`alert_exposure`, `waiting_share`, which have no
  value without proxy). Speech per consultation is given on both scales (`scale:
  absolute` and `logodds`). A group whose members change from cell to cell (the anxious
  member of A1, the colleagues of A2) has no pair in `member_cell_differences.csv`: it
  serves the contrasts within a cell. A row without pair says why in its last column,
  `reason`; filter on an empty `reason` to keep the rows with values. The outputs say
  that these settings were given after the runs, and keep a copy of the file
  (`settings.yaml`).
- Plan C relates the gain of every team drawn to its composition (ADR-0028):
  `team_descriptors.csv` (one row per team: mean, standard deviation, minimum, maximum and
  distances of the most extreme member for extraversion, agreeableness, neuroticism and
  psychological safety, with the level of the control and the gain),
  `composition_correlations.csv` (every descriptor with the gain and the level) and
  `composition_effects.csv` (models M1, means and spreads, and M2, means and extreme
  members: coefficients with robust intervals, per unit and per standard deviation
  between teams, inflation factors, R²). It is exploratory: read the size of the
  coefficients against that of the mean agreeableness, set by construction.
- The decline of participation starts with the first two hours in frame P (its climate
  changes slowly) and with the first window in frame AI; read it against the reference
  cell (ADR-0026).
- Intervals measure the uncertainty of the random draws under the assumptions of the
  model, not the existence of an effect in real teams; with enough runs any difference has
  an interval that excludes 0. Read the size of a difference first (the plan sets a
  threshold of 0.01).
