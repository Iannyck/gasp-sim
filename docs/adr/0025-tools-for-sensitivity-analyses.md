# ADR-0025: Tools for sensitivity analyses: linked values, replaced components, decline, maps and a stationary start

- **Status:** Accepted; amended by ADR-0026 (start period of `PeriodChange` set by the
  analysis; comparison of the cells with a reference cell)
- **Date:** 2026-12-09
- **Amends:** ADR-0014 (dotted paths in overrides), ADR-0016 (metrics compared across
  cells in `ModelDefinition`), ADR-0021 (a dotted path changes one entry of a table replaced
  as a whole), ADR-0022 (open point: intentions that start empty), ADR-0023 (axes of
  linked values; a condition may replace a component that the grid varies inside), ADR-0024
  (metric kind `PeriodChange`, table `cells`, figures across cells, positions of the axes
  of figures rounded)
- **Related:** ODD §5, §8 and §9, dev-conventions §5, §9.5 to §9.8, roadmap step 7c

## Context

Step 7 makes the explorations of the model runnable by researchers: batches of paired runs
(7a, ADR-0023), their analysis (7b, ADR-0024), then sensitivity analyses of the settings
marked as assumptions (7c). Step 7c is split in two: the tools (7c1, this record), then the
explorations (7c2), whose results are submitted before anything is fixed.

Five needs came up while preparing the explorations:

- comparing consultations every 30 minutes and every hour means changing the period of the
  rhythm together with the windows that follow it (participation, reading, trigger of the
  proxy), otherwise a window shorter than a cycle sees part of it only (ODD appendix A,
  pitfall 9);
- varying the social risk of one message type was refused: the table `message_types` is
  replaced as a whole (ADR-0021), so a grid over `message_types.help_request.social_risk`
  left a type with only a risk;
- a grid over a setting of the proxy (its threshold, its window) was refused next to a
  control condition `proxy: none`, since both touched `proxy` (ADR-0023, rule 3);
- the decline of participation in the control condition (criterion (i) of the comparison
  with the article, ODD §9) was read on curves; a map needs one number per run;
- intentions start empty (ADR-0021): with the default speech model, nobody speaks at the
  first consultation, which hides the decline of the start (open point of ADR-0022).

## Decision

### Grid

1. **Linked values.** An axis of the grid may be a name with a group of settings that vary
   together:

   ```yaml
   grid:
     consultation_period:
       labels: [30 min, 1 h]          # optional
       set:
         - {rhythm.period_hours: 0.5, participation_window_hours: 0.5, reading.hours: 0.5}
         - {rhythm.period_hours: 1, participation_window_hours: 1, reading.hours: 1}
   ```

   Every value sets the same dotted paths; the name of the axis (lowercase letters, digits
   and `_`, not a column of `runs.csv`, not a setting of the grid) is the column of
   `runs.csv`, with the label of the value (by default the group, in YAML flow style); the
   manifest records the groups and their labels. A value of the axis that is a group
   `{set: ...}` cannot be mistaken for an ordinary axis, whose value is a list. The other
   rules are kept: a setting in one place only, every case checked before anything runs.
2. **Dotted paths in overrides.** A key of an override (a cell of the grid, a condition) may
   be a dotted path. A path that enters a field replaced as a whole changes the entry it
   names, which must exist: `message_types.help_request.social_risk: 0.5` changes the risk
   of `help_request` and keeps the other types; writing `message_types` itself still
   replaces the whole table. A misspelt type is an error that lists the types available.
   The cells of the grid are now merged as dotted paths.
3. **A condition may replace a component that the grid varies inside.** When a condition
   replaces a component by one of another type (`proxy: none` while the grid varies
   `proxy.trigger.threshold`; `proxy: {trigger: silence}` while it varies the threshold of
   the trigger `participation`), merging follows the rule of files and presets: a block
   whose type changes is replaced as a whole (ADR-0014, ADR-0018), and the values of the
   grid inside it have no effect in that condition. This is reported as a warning when the
   experiment starts and in its manifest, for example: "in condition 'control', proxy gasp
   is replaced by none: the grid setting proxy.trigger.threshold has no effect there (9 of
   18 cases)". Still errors: the same setting written by a condition and by the grid; a
   component written again with the same type as a short form (`proxy: gasp`), where it
   would be unclear whether the values of the grid are kept. The type in effect before the
   condition is read from the base with the values of the cell; if that configuration is
   invalid, the case is refused. Reasons: no syntax to learn; the same rule as files and
   presets; the only case where a mistake could go unseen stays an error. A case that was
   accepted silently before (a condition writing `{trigger: {type: silence}}` as a group of
   settings) is now reported as well. Side effect: the runs of the control condition are
   the same in every cell that only changes the proxy; they are run again, at a small cost,
   and the pairing stays exact.

### Measures and analysis across cells

4. **Metric kind `PeriodChange`:** the mean of a column per window over the first
   `early_windows` windows (1 by default) minus its mean over the last `late_share` of the
   windows (0.2 by default, at least one window), each weighted, after the warm-up;
   positive when the column declines; no value when the run has too few windows for the
   two periods to be apart. GASP declares `participation_decline` (weights:
   `climate_updates`): with windows of one cycle of consultations, the first cycle against
   the last fifth of the run, the reading of the explorations of steps 6.2 to 6.4b. It is a
   measure built for this project [assumption].
