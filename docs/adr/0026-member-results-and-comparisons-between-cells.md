# ADR-0026: Member results and comparisons between cells

- **Status:** Accepted
- **Date:** 2026-12-13
- **Amends:** ADR-0015 (a new summary of GASP, `agents`), ADR-0016 (summaries of the members
  declared in `ModelDefinition`), ADR-0024 (settings `reference_cell` and
  `decline_start_hours`; tables `cell_differences`, `members` and `member_differences`),
  ADR-0025 (the start period of `PeriodChange` can be set by the analysis)
- **Related:** ADR-0020 (Big Five personality), ADR-0022 (fear of isolation), ADR-0023
  (pairing of the runs across conditions and cells), ODD §5, §8 and §9, roadmap
  (version 0.1, step 0.1b)

## Context

Version 0.1 is a test version, so that colleagues can run experiments before the tasks
(step 6.5) are written. Its first planned study asks how the effect of the proxy depends on
the composition of the team in terms of personality. Three gaps of the tools stood in the
way:

- **The traits of the members were not kept in experiments.** The summary `agent_run` gives
  the speech of every member, but not their traits; the table `agents`, which has them,
  is an observation table, written at the level `full` only, while experiments record at
  the level `summary` by default (ADR-0023). Once the runs are done, "who speaks more with
  the proxy" could no longer be related to who the members are.
- **Members were not compared between conditions.** The runs of a repetition share their
  seed, so that the members of the control run and of the GASP run are the same people;
  a comparison member by member is the natural reading, but had to be written by hand.
- **The decline of participation was read on one cell at a time.** Measured on the first
  window, it is noisy; the report of step 7c2 compared every cell with the cell without
  feedback by hand. A difference between cells of the gain of a condition (an
  interaction: "does the proxy help more in this composition?") was not computed at all.

What the runs of step 7c2 say about the noise of the decline (control condition, seeds 1
to 100, cell `climate_weight` 2 against cell 0, windows of 30 minutes; mean and standard
deviation over the repetitions, recomputed with the tools of this record):

| Frame | Start period | Decline of the cell alone | Cell minus cell 0, same seed |
|---|---|---|---|
| A (setting of the article) | 1 cycle | +0.068 (sd 0.173) | +0.075 (sd 0.044) |
| A | 4 cycles | +0.022 (sd 0.104) | +0.038 (sd 0.057) |
| D (defaults, 10 days) | 1 cycle | +0.029 (sd 0.174) | +0.063 (sd 0.069) |
| D | 4 cycles | +0.055 (sd 0.088) | +0.062 (sd 0.043) |

Comparing with a reference cell of the same seeds removes most of the noise in both
frames. A longer start removes noise when a cell is read alone, but in frame A, where the
climate changes within a few cycles, it also absorbs the decline: against the reference
cell, the measure gets smaller and less precise. In frame D, where the climate changes
slowly, a longer start helps without loss.

## Decision

### Traits of the members at the level `summary`

1. **GASP records a summary `agents`** (`summary/agents.csv`), one row per member: the
   columns of the table `agents` without the time (`tick`, `day`, `minutes`; every member
   is described at tick 0). Its rows are built from the same observation, and its fields
   are derived from those of the observation, with the same descriptions and units, so
   that the two cannot differ. Being a summary, it is written at both levels and
   concatenated by experiments like the others. The table `message_types` is not added to
   the summaries: it describes the types, not the members, and the summary `types` already
   gives their domain and social risk.
2. The reference runs gain `summary/agents.csv`; every one of their other files is
   identical, byte for byte.

### Members in the analysis

3. **`ModelDefinition.members`** (`MemberSummaries`, `None` by default) names the summaries
   of the whole run that give one row per member: `traits`, the summary that describes the
   members at the start, the same however the run goes; `results`, the summaries of their
   results; `compared`, the numeric columns of the results compared member by member; and
   `column`, the column that names the member (`agent`). The definition checks that these
   are summaries of the whole run with that column, that no other column appears in two of
   them, and that the columns compared are numbers of the results. GASP declares `agents`,
   `agent_run`, and compares `speech_per_consultation` and `messages`. A model without
   members (the toy model) gets no table.
4. **`members.csv`:** one row per member of every completed run: `run_id`, `condition`,
   `cell`, the values of the grid (labels for axes of linked values), `repetition`, `seed`,
   `agent`, then the columns of the summary of traits, then those of the results. It is the
   table a researcher filters or pivots in a spreadsheet to relate the speech of a member
   to their profile. With 8 members, a spreadsheet of 1 048 576 rows holds about 130 000
   runs.
5. **`member_differences.csv`:** for every condition other than the baseline, every cell
   and every repetition whose two runs completed, one row per member: the run of the
   baseline and that of the condition, `same_traits`, and for every column compared its
   value in the baseline, in the condition, and their difference. **A member is compared
   only when its row of the summary of traits is identical in both runs.** The seed is the
   same, but a condition may change how members are drawn (another personality component,
   another team size): the member numbered 3 would then be another person. Such rows keep
   their values but have no difference, the manifest counts them, and the command prints a
   note.
