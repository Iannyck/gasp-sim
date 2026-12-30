# ADR-0028: The gain related to the composition of the teams

- **Status:** Accepted
- **Date:** 2026-12-29
- **Amends:** ADR-0024 (section `composition` of the settings of the analysis; tables
  `team_descriptors`, `composition_correlations` and `composition_effects`), ADR-0026 and
  ADR-0027 (a column `reason` in `cell_differences`, `member_cell_differences` and
  `member_group_differences`; settings that use the members checked before the directory
  of the analysis is created)
- **Related:** ADR-0020 (Big Five personality), ADR-0023 (pairing of the runs), roadmap
  (step 7e), plan of the study of compositions (`docs/explorations/composition-study-plan.md`,
  plan C)

## Context

Plan C of the study of compositions draws teams at random (`personality: big_five`,
2 000 seeds, 4 000 runs recorded with version 0.1.0) and asks how the gain of the proxy
relates to the composition drawn. The study specified what it needs (need N4, written on
2026-12-23 in the research conversation): for every team, descriptors of its members,
the gain and the level of the control; correlations of each descriptor with the gain;
two linear models (the means and standard deviations of the traits and of psychological
safety; the means with the distance of the most extreme member); robust intervals; no
p-value. Like the needs of step 7d, it had to apply to the results already recorded,
without running them again.

The study also noted four points after using step 7d (N8): rows without any repetition
compared are numerous and do not say why; the figures across cells of the exposure to the
proxy have an empty lower panel; a paragraph of the README was joined to the next; the
bounds of the intervals can differ in the last digits from one computer to another.

## Decision

### Declaration

1. A section **`composition`** of the settings of the analysis, given before the runs or
   after them with `--settings` (ADR-0027):
   - `traits`: columns of the summary of the members described over the team (any
     numeric column, psychological safety included);
   - `responses`: metrics with one value per run; by default, the primary metric of the
     model;
   - `models`: linear models by name, each a list of descriptors.

   Names of models follow the rule of the groups (lowercase letters, digits, `_`); a
   descriptor that is not a declared column followed by a statistic, a descriptor given
   twice and an empty model are errors. A column absent from the summary of the members, a
   response that is unknown or given per group, a model without members, and experiments
   recorded before version 0.1 are errors of the analysis.

### Teams and descriptors

2. **The unit is the repetition**: one team drawn, the same in every condition (same
   seed). With a grid, each cell is analysed apart.
3. **Descriptors are computed from the members of the baseline**, once checked that every
   member has the same row of traits in every condition; otherwise the team is left out of
   the correlations and models, and counted (a note). A team whose run of the baseline
   failed has no descriptor, and is counted.
4. **Six descriptors per column, always computed** (no setting to choose them): `_mean`;
   `_sd`, the population standard deviation (the members are the whole team, not a
   sample); `_min`; `_max`; `_above_mean` (maximum minus mean) and `_below_mean` (mean
   minus minimum), the distance of the most extreme member.
5. **Responses:** the level of each response in the baseline (descriptive) and its gain in
   every other condition (condition minus baseline), from the same values as
   `run_values.csv`, so with the same exclusion of the warm-up: the mean gain equals the
   paired difference of `paired_differences.csv`.

### Statistics

6. **Correlations**: Pearson's correlation of every descriptor with every response, over
   the teams kept, with a 95 % interval from Fisher's transformation (normal quantile, n −
   3). Fewer than four teams, or a constant descriptor or response, gives no value and a
   status.
7. **Linear models**: ordinary least squares with an intercept, main effects only. For
   every term:
   - the coefficient per unit of the descriptor, its standard error robust to
     heteroscedasticity (**HC3**), and its 95 % Student interval with n − k − 1 degrees of
     freedom;
   - the same coefficient and interval for one standard deviation of the descriptor
     between the teams: the coefficient times the **sample** standard deviation of the
     descriptor over the teams used (within a team, the population standard deviation of
     decision 4);
   - the variance inflation factor of the descriptor (1 / (1 − R²) of it on the other
     descriptors of the model);

   and the R² of the model. No p-value, no correction for multiple comparisons
   (ADR-0024). numpy and scipy suffice: no new dependency.
8. **Descriptors related by more than |r| = 0.7** in the same model are fitted all the
   same, and named in a note with their correlation. The threshold is a convention, not an
   established value; the inflation factors show how much the relation matters.
9. **A model that cannot be fitted** gives its rows without values and a `status` that says
   why: too few teams (n − k − 1 < 1), a constant descriptor, descriptors that depend
   linearly on each other, or a team with a leverage of 1 (HC3 undefined).

### Outputs