5. **Metrics across cells** (`ModelDefinition.cell_metrics`, by default the primary
   metric; each with one value per run): GASP compares `participation` and
   `participation_decline`. With a grid, the analysis writes a table `cells.csv`: one row
   per cell and condition other than the baseline, with, side by side for every such
   metric, the mean of the baseline and its interval, the mean of the condition, the
   paired difference, its interval and the number of pairs.
6. **Figures across cells**, for every metric across cells:
   - one axis that varies: `across_<metric>`, the mean of every condition and the paired
     difference along the values of the axis (numbers on a numeric axis, labels otherwise);
   - two axes or more: `map_<metric>_<condition>`, two maps over the first two axes that
     vary, the mean of the baseline (sequential scale, one hue) and the paired difference
     (diverging scale, gray at 0), one file per combination of the other axes (suffix
     `_kNN`). Values are written in the squares; axes with a single value are left out.

   Maps show continuous values: no threshold draws a region "where the spiral appears" or
   "where the proxy corrects it", since it would be an arbitrary cut, and an interval that
   excludes 0 does not say that a difference matters (ODD appendix A, pitfall 20).
7. **Identical figures:** the constrained layout of matplotlib measures text with values
   that can differ in the last digits from one figure to the next within a process, so
   that two analyses in one process could differ by 1e-10 of a point (seen with PDF). The
   positions of the axes are now computed once, rounded to 1e-6 of the figure and kept
   before saving; the files are identical again (decision 16 of ADR-0024, tested).

### Start of the intentions

8. **`initial_intentions: empty | stationary`** (`empty` by default: the reference runs
   and every earlier result are unchanged). With `stationary`, each member starts in the
   stationary state of its process of intentions, given its own probabilities of
   expression at the start (its safety, propensity and fear of isolation) in a neutral
   climate (0.5), without alert [assumption: a constant probability; the climate changes
   from the first cycles].
9. **How:** before the start, the process of intentions is run consultation after
   consultation, every period of the rhythm (`period_ticks`), with the sources, lifetimes
   and expression policy of the run, for as many consultations as the longest lifetime
   lasts. Since an intention created at the first consultation of this prelude is gone at
   its end, what is pending at the start no longer depends on the empty state the prelude
   began from: it is a draw from the stationary state, ages included, so that the
   intentions of the start do not all expire at the same time. Nothing of the prelude is
   written. The intentions still pending were created before tick 0 (negative
   `created_tick` in the table `intentions`); the decisions of the prelude count for their
   lifetime but not among the occasions of the run (`missed_occasions`, the decisions of
   the summary `types`). The first consultation of the run counts the time since the last
   consultation of the prelude, one period. The prelude draws from its own stream,
   `initial_intentions` (identifier 9, per member), a fixed number of times per member;
   the other streams do not move. A lifetime still alive after 1 000 consultations has no
   stationary state: the configuration is refused.

### Method

10. Sensitivity analyses vary **one setting at a time** around each setting, and draw
    **maps of two settings** for the interactions expected (step 7c2). Global methods
    (Latin hypercube sampling, Sobol indices) are left for after version 0.1.

## Verification

- With `stationary`, the mean number of intentions pending at the first decision of
  average members (`[article, intentions]`, 300 seeds of 12 members) matches the
  stationary state computed exactly for the speech baseline (ADR-0022), within four
  standard errors.
- The reference runs change only by the new setting written in `config.yaml`
  (`initial_intentions: empty`).
- Tests cover the rules of the linked values, the dotted paths, the four cases of a
  condition that touches a component of the grid, `PeriodChange`, the table `cells`, the
  figures across cells and their identical files.

## Alternatives considered

- **A section `linked:`** beside the grid: more visible, but a rule more on what is
  crossed with what. **Latin hypercube sampling** now: a design beyond what step 7c needs.
- **Copying the whole table of message types in every value of the grid:** safe but
  unreadable. **A scale factor of the risks** in the model: a setting of the model created
  for a need of the tools.
- **An axis limited to some conditions** (`applies_to: [gasp]`): explicit, and the control
  runs once; but a syntax more, and the control would belong to no cell, which changes
  the pairing in `runs.csv` and in the analysis. **Keeping the rule:** these maps could not
  be drawn in one paired experiment.
- **The slope of a regression** for the decline: it underestimates a fast decline followed
  by a plateau, the profile of the setting of the article. **The highest value of the start
  minus the end:** the start would be chosen after seeing the data.
- **Regions cut by a threshold** on the maps: an arbitrary cut.
- **For the start of the intentions:** the stationary state computed in closed form type
  by type (exact for independent decisions only, and with no age unless drawn
  separately); the arrival rate and the lifetime alone, without expression (it
  overestimates the intentions pending); no change (criterion (i) could not be checked
  with the default speech model).

## Consequences

- Researchers write sensitivity analyses as experiment files, read their results in one
  table and on maps, and choose the start of the intentions.
- Extension developers declare the metrics their models compare across cells.
- `ModelDefinition` has a new field (`cell_metrics`), and the reference files a new
  setting.

## Open points

- The duration of the warm-up (ODD §5), and the bounds of the periods of
  `participation_decline`.
- Whether the stationary start should use the climate perceived at the start rather than
  a neutral one.
- Global sensitivity methods; designs other than a grid.
- Maps for metrics per group (per message type).

## Revisit when

- the explorations of step 7c2 need comparisons that the paired difference per cell does
  not give; or
- rhythms become heterogeneous: the prelude uses the usual period of each member.