6. The summaries of the members cover the **whole run**: these columns cannot exclude a
   warm-up. The manifest and the README say so.
7. **Experiments recorded before version 0.1** have no `summary/agents.csv`. The analysis
   does not fail: `members.csv` is written with empty traits, `member_differences.csv` is
   not written (the same member cannot be recognised without the traits), and the manifest
   and the command say why.

### Decline of participation

8. **The default definition does not change**: the first time window after the warm-up
   against the last fifth of the windows. Earlier results, and the report of step 7c2, are
   unchanged.
9. **Analysis setting `decline_start_hours`** (option `--decline-start-hours`): the length
   of the start period, in working hours after the warm-up, for every metric of kind
   `PeriodChange`. It must end where a time window starts (an error gives the times
   allowed, in hours); absent, the start is the first window. The end period
   (`late_share`, 0.2) does not change. `PeriodChange` gains a field `start_ticks`, which
   the analysis sets run by run from the length of a tick. Recommended reading, written in
   the README: against a reference cell; a longer start in frames where the climate
   changes slowly.

### Comparison with a reference cell

10. **Analysis setting `reference_cell`** (option `--reference-cell AXIS=VALUE`,
    repeated): the value, or the label, of every axis of the grid that varies; an axis
    with a single value may be left out. Numbers match however they are written (`2`,
    `2.0`), texts match exactly. **No default**: without a reference cell there is no
    table. When it is written in the experiment file, it is checked before the runs, like
    the baseline; given to the command, it is reported as changed after the runs.
11. **`cell_differences.csv`:** for every cell other than the reference cell and every
    metric compared across cells (`cell_metrics`, ADR-0025), repetition by repetition (the
    runs of a repetition share their seed in every cell):
    - `level`, for every condition: the metric in the cell minus the metric in the
      reference cell;
    - `gain`, for every condition other than the baseline: the gain of the condition over
      the baseline in the cell minus that gain in the reference cell, from the four runs
      of the repetition: the interaction of the axis of the grid with the condition.

    Each row gives the pairs, the repetitions left out, the means in the reference cell and
    in the cell, the mean difference, its standard deviation and Student interval, and the
    share of repetitions where the cell is above. A repetition is left out when one of its
    runs failed or has no value.
12. No new figure: the maps of ADR-0025 already show the level and the gain of every cell;
    the table gives the comparisons with their intervals.

## Verification

- With the runs of step 7c2 (frames A and D, `climate_weight`), `cell_differences.csv`
  gives the values of the table above, computed earlier by hand, and the gain of GASP per
  cell is the one of the analysis of step 7c2 (+0.0824 [+0.0789, +0.0859] at a weight of
  2 in frame A).
- `summary/agents.csv` equals the table `agents` without its time columns (tested); the
  other files of the reference runs are unchanged.
- Tests cover the joins, the members whose traits differ or who are in one run only,
  failed runs, values that are not numbers, the missing summary of traits, the matching
  of the reference cell (numbers, labels, booleans, axes with one value), the checks
  before the runs, the start period (alignment, length too long for the end period) and
  the options of the command.

## Alternatives considered

- **For the traits:** recording the table `agents` at both levels (a rule more for one
  observation table, against ADR-0015); traits copied into every row of `agent_run`
  (columns repeated, and `agent_run` would no longer give only results); reading the
  configuration again to redraw the traits (couples the analysis to the model, and
  fragile with extensions).
- **For the members:** a name per summary in `ModelDefinition` (`member_summaries`, a
  tuple, the first being the traits): shorter, but the role of each summary would depend
  on its place; the explicit `MemberSummaries` was chosen during the implementation (the
  plan said "a tuple of names"). Comparing members without checking their traits: wrong
  without warning when a condition changes how members are drawn.
- **For the decline:** a longer start by default (four cycles), which helps in slow frames
  but hides the decline in the setting of the article, and would change every earlier
  result; a regression slope (ADR-0025).
- **For the reference cell:** the first cell by default (often the lowest value of the
  first axis, not always a meaningful reference); a reference value per axis compared one
  axis at a time (the comparison would no longer be between two cells of the same seeds).
  A figure of the differences: deferred.

## Consequences

- Researchers relate the speech of every member to their traits, compare members between
  conditions, and read differences between cells, including interactions, with their
  intervals, without writing code.
- Extension developers declare the summaries of their members to get the same tables.
- Experiments meant for these tables must be run with version 0.1 or later, so that
  `summary/agents.csv` is recorded.
- `ModelDefinition` has a new field (`members`), `PeriodChange` a new field
  (`start_ticks`), the settings of the analysis two new settings, and the reference runs
  a new file.

## Open points

- Results of the members per time window, so that they can exclude a warm-up.
- Log-odds for the differences between cells.
- Figures of the differences between cells and of the results by profile.
- Relating the gain of a run to the composition drawn (for teams drawn at random), beyond
  what `members.csv` and `run_values.csv` allow in a spreadsheet.

## Revisit when

- the study of compositions needs comparisons that these tables do not give; or
- members can change during a run (team formation): the traits would then no longer be
  fixed for the run.
