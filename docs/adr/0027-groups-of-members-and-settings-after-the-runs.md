# ADR-0027: Groups of members, settings given after the runs, and exposure to the proxy

- **Status:** Accepted
- **Date:** 2026-12-15
- **Amends:** ADR-0024 (a file of settings for `gasp-sim analyze`; settings
  `member_groups`, `member_contrasts` and `cell_metrics`; tables `member_cell_differences`
  and `member_group_differences`; metrics without pair left out of the figure of the
  differences), ADR-0025 (the metrics compared across cells can be chosen by the
  analysis), ADR-0026 (`MemberSummaries` declares the columns that are shares)
- **Related:** ADR-0019 (proxy and its states), ADR-0020 (Big Five personality), ADR-0023
  (pairing of the runs across conditions and cells), roadmap (step 7d), plan of the study of
  compositions (`docs/explorations/composition-study-plan.md`)

## Context

The study of compositions ran its 76 000 runs with version 0.1.0 (level `summary`). Its
plan, written before the runs, names six principal contrasts. Two of them (P2, P5) are
read in `cell_differences.csv`; four could not be computed by `gasp-sim analyze`:

- **P1 and P3** compare the *unchanged members* of a cell with the same members in the
  reference cell: in plan A, a cell changes some members only, and the others are the same
  people in every cell (same profile and, the seeds being paired, the same draws). Any
  difference of their speech goes through the team, so it emerges from the model rather
  than from the links from traits to parameters (need N1 of the study).
- **P4** compares the gain of the proxy for two groups of members of the same cell (do
  introverts gain more than their extraverted colleagues?) (need N2).
- **P6** compares the inequality of speech (Gini) between cells, which `cell_differences`
  did not do: GASP compares only participation and its decline across cells (need N3).

The study also asked to compare the exposure to the proxy between cells (does an anxious
member make the dog sad more often?), which was computed by hand from `summary/run.csv`
(need N5).

These additions had to apply to the results **already recorded**, without running them
again. The settings of an analysis are read from the copy of the experiment file kept in
the directory of the experiment, written before the runs; that copy is a record and must
not be edited. A way to give settings after the runs was needed.

## Decision

### Settings given after the runs

1. **`gasp-sim analyze DIR --settings FILE`** (`analyze_experiment(...,
   settings_file=...)`): a YAML file with keys of the section `analysis:`, written at the
   top of the file. They are merged key by key over the settings declared in the
   experiment file; the options of the command replace both. The file is read like
   configuration files (strict: unknown keys, keys written twice and values of the wrong
   kind are errors, listed with the file).
2. **The analysis says so.** Every setting that differs from those declared is listed in
   `changed_after_runs`, tables have `as_declared: false`, and the command prints it, as for
   the options (ADR-0024). The file is copied into the directory of the analysis
   (`settings.yaml`, as written, comments included), and the manifest gives its path
   (`settings_file`). The file can be kept in the repository beside the experiment files,
   so that the analysis is run again identically.
3. The new settings below can also be written in the section `analysis:` of an experiment
   file, before the runs, for later studies.

### Groups of members

4. **`member_groups`**: groups of members by number, such as `{unchanged: [2, 3, 4, 5, 6,
   7]}`. A name is made of lowercase letters, digits and `_`; a group has at least one
   member, numbered from 0, none twice. A member of a group that is in no completed run is
   an error. Groups need a model that describes its members (`ModelDefinition.members`)
   and experiments recorded with version 0.1 or later (`summary/agents.csv`); otherwise the
   analysis stops with an error, since the groups were asked for explicitly.
5. **Only unchanged members are compared.** In every repetition, a member of a group is
   kept only when its row of the summary of traits is the same in every run compared (two
   runs for a level, four for a gain): it is then the same person. A member whose traits
   differ, who is absent from a run or who has no value is left out of that repetition,
   and counted (`excluded_members`). The rule is that of `member_differences.csv`
   (ADR-0026), applied across cells.
6. **The mean of a group is taken in every run first**, then the Student interval over the
   repetitions, because the members of a run are not independent: the repetition, not the
   member, is the unit of the interval.
7. **Measures:** the columns compared member by member (`MemberSummaries.compared`: for
   GASP, speech per consultation and messages). `MemberSummaries` gains `proportions`, the
   columns that are shares (for GASP, speech per consultation): they are also compared on
   the **log-odds** scale, each member's value turned into log-odds first, then the mean of
   the group; a member at 0 or 1 is left out and counted. The log-odds help to read what
   is set by construction: at equal agreeableness, courage raises the log-odds of every
   member by the same amount.

### Comparisons of groups

8. **`member_cell_differences.csv`** (with groups, a grid and a reference cell): for every
   group, every cell other than the reference cell, every measure and scale, repetition by
   repetition:
   - `level`, for every condition: the mean of the group in the cell minus its mean in the
     reference cell;
   - `gain`, for every condition other than the baseline: the gain of the group (condition
     minus baseline) in the cell minus its gain in the reference cell, an interaction.

   Without a reference cell, the table is not written and a note says why.
9. **`member_contrasts`** and **`member_group_differences.csv`**: pairs of groups compared
   in every cell, in the same runs, `first - second`: `level` in every condition (the two
   means of the same runs) and `gain` for every condition other than the baseline (the
   gains of the two groups). Contrasts are declared, not every pair of groups: the
   principal contrasts of a study are announced before the runs, and the analysis makes no
   correction for multiple comparisons (ADR-0024). A pair given twice, in either order,
   and a group compared with itself are errors.
