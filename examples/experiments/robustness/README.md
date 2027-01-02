# Robustness study of compositions

These experiment files run plans A1 (an anxious member) and A2 (introverts and their
colleagues) of the study of compositions again, with **one setting of frame P changed at a
time**, to learn which conclusions of that study hold under other modelling assumptions.
The plan, with its expectations and the criteria that make a conclusion hold or fall,
written before any run, is `docs/explorations/robustness-study-plan.md`; the results are
in `docs/explorations/robustness-study-results.md`. They are results of the model under its
assumptions, not empirical findings.

**The reference version of the study is 0.1.0**: its runs were made with it. To be sure of
the same results, use it or version 0.1.1, which has the same model and needs much less
memory for large experiments. Version 0.2.0 adds simulated work and other reactions to the
dog, which these files do not use; a test checks that every case keeps the settings it has
in version 0.1.0 (ADR-0030).

Every file uses `../compositions/frames/frame_p.yaml` as its base: keep the two folders side
by side.

The seeds are those of the study of compositions (10001 to 11000): repetition *r* is the
same team as in `compositions/a1_anxious_member.yaml` or
`compositions/a2_introverts_colleagues.yaml`, so that every run pairs with the run of frame
P of the same cell, condition and seed.

## Files

| Files | Change from frame P | Cells | Runs |
|---|---|---|---|
| `a1_shared_climate.yaml`, `a2_shared_climate.yaml` | `perception: shared` (also removes the initial impressions drawn) | as A1, as A2 | 6 000 each |
| `a1_inertia_4h.yaml`, `a2_inertia_4h.yaml` | `climate_rule.inertia_hours: 4` instead of 16 | as A1, as A2 | 6 000 each |
| `a1_climate_weight_1.yaml`, `a2_climate_weight_1.yaml` | `expression.climate_weight: 1` instead of 2 | as A1, as A2 | 6 000 each |
| `a1_climate_weight_4.yaml`, `a2_climate_weight_4.yaml` | `expression.climate_weight: 4` instead of 2 | as A1, as A2 | 6 000 each |
| `a1_courage_0_2.yaml`, `a2_courage_0_2.yaml` | `reactions.courage.weight: 0.2` instead of 0.4 | as A1, as A2 | 6 000 each |
| `a1_courage_0_8.yaml`, `a2_courage_0_8.yaml` | `reactions.courage.weight: 0.8` instead of 0.4 | as A1, as A2 | 6 000 each |
| `a1_dose.yaml` | none; member 0 at neuroticism 0.7 or 0.8 | neutral, anxious 0.7, anxious 0.8 | 6 000 |
| `a2_mild.yaml` | none; introverts at extraversion 0.35, colleagues at 0.35, 0.5 or 0.65 | introverted, neutral, extraverted colleagues | 6 000 |

Every file has the conditions `control` (no proxy) and `gasp`; in the files of variants the
change applies to both. 84 000 runs in all, about 77 minutes on two processes.

## Running them

Check a file without running it:

    uv run gasp-sim experiment examples/experiments/robustness/a1_inertia_4h.yaml --dry-run

Every file, in a shell (Linux, macOS):

    for f in examples/experiments/robustness/*.yaml; do uv run gasp-sim experiment "$f"; done

In PowerShell (Windows):

    Get-ChildItem examples/experiments/robustness/*.yaml | ForEach-Object { uv run gasp-sim experiment $_.FullName }

The analyses use the settings of the study of compositions, unchanged: the groups of
members and the metrics are the same. They need version 0.1.1 or later (ADR-0027). In a
shell:

    for d in results/robustness_a1_*; do
      uv run gasp-sim analyze "$d" --settings examples/experiments/compositions/analysis/a1_anxious_member.yaml
    done
    for d in results/robustness_a2_*; do
      uv run gasp-sim analyze "$d" --settings examples/experiments/compositions/analysis/a2_introverts_colleagues.yaml
    done

The outputs list these settings as changed after the runs, since version 0.1.0 cannot
declare groups of members in an experiment file; they were committed with the plan, before
the runs.

The comparison of a variant with frame P, run by run, is not done by `gasp-sim analyze`,
which reads one experiment at a time: it pairs `run_values.csv` (and `members.csv`) of the
two experiments by cell, condition and seed.
