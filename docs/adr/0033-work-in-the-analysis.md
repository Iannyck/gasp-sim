# ADR-0033: Work compared by the analysis, and what an experiment does not have

- **Status:** Accepted
- **Date:** 2027-01-01
- **Amends:** ADR-0024 (metrics that an experiment may not have), ADR-0026 (results of the
  members that a team may not have)
- **Related:** ADR-0030 (studies keep their model), ADR-0031 and ADR-0032 (work), ODD 8,
  roadmap (step 6.5)

## Context

Runs record the work of the members (ADR-0031, ADR-0032), but `gasp-sim analyze` did not
compare it. Two cases stood in the way: results recorded with version 0.1 have no summary
`work`, and the analysis refuses a summary that is missing; runs without tasks have one
without any row, and every table would gain empty rows.

## Decision

1. **Five metrics of work**, over the whole run:

   | Metric | What it measures |
   |---|---|
   | `tasks_completed_per_member` | tasks completed, mean of the members |
   | `task_failure_share` | failed / (completed + failed) |
   | `blocked_time_share` | hours blocked / all hours |
   | `help_request_share` | blockages with a request / blockages |
   | `hours_to_help_request` | mean hours from the blockage to the request |

   The last one leaves out the blockages without request, so it is read beside the fourth:
   members who start to ask, but late, make it rise.
2. **What the experiment does not have is left out**, not written as empty:
   - a summary that the manifest of the experiment does not list was not recorded by the
     version that ran it. Its metrics are left out, and **the command says so**;
   - a summary without a row in any run (no tasks) is expected. Its metrics are left out, and
     only the manifest of the analysis says so (`metrics_left_out`);
   - a summary that is listed but whose file is gone is still an error, and so is a setting
     (`cell_metrics`, responses of `composition`) that names a metric left out. The primary
     metric is never left out.
3. **The work of the members** is joined in `members.csv`, and the tasks completed and the
   hours blocked are compared member by member and group by group, when there are tasks.
4. **`silence_share` counts `resolved`**, as the summary `types` does (ADR-0032). Results
   that do not have this column count it as 0: the status did not exist.

## Evidence

- Three experiments recorded with the model of version 0.1 (two conditions; groups of
  members and a reference cell; a grid with maps) give the same tables and figures, byte for
  byte, as before this change; only the manifest differs.
- `examples/experiments/work_and_silence.yaml` (100 seeds, differences with the control
  condition, results of the model under its assumptions):

| | Control | Nobody writes | GASP, `silence` | GASP, `participation` 0.5 |
|---|---|---|---|---|
| Tasks completed per member | 14.43 | −0.93 | +0.03 | +0.10 |
| Time blocked | 14.4 % | +6.0 points | −0.2 | −0.9 |
| Blockages with a request | 50.8 % | −50.8 points | +0.2 | +6.3 |
| Hours to the request | 1.66 | – | −0.04 | −0.23 |

## Alternatives considered

- **Empty rows for what is absent:** one rule less, but every analysis without tasks would
  have five more metrics without values, in every table.
- **Running the old experiments again:** the studies were made with their own version on
  purpose (ADR-0030).
- **Deciding from the version number** in the manifest: the list of summaries says it
  directly, also for the models of extensions.
- **Tasks completed by the team** rather than per member: not comparable between teams of
  different sizes.
- **The delay until the request with the blockages without request counted as the whole
  blockage:** one number instead of two, but it would mix silence and the time it takes to
  find the way out alone.

## Consequences

- An extension can add a summary to its model without making its former results unreadable.
- The metrics of work cannot exclude a warm-up: work is not summed per time window.
- In an experiment with tasks in one condition only, work has no pair to compare.

## Revisit when

- a study needs the work of the team per time window.