10. `team_descriptors.csv`: one row per team (cell, axes, repetition, seed,
    `same_traits`, the descriptors, the level of every response in the baseline, its gain
    in every other condition), enough for other analyses in a spreadsheet.
    `composition_correlations.csv`: one row per cell, response, level or gain, and
    descriptor. `composition_effects.csv` (only with models): one row per cell, model,
    response, level or gain, and term, intercept first. Correlations have their own table:
    mixing two statistics in the same columns would mislead in a spreadsheet. Their
    columns are described in the manifest, which also gives the declaration and the teams
    counted. No figure in this step.

### Rows without pair (N8)

11. **A column `reason`**, last, in `cell_differences.csv`,
    `member_cell_differences.csv` and `member_group_differences.csv`: empty when
    repetitions were compared; otherwise `no value in <condition>` (such as the exposure
    to the proxy in the control condition), `no completed run of <condition>`, `no
    repetition with every value`, `no completed runs`, `members not the same people (or
    absent) in any repetition`, or `no member with a value in every run`. The rows stay:
    nothing disappears without a word, and a filter on an empty `reason` keeps the rows
    with values. The other columns are unchanged and keep their place.
12. Groups of members and the composition are checked **before** the directory of the
    analysis is created: settings refused leave no directory behind (in step 7d, a group
    naming an absent member was refused after the directory was created).
13. The README splits the paragraph joined in step 7d, and says how to compare two
    analyses of the same runs: decimal numbers with a relative tolerance, since the last
    digits can differ from one system or version of NumPy and SciPy to another.

## Verification

- Plan C was run here with the code of version 0.1.0 (4 000 runs, none failed) and
  analysed with the declaration of the study (models M1 and M2). The correlation of the
  mean agreeableness of the team with the gain is the one the study had computed for its
  check K3 (r = +0.39 [+0.35; +0.42] on the 2 000 teams), to the precision it reported.
- On these teams: the descriptors were computed again from `summary/agents.csv` alone
  (within 2 × 10⁻¹⁶); the mean gain equals the paired difference; the coefficients and
  HC3 standard errors of M1 and M2 equal those computed by `numpy.linalg.lstsq` and an
  HC3 written as a sum of outer products (within 4 × 10⁻¹⁴); that HC3 meets, within
  10⁻¹⁶, the algebraic identity that relates it to the jackknife variance computed from
  the 2 000 fits that each leave one team out. These values check the code; they are not
  results of the study.
- Without `composition`, the analyses of step 7d give the same files, except the column
  `reason` added at the end of the three tables (the other columns identical).
- Tests cover the descriptors and their names, the teams left out (other members, failed
  runs, no value), the coefficients against least squares, HC3 against another
  implementation, the intervals and coefficients per standard deviation, the inflation
  factors, the related descriptors, every status of a model and of a correlation, every
  setting refused, the tables and manifest of an experiment with a grid, the primary
  metric as default response, the absence of a directory when settings are refused, and
  every reason of the rows without pair.

## Alternatives considered

- **Declaration:** formulas such as `gain ~ A_mean + A_sd`: more expressive, but a parser
  to write and document for researchers who do not code. A setting to choose the
  statistics: fewer columns, one more setting.
- **Related descriptors:** refusing the model above |r| = 0.7: the tool would decide on a
  convention, with a threshold effect (0.69 accepted, 0.71 refused) and a refusal that
  depends on the teams drawn. A setting for the threshold and the action: possible later.
- **Intervals:** a bootstrap over the teams: no assumption on the form of the errors, but
  slower and with its own choices (number of resamples, kind of interval); HC3 was
  specified by the study. A mixed model or interactions: not needed by an exploratory
  plan.
- **Correlations in the table of the models**: one table less, but two statistics in the
  same columns.
- **Models that cannot be fitted**: not written; lighter, but silent.
- **Rows without pair**: not written; lighter, but the reason would be read nowhere and
  the form of the tables decided in ADR-0027 would change.
- **Empty panel of the figures of the exposure (N8, b)**: deferred. The right figure is
  the paired difference to the reference cell, a new kind of figure to design for every
  metric (open point of ADR-0026); the tables give the values.

## Consequences

- Plan C can be read with `gasp-sim analyze` on the results recorded with version 0.1.0,
  without running them again; the outputs say that the settings were given after the runs.
- `AnalysisSettings` gains `composition` (`CompositionSettings`); the analysis gains the
  module `gasp_sim.analysis.composition`; `CellDifferenceRow`, `GroupCellRow` and
  `GroupContrastRow` gain `reason`.
- Files of earlier analyses run again have the column `reason` in three tables.

## Open points

- Figures: the gain against a descriptor; the paired differences between cells (N8, b).
- Interactions between descriptors, a bootstrap, non-linear relations.
- Descriptors of the team from other summaries (results of the members, such as their
  speech in the control condition).

## Revisit when

- a study needs interactions, non-linear terms, or another unit than the repetition; or
- the analysis is given a general way to declare models.
