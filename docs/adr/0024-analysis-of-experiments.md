# ADR-0024: Analysis of experiments: paired differences, intervals, curves and figures

- **Status:** Accepted; amended by ADR-0025 (metric kind `PeriodChange`; table `cells`
  and figures across cells; positions of the axes of figures rounded so that files stay
  identical) and ADR-0026 (settings `reference_cell` and `decline_start_hours`; tables
  `cell_differences`, `members` and `member_differences`)
- **Date:** 2026-12-09
- **Amends:** ADR-0008 (scipy and matplotlib become dependencies), ADR-0016 (command
  `gasp-sim analyze`; metrics in `ModelDefinition`), ADR-0017 (column `climate_updates` in
  the summaries `windows` and `run`), ADR-0023 (section `analysis` of the experiment file)
- **Related:** ADR-0015 (outputs), ADR-0019 (warm-up excluded at the analysis), ADR-0022
  (two scales, descriptive alert columns), ODD §5, §8 and §9 and appendix A (pitfalls 10,
  18 and 19), dev-conventions §9.3

## Context

Step 7a made experiments of paired runs; the difference between conditions was still
computed in a spreadsheet, or by scripts written outside the package. The requirements ask
for figures exported at the end of a simulation. Earlier decisions fixed how comparisons
are read: against the paired control condition, not with and without alert within a run
(ADR-0022); on two scales, absolute and log-odds (ADR-0022); with a warm-up excluded at
the analysis, declared once for a whole comparison and the same for every condition
(ADR-0019). This record covers step 7b: the analysis and the figures. Sensitivity analyses
come in step 7c.

## Decision

### Command and inputs

1. **One command, `gasp-sim analyze DIRECTORY`**, analyses a finished experiment (status
   `completed` or `completed_with_failures`) and writes tables, figures and a manifest in
   a new directory `analysis-<date>-<time>` inside it (a suffix `-2`, `-3`... if the name
   is taken). The roadmap planned a command `plot`; one command that gives tables and
   figures is simpler for researchers who do not code. API: `analyze_experiment`.
2. **The summaries are enough** (`summary` level): the analysis reads `runs.csv`, the
   concatenated summaries and the length of a tick in the manifest of every run.
3. **Settings are declared before the runs**, in an optional section of the experiment
   file:

   ```yaml
   analysis:
     baseline: control     # by default the first condition
     warmup_hours: 0       # excluded from the start of every run
     figures: true
     figure_format: png    # or svg, pdf
   ```

   The options of the command (`--baseline`, `--warmup-hours`, `--format`,
   `--figures/--no-figures`) replace them; the manifest (`changed_after_runs`,
   `as_declared`), the tables (column `as_declared`) and the command then say that the
   settings differ from those declared. A declared baseline that is not a condition is an
   error of the experiment file.

### Metrics

4. **Each model declares its metrics** in its definition (`ModelDefinition.metrics`, and
   `primary_metric` for curves and distributions); the analysis knows nothing of GASP.
   Kinds: `PeriodMean` (a column of the summaries per window and per run; the only kind
   that can exclude a warm-up, and that gives curves), `RunValue`, `Ratio` (sums of
   columns over sums of columns, possibly per group), `WeightedMean` and `Gini`. A metric
   is a *proportion* when it is a share of events between 0 and 1. A model without
   metrics has its headline values compared (`RunValue`).
5. **Metrics of GASP:** participation (the measure of the article), speech per
   consultation, messages per member and perceived climate (per window); per message
   type, the expression rate (expressed / decisions) and the silence share; the **mean
   social risk of the messages expressed**, read beside the number of messages, for the
   question "riskier things, or more things?" (a measure built for this project, not one
   of the article); and the Gini coefficient of the messages and of the speech per
   consultation of the members. Participation, speech per consultation, expression rate
   and silence share are proportions; the perceived climate is not (it is an average of
   impressions, not a share of events).

### Comparisons

6. **Paired differences:** for every cell, every condition other than the baseline and
   every metric (and group), the difference `condition - baseline` repetition by
   repetition (the two runs share their seed): number of pairs, means of the two
   conditions over the pairs, mean difference, its standard deviation, its interval and
   the share of pairs where the condition is above the baseline. A pair is left out when
   a run failed or has no value; the number is given.
