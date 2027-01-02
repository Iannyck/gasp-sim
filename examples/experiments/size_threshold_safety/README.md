# Study of size, threshold and safety

These experiment files study three things on which the conclusions of the study of
compositions depend: the size of the team, the threshold of the dog and the distribution of
psychological safety. The plan, with its hypotheses and criteria written before any run, is
`docs/explorations/size-threshold-safety-study-plan.md`; the results are in
`docs/explorations/size-threshold-safety-study-results.md`. They are results of the model
under its assumptions, not empirical findings.

**What the study does not ask:** whether the proxy helps. In this model a positive gain is
set by construction (members react to the sad dog by assumption). The study asks how the
size of this assumed effect varies.

**The reference version of the study is 0.1.0**: its runs were made with it. To be sure of
the same results, use it or version 0.1.1, which has the same model and needs much less
memory for large experiments. Version 0.2.0 adds simulated work and other reactions to the
dog, which these files do not use; a test checks that every case keeps the settings it has
in version 0.1.0 (ADR-0030).

Every file uses `../compositions/frames/frame_p.yaml` as its base: keep the two folders side
by side. Seeds 20001 to 21000, not used by any earlier study, paired across conditions and
cells.

## Files

| File | Plan | Cells | Conditions | Runs |
|---|---|---|---|---|
| `t_size_threshold.yaml` | T, main | 4, 8 or 12 members, neutral or one anxious | control, GASP at thresholds 0.25, 0.5 and 0.75 | 24 000 |
| `s_safety_laws.yaml` | S, main | five distributions of psychological safety | control, GASP | 10 000 |
| `t_climate_weight_1.yaml` | T, robustness (secondary) | as T, weight of the climate 1 | control, GASP at 0.5 | 12 000 |
| `t_climate_weight_4.yaml` | T, robustness (secondary) | as T, weight of the climate 4 | control, GASP at 0.5 | 12 000 |
| `r_reinforcement.yaml` | R, exploratory | introverts and their colleagues; one cell without the link from extraversion to the reward | control, GASP, two weights of the reward | 16 000 |

74 000 runs in all, about 80 minutes on two processes. Gathering the tables of
`t_size_threshold.yaml` did not fit in 8 GB of memory: if the command stops there, its runs
are kept, and `--resume <directory>` finishes the experiment on a computer with more memory.

`expectations.py` computes the sizes expected in the plan from the formulas of the model,
without the simulator (about two minutes):

    uv run python examples/experiments/size_threshold_safety/expectations.py

## Running them

Check a file without running it:

    uv run gasp-sim experiment examples/experiments/size_threshold_safety/t_size_threshold.yaml --dry-run

Every file, in a shell (Linux, macOS):

    for f in examples/experiments/size_threshold_safety/*.yaml; do uv run gasp-sim experiment "$f"; done

In PowerShell (Windows):

    Get-ChildItem examples/experiments/size_threshold_safety/*.yaml | ForEach-Object { uv run gasp-sim experiment $_.FullName }

The analyses need version 0.1.1 or later (ADR-0027, ADR-0028). Each file of `analysis/`
gives one analysis, because an analysis has one reference cell:

    A=examples/experiments/size_threshold_safety/analysis
    R=results/size_threshold_safety
    for d in ${R}_t_*; do for s in $A/t_*.yaml; do uv run gasp-sim analyze "$d" --settings "$s"; done; done
    for s in $A/s_*.yaml; do uv run gasp-sim analyze ${R}_s_safety_laws-* --settings "$s"; done
    for s in $A/r_*.yaml; do uv run gasp-sim analyze ${R}_r_reinforcement-* --settings "$s"; done

The outputs list these settings as changed after the runs, since version 0.1.0 cannot
declare groups of members in an experiment file; they were committed with the plan, before
the runs.

### Pilot

The plan starts with a pilot on seeds 1 to 20 (1 480 runs), a technical check whose numbers
are not reported. In a shell:

    cd examples/experiments/size_threshold_safety
    mkdir -p pilot
    for f in *.yaml; do
      sed -e 's/first: 20001, count: 1000/first: 1, count: 20/' \
          -e 's/^name: /name: pilot_/' \
          -e 's#^base: ../#base: ../../#' "$f" > "pilot/$f"
    done
    cd ../../..
    for f in examples/experiments/size_threshold_safety/pilot/*.yaml; do uv run gasp-sim experiment "$f"; done

Delete the folder `pilot/` afterwards; it is not part of the study.

## Reading them

| Contrast of the plan | Table | Settings |
|---|---|---|
| P1: members 1 to 3 beside an anxious member, 4 members, control | `member_cell_differences.csv`, group `shared` | `t_from_4_neutral.yaml` |
| P2: gain at 12 members minus gain at 4, threshold 0.5 | `cell_differences.csv` | `t_from_4_neutral.yaml` |
| P3: slope of the gain on the mean safety of the team, 8 members, by threshold | `composition_effects.csv`, model `safety`, coefficient per unit | `t_from_8_neutral.yaml` |
| P4: gain with a high mean safety minus gain with a low one | `cell_differences.csv` | `s_from_low_mean.yaml` |
| P5: gain with the distribution of the article minus gain with the same safety for all | `cell_differences.csv` | `s_from_same.yaml` |

- The threshold of importance (0.01) is used in frame P only. The size of the gain depends
  strongly on two weights without empirical basis (robustness study), so every difference
  of gains is also given as a share of a reference gain.
- The Gini coefficient cannot be compared between sizes: its maximum is (n - 1) / n. Read
  the effect of the proxy on it at a given size.