10. Both tables give, for each row, the repetitions compared and left out, the mean number
    of members compared, the members left out, the means of both sides, the mean
    difference, its standard deviation and Student interval, and the share of repetitions
    above 0, like `cell_differences.csv`. Their columns are described in the manifest.
    The summaries of the members cover the whole run: these comparisons cannot exclude a
    warm-up (ADR-0026).

### Metrics across cells

11. **`cell_metrics`**: the metrics compared across cells (`cells.csv`,
    `cell_differences.csv`, figures `across_` and `map_`), each with one value per run.
    It replaces the list of the model; absent, the list of the model is used, which does
    not change (participation and its decline for GASP). A metric that is unknown or given
    per group (per message type) is an error that gives the metrics allowed.
    `ModelDefinition.single_value_metrics()` gives them.

### Exposure to the proxy

12. Two metrics of GASP, from the summary `run` already recorded by version 0.1.0:
    - `alert_exposure`: consultations at which the proxy gave its alert divided by the
      consultations;
    - `waiting_share`: share of the evaluations of the proxy after which it was waiting
      (sad).

    Both cover the whole run and have **no value without proxy**: they are descriptive,
    compared between cells in the same condition (with `cell_metrics`), not with the
    control condition. `Ratio` gains `empty="no_value"`, so that an empty cell (the
    alerts in a condition without proxy) gives no value rather than 0.
13. They add rows to `condition_means.csv`, `paired_differences.csv` and `run_values.csv`
    of every analysis of GASP; the rows of the other metrics are unchanged. A metric
    without any pair in a cell (no value in the baseline) is left out of the figure of the
    differences, which is thus unchanged when the baseline has no proxy; in the figures
    across cells, a panel without difference says why, and a map shows the condition
    itself.

## Verification

- With runs made by the code of version 0.1.0 (plans A1 and A2 of the study, seeds 1 to
  20; `proxy_vs_control`, seeds 1 to 10; map E3 of step 7c2, seeds 1 to 3), an analysis
  without the new settings gives the same files as version 0.1.0, byte for byte, figures
  included, except the added rows of the exposure to the proxy (the other rows are
  identical and in the same order).
- On A1 and A2, `member_cell_differences.csv` and `member_group_differences.csv` were
  computed again independently from `members.csv` alone (70 rows): the same pairs, means
  and intervals, within 2 × 10⁻¹⁶. These seeds only check the code; their values are not
  results of the study.
- Tests cover the unchanged members (traits that differ, absent members, failed runs),
  the log-odds at 0 and 1, the order of the rows, empty groups, contrasts in one cell and
  across conditions, every setting refused, the merging of the file of settings with the
  declared settings and the options, the copy of the file, the manifest, the analysis
  without reference cell, the missing summary of traits, a model without members, the
  metrics across cells chosen, the exposure without proxy in tables and figures, and the
  option of the command.

## Alternatives considered

- **For settings after the runs:** options of the command for groups and metrics
  (`--member-group NAME=0,1,2`): no file, but long commands and nothing to keep in the
  repository; editing the copy of the experiment file in the results (it is a record of
  what was declared before the runs). The options were kept for the settings that had them.
- **For groups:** groups defined by a profile (`where: {extraversion: 0.2}`), more general
  (teams drawn at random), but the membership changes from run to run and plan A does not
  need it; possible later. Every pair of groups compared automatically: simpler to write,
  but comparisons not announced. A mixed model rather than the mean per run: more
  information, but a new statistical dependency and choices to justify; the mean per run is
  the rule already used for metrics of the team.
- **For metrics across cells:** a wider list in the model (seven metrics, nine with the
  exposure): nothing to declare, but every analysis with a grid would have from two to
  seven times more figures across cells (82 to 287 over the 41 example files with a grid),
  many comparisons not announced, and the files of earlier analyses would change; a wider
  list in the tables only, figures kept: a second list in the model.
- **For the exposure:** a value of 0 without proxy (the default of `Ratio`): true of the
  alerts seen, but it would compare the exposure with a condition that cannot have any,
  and would differ from the summary, where the column is empty.

## Consequences

- The four principal contrasts of the study that were waiting (P1, P3, P4, P6) and the
  exposure to the proxy can be read with `gasp-sim analyze` on the results recorded with
  version 0.1.0, without running them again; the outputs say that these settings were
  given after the runs.
- Researchers can give settings after the runs in a file kept with the experiment files.
- Extension developers declare the shares among the columns compared of their members to
  get the log-odds.
- `AnalysisSettings` has three new settings, `ExperimentAnalysis` a new field
  (`settings_file`), `MemberSummaries` a new field (`proportions`), `Ratio` a new field
  (`empty`), `ModelDefinition` a new method (`single_value_metrics`), and GASP two new
  metrics.

## Open points

- Relating the gain of a run to the composition drawn (need N4 of the study): planned next
  (step 7e), once the study has specified the statistics.
- Groups defined by a profile; log-odds for `cell_differences.csv`; figures of the
  comparisons of groups.
- Results of the members per time window, so that they can exclude a warm-up (ADR-0026).

## Revisit when

- a study needs groups that change from run to run (teams drawn at random); or
- the analysis is given a mixed model or another unit than the repetition.