7. **Log-odds:** for proportions, the mean of the differences of log-odds pair by pair. A
   value of 0 or 1 has infinite log-odds: the pair is left out on this scale and counted;
   no continuity correction is applied, since it would need an arbitrary constant.
8. **Intervals: Student's**, at 95 %, with `n - 1` degrees of freedom (scipy): the
   dispersion is estimated from the same runs, and Student's distribution accounts for
   that, which matters with few seeds (with 10 seeds, the normal approximation gives an
   interval about 13 % too narrow; with 100 seeds, about 1 %). They are the intervals of
   the paired t test. **What they mean** is written in the manifest and on every figure:
   they measure the uncertainty due to the random draws of the simulation under the
   assumptions of the model, not whether an effect exists in real teams; with enough
   runs any difference has an interval that excludes 0, so the size of the difference is
   read first. No correction is made for multiple comparisons.
9. **Groups are those of each cell:** a message type that does not exist in a cell (a
   type of another speech model) gives no row there.

### Warm-up and curves

10. **The warm-up** (`warmup_hours`, 0 by default; its duration is still to decide, ODD
    §5) is excluded by the metrics per window, the same for every condition. It must be a
    whole number of ticks and end where a time window of the summaries starts; otherwise
    the analysis stops with an error. Metrics computed from summaries of the whole run
    (per type, Gini) cannot exclude it: they cover the whole run, and the column
    `warmup_excluded` of the tables says so.
11. **A new column `climate_updates`** (after the old ones) in the summaries `windows` and
    `run` gives the number of updates of the climate over which the mean participation of
    a period is taken. Excluding a warm-up weights the windows by it: a plain mean of the
    windows would be wrong when windows have different numbers of updates (the last window
    of a run of 50 hours has 4 updates, the others 16). Without warm-up, the value is that
    of the summary of the whole run, so earlier results are given back exactly. The
    reference runs change only by this column.
12. **Curves:** for every metric per window, the mean of every condition per time window
    with its interval, and the paired difference from the baseline. One point per cycle
    of consultations when `recording.window_hours` equals the consultation period; the
    two example experiments now set 0.5 hours (their runs do not change).

### Outputs

13. **Tables** (CSV, in the format of the run files): `condition_means`,
    `paired_differences`, `curves` and `run_values` (the value of every metric in every
    run, for checks or other analyses). Each starts with the columns that locate a row:
    cell, values of the grid, condition, metric, group.
14. **Manifest** (`kind: analysis`, version 1): settings used and declared, versions
    (scipy and matplotlib included), statistics used, counts of runs, metrics, every
    table with the description of every column, the figures.
15. **Figures** (matplotlib), for every cell: curves of the primary metric with the
    differences below; distribution of the primary metric per run and condition
    (comparable to the figure of the article); paired differences of every metric with a
    single value, on both scales; for metrics per group placed on an axis, the differences
    per group ordered by that position (expression rate and silence share per message
    type, ordered by social risk), on both scales. PNG by default, SVG or PDF on request.
    Colours follow a fixed order of eight hues checked for colour-blind readers; at most
    eight conditions are drawn (the tables hold every condition). Figures use the object
    interface of matplotlib, without `pyplot` (no global state, no window).
16. **Same inputs, same files:** tables and figures are identical, byte for byte, when an
    analysis is repeated (no date or software name in the figures). This is tested.

### Dependencies and layers

17. **scipy and matplotlib are dependencies of the package**, not an optional extra, so
    that installing gasp-sim is enough to obtain figures without coding. The lower bounds
    are the versions tested (scipy 1.18, matplotlib 3.11). Both are imported only when the
    analysis needs them, so that the other commands do not wait for them. pandas is not
    used: the `csv` module and NumPy are enough.
18. **Layers:** `viz` uses the results of `analysis`, not the reverse (the diagram of the
    conventions showed an arrow from `analysis` to `viz`, which read the other way);
    `analysis` depends neither on `experiment` nor on `viz`; `viz` does not depend on
    `experiment`; only `viz` uses matplotlib, and scipy is used by `analysis` only. Four
    import-linter contracts check it (12 in all).
19. **Public API:** `analyze_experiment`, `ExperimentAnalysis`, `AnalysisSettings`,
    `AnalysisResult`, `AnalysisError`, `Metric`, `PeriodMean`, `RunValue`, `Ratio`,
    `WeightedMean`, `Gini`, `RunTables`, `MetricError`.

## Verification

The two example experiments (seeds 1 to 100) give back the values of the explorations.
`proxy_vs_control`: a paired difference of +0.0824 [+0.0789; +0.0859] (Student), against
+0.082 [+0.079; +0.086] (normal approximation, ADR-0019 and ADR-0022). `speech_models`,
with `climate` and with `fear`: +0.0824 and 0 (`single_type`), +0.0817 and 0
(`two_stage`), +0.1002 [+0.0955; +0.1049] and +0.0509 [+0.0477; +0.0542]
(`independent_types`), +0.0751 [+0.0718; +0.0784] and +0.0401 [+0.0376; +0.0425]
(`intentions`), as in the table of ADR-0022; in log-odds +0.38, +0.38, +0.47 and +0.35
with `climate`, +0.245 and +0.19 with `fear` (ADR-0022 rounds the first to +0.25);
`climate` and `log_odds` give identical values. The expression rate per message type gives the same differences on the absolute
scale as in ADR-0022 (with `intentions` and `climate`, from +0.029 for the types of risk 1
to +0.054 for `socio_emotional`). **In log-odds, the values per type differ slightly**
(with `climate`, +0.38 to +0.39 instead of +0.36 to +0.37; with `fear`, +0.35 to +0.10
instead of +0.33 to +0.10): the exploration of step 6.4b compared the log-odds of the rates
pooled over the 100 seeds, while the analysis takes the mean of the differences of
log-odds seed by seed, like every other paired difference. Both are legitimate; they are
not the same quantity. With a warm-up of 1.5 hours, the difference of participation of
`proxy_vs_control` is +0.0835 [+0.0799; +0.0871].

## Alternatives considered

- **A separate command for figures** (`analyze`, then `plot`): more control, one more
  step to learn; figures can be turned off instead.
- **Analysing automatically at the end of an experiment:** convenient, but a researcher
  could not change the warm-up without running everything again.
- **Settings given only as options of the command:** simpler, but nothing would keep what
  was planned before the results were seen.
- **Normal approximation** (±1.96 standard errors): no dependency, but too narrow with few
  seeds. **Bootstrap:** no assumption of normality, but random (a seed of analysis to
  record), slower, and not better for means of differences. **Our own quantile of
  Student:** no dependency, but numerical code to write and maintain for one function.
- **pandas:** convenient, but heavy for what the analysis needs.
- **matplotlib and scipy as an optional extra** (`[plots]`): a lighter package, but
  researchers would forget the extra.
- **A continuity correction for log-odds** at 0 and 1: an arbitrary constant would change
  the results.
- **Log-odds of rates pooled over the seeds:** one value per condition, but not a paired
  comparison, and no interval from the pairs.
- **Windows averaged with equal weights:** wrong when windows have different numbers of
  updates.
- **Summaries per window of the types and of the members**, so that every metric can
  exclude a warm-up: a larger change, left for later.
- **`pyplot`:** shorter code, but global state shared between figures and a backend to
  choose.

## Consequences

- Researchers obtain, with one command, the comparison of their conditions, on both
  scales, with intervals, curves and figures; the settings of the analysis are archived
  with the experiment.
- Extension developers declare the metrics of their models, or write their own kinds.
- Installing gasp-sim installs scipy and matplotlib (several tens of megabytes).
- The lockfile `uv.lock` must be updated by the maintainer (`uv lock`), since continuous
  integration installs with `--locked`.

## Open points

- The duration of the warm-up (ODD §5).
- Summaries per window of the types and of the members, so that every metric can exclude
  a warm-up.
- Analyses across the cells of a grid (regions where the spiral appears and where the proxy
  corrects it): step 7c.
- A correction of the Gini coefficient for small teams.
- Figures for more than eight conditions (small multiples).
- Real-time figures during a run: step 8.

## Revisit when

- sensitivity analyses (step 7c) need statistics that the paired difference does not give;
  or
- experiments become too large for the summaries to be read in memory.
