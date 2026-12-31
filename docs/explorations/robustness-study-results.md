# Results of the robustness study of compositions

- **Date:** 2026-12-30
- **Status:** results of the model of version 0.1.0 under its assumptions, not empirical
  findings. No result "validates" or "confirms" anything; directions are "compatible with"
  or "contrary to" a hypothesis.
- **Plan:** `robustness-study-plan.md`, committed before the runs (commit `6b48383`,
  merged by pull request #32)
- **Experiment files:** `examples/experiments/robustness/` (see its README); analyses with
  the settings of `examples/experiments/compositions/analysis/` for A1 and A2
- **Versions:** runs with version 0.1.0 (stated in the manifest of each of the 14
  experiments); analyses with the development version after step 7e (`4d35d37`)
- **Related:** `composition-study-plan.md`, `composition-study-results.md` (revised with
  this report); ADR-0019, ADR-0020, ADR-0022 to ADR-0027

The study of compositions reached its conclusions in one frame, frame P. This study ran its
plans A1 (an anxious member) and A2 (introverts and their colleagues) again, on the same
teams (seeds 10001 to 11000), with one setting of frame P changed at a time: a shared
climate, an inertia of the climate of 4 hours instead of 16, a weight of the climate of 1
or 4 instead of 2, a weight of the courage of 0.2 or 0.8 instead of 0.4. Two more files
changed the values of the compositions themselves.

## 0. Summary

| Conclusion of the study of compositions | In the six variants | Kind |
|---|---|---|
| C1. An anxious member hardly reaches their colleagues (P1 negligible) | **Holds** in all six: P1 from −0.0015 to −0.0065 | emergent |
| C2. The colleagues weigh about a tenth of the direct gap (ratio ≤ 0.2) | **Holds** in five; **falls narrowly with a weight of the climate of 4** (ratio 0.209) | emergent |
| C3. The gain of the proxy is positive in every composition | Positive in every cell of every variant (100 % of the paired teams) | **set by construction** (see below) |
| C4. The differences of gain between compositions are small (≤ 20 % of the gain) | **Holds** in all six: at most 10.7 % | emergent |
| C5. The proxy does not help mostly the introverts (P4 negligible) | Holds in five; **undetermined** with a weight of the climate of 4 | secondary |
| C6. The proxy lowers the inequality of speech | Holds in all six, from −6 % to −31 % of the Gini coefficient | mostly construction |
| C7. The proxy acts more in quiet teams | Holds in all six | emergent |

**C3 is a check, not a finding.** In this model a member who sees the sad dog decides with
a raised climate, and a raised climate always raises the probability of speaking; with a
weight of the courage of 0 the two conditions give identical runs (ODD, step 6.2), and the
model holds no mechanism that could work against the proxy (no distraction, habituation or
rejection of the device). A positive gain therefore follows from the assumption that
members react to the dog; whether a real proxy has an effect is an empirical question this
model cannot answer.

**What does not hold in size.** The gain of the proxy ranges from +0.028 to +0.154 and the
reduction of the Gini from −6 % to −31 % as the weights of the climate and of the courage
change; both weights are assumptions without an empirical basis. Only the directions and the
order between compositions hold. The values of the study of compositions (a gain of about
0.06, a reduction of 11 % to 14 %) belong to frame P.

## 1. Protocol

The plan gives the details. Fourteen experiments of 6 000 runs (3 cells, conditions control
and GASP, 1 000 seeds): 12 variants (6 settings × A1 and A2), `a1_dose.yaml` (member 0 at
neuroticism 0.7 or 0.8) and `a2_mild.yaml` (introverts at extraversion 0.35, colleagues at
0.35, 0.5 or 0.65). In every variant the change applies to both conditions. Every run pairs
with the run of frame P of the same cell, condition and seed in the study of compositions.
The categories are those of that study: with δ = 0.01, a difference is negligible (95 %
paired interval within ±δ), notable (beyond δ on one side) or undetermined.

## 2. Departures from the plan

- **C3 is reported as a check set by construction**, not as a main conclusion that "holds".
  The plan listed it among the main conclusions; this was a mistake of the plan, seen after
  the runs: the model cannot give a negative gain. Its verdict is unchanged; only its
  reading is.
- **Duration:** about 100 minutes on two processes, not 77.
- No other departure: the files, criteria and thresholds are those committed before the
  runs; no main contrast was undetermined, so no seed was added.

## 3. Checks

| Check | Result |
|---|---|
| K0 (static, before the runs): every variant differs from A1 or A2 by the setting announced only | Passed (the shared climate also removes the initial impressions drawn, as announced) |
| K1: the neutral cell of `a1_dose` gives the runs of the neutral cell of A1 again | 2 000 identical pairs |
| K2: the controls of the four files of the courage give the controls of A1 and A2 again | 12 000 identical pairs |
| K3: environment | reference runs of the tests: 16 passed; `proxy_vs_control`: +0.0824 [+0.0789 ; +0.0859] |

## 4. Verdicts by variant

Speech per consultation of members (P1, P3, P4), participation of the team (gain, C4);
paired 95 % intervals.

| Variant | C1: P1 | C2: P3, direct gap, ratio | C4: largest difference of gains | C5: P4 | C6: Gini (A1 and A2) | C7 |
|---|---|---|---|---|---|---|
| Frame P (reminder) | −0.0031 [−0.0033 ; −0.0029] | +0.0103; −0.1099; 0.094 | 9.4 % | −0.0024, negligible | −13.4 % to −13.9 % | holds |
| Shared climate | −0.0029 [−0.0030 ; −0.0027] | +0.0091; −0.1136; 0.080 | 9.8 % | −0.0024, negligible | −13.3 % to −13.7 % | holds |
| Inertia 4 h | −0.0044 [−0.0046 ; −0.0042] | +0.0144; −0.1065; 0.135 | 8.0 % | −0.0050, negligible | −14.5 % to −15.5 % | holds |
| Weight of the climate 1 | −0.0015 [−0.0016 ; −0.0014] | +0.0047; −0.1144; 0.042 | 9.0 % | −0.0010, negligible | −6.2 % to −6.4 % | holds |
| **Weight of the climate 4** | −0.0065 [−0.0069 ; −0.0062] | **+0.0199 [+0.0192 ; +0.0205]; −0.0952; 0.209** | 6.4 % | **−0.0098 [−0.0114 ; −0.0083], undetermined** | −27.9 % to −30.8 % | holds |
| Courage 0.2 | as frame P (identical controls) | as frame P | 7.7 % | −0.0027, negligible | −6.8 % to −7.2 % | holds |
| Courage 0.8 | as frame P | as frame P | 10.7 % | +0.0022, negligible | −25.1 % to −25.7 % | holds |

- **C1** is negligible everywhere; with two anxious members P1 is about double (from
  −0.0031 with a weight of the climate of 1 to −0.0128 [−0.0133 ; −0.0123] with a weight of
  4).
- **C2** falls with a weight of the climate of 4: the introverts speak 0.020 more beside
  extraverted colleagues, a notable difference and a fifth of the direct gap, and 0.016 less
  beside introverted colleagues.
- **C3:** the gain is positive for 100 % of the paired teams in every cell of every
  variant (section 0 for its reading).
- **C7:** an anxious member raises the exposure to the alert (+0.017 to +0.024 of the
  consultations), introverted colleagues raise it and extraverted ones lower it, in every
  variant.

## 5. Size of the gain and comparison with frame P

Neutral team of A1; differences paired run by run with frame P (same seed, cell and
condition).

| Variant | Control | GASP | Gain | Exposure to the alert | Control, variant − frame P | Gain, variant − frame P |
|---|---|---|---|---|---|---|
| Frame P | 0.3358 | 0.3988 | +0.0631 | 59.1 % | — | — |
| Shared climate | 0.3365 | 0.3992 | +0.0626 | 59.0 % | +0.0008 [+0.0004 ; +0.0012] | −0.0005 [−0.0008 ; −0.0001] |
| Inertia 4 h | 0.3154 | 0.3881 | +0.0728 | 61.4 % | −0.0204 [−0.0209 ; −0.0198] | +0.0097 [+0.0092 ; +0.0102] |
| Weight of the climate 1 | 0.3606 | 0.3884 | +0.0278 | 61.6 % | +0.0248 [+0.0242 ; +0.0255] | −0.0353 [−0.0358 ; −0.0347] |
| Weight of the climate 4 | 0.2698 | 0.4235 | +0.1537 | 53.5 % | −0.0660 [−0.0673 ; −0.0647] | +0.0907 [+0.0895 ; +0.0918] |
| Courage 0.2 | 0.3358 | 0.3699 | +0.0341 | 65.5 % | 0 (identical) | −0.0289 [−0.0294 ; −0.0284] |
| Courage 0.8 | 0.3358 | 0.4424 | +0.1067 | 49.7 % | 0 (identical) | +0.0436 [+0.0429 ; +0.0443] |

The decline of participation in the control (first window against the last fifth, start of
two hours) measures the strength of the spiral: +0.056 in frame P, +0.022 with a weight of
the climate of 1, +0.162 with a weight of 4, +0.061 with an inertia of 4 hours.

## 6. Values of the compositions

| File | Result |
|---|---|
| `a1_dose.yaml` | P1: −0.0016 [−0.0017 ; −0.0015] (N 0.7), −0.0024 [−0.0026 ; −0.0023] (N 0.8), −0.0031 (N 0.9, frame P): about 0.008 per unit of N − 0.5. Anxious member minus unchanged members: −0.0357, −0.0509, −0.0646 |
| `a2_mild.yaml` | P3: +0.0053 [+0.0050 ; +0.0055] and −0.0051 [−0.0054 ; −0.0049]; direct gap −0.0561; ratio 0.094, as in frame P; P4: −0.0015 [−0.0025 ; −0.0006] |

## 7. Hypotheses and expectations

| Hypothesis | Verdict |
|---|---|
| HR1: P1 negligible for the perception, the weight of the climate 1 and both courages | Compatible |
| HR2: with a weight of the climate of 4, P1 about 2.5 times, P3 notable, ratio above 0.2 | Compatible: P1 × 2.1, still negligible; P3 × 1.9, notable; ratio 0.209 |
| HR3: the gain grows a little less than proportionally with the courage; differences between compositions in proportion | Compatible: gain × 0.54 at 0.2 and × 1.69 at 0.8; largest difference 7.7 % to 10.7 % of the gain |
| HR4: P1 about proportional to N − 0.5; milder A2 halves P3 with the same ratio | Compatible: P1 linear; the gap of the anxious member a little less than proportional; ratio 0.094 |
| HR5: positive gain and lower Gini in every variant | Compatible (set by construction for the gain, section 0) |

Expectations of the plan (a linear approximation set on frame P) against results:

| Variant | P1 expected / found | P3 expected / found | Gain expected / found |
|---|---|---|---|
| Shared climate | ≈ −0.003 / −0.0029 | ≈ +0.009 / +0.0091 | ≈ +0.06 / +0.0626 |
| Inertia 4 h | −0.003 to −0.005 / −0.0044 | +0.010 to +0.015 / +0.0144 | ≈ +0.06 / **+0.0728** |
| Weight of the climate 1 | ≈ −0.0014 / −0.0015 | ≈ +0.0045 / +0.0047 | smaller / +0.0278 |
| Weight of the climate 4 | ≈ −0.008 / −0.0065 | ≈ +0.03 / **+0.0199** | uncertain / **+0.1537** |
| Courage 0.2 | identical / identical | identical / identical | ≈ +0.033 / +0.0341 |
| Courage 0.8 | identical / identical | identical / identical | +0.10 to +0.12 / +0.1067 |
| Dose N 0.7 and 0.8 | ≈ −0.0016 and −0.0024 / −0.0016 and −0.0024 | — | — |
| Milder A2 | — | ≈ +0.005 / +0.0053 | — |

The approximation came close except with a weight of the climate of 4, where P3 stays
below it, and for the gain with an inertia of 4 hours, which it did not foresee.

## 8. Interpretation

What follows reads the results; claims marked "probable" are not measured by this study.

- **The dilution holds.** Over a range where the strength of the spiral varies more than
  sevenfold (decline of the control from 0.022 to 0.162), an anxious member never reaches
  their colleagues by more than 0.0065 of speech per consultation. The dose shows the same
  effect, linear in the fear of the member. A shared climate, in which a member weighs 1/8
  instead of 1/7, changes almost nothing; it was a weak test, and a rule in which a single
  silence stands out remains untested.
- **The pull of the colleagues depends on the strength of the spiral.** It goes from about
  a twentieth of the direct gap (weight 1) to a fifth (weight 4). "About a tenth" is true
  for the weight of frame P only. The feedback through the climate amplifies it: P1 and P3
  roughly double when the weight doubles.
- **The size of the gain is an assumption.** The weight of the climate multiplies the
  effect of the courage, which acts on the climate with which members decide, and the
  weight of the courage sets it directly: the gain goes from +0.028 to +0.154. With a weight
  of the climate of 4 the dog is sad less often (53.5 % of the consultations) and the team
  gains more than twice as much. The ratio of the differences between compositions to the
  gain stays between 6 % and 11 %.
- **A shorter inertia (4 hours) lowers the control and raises the gain.** Probable: the
  climate starts at 0.5 and moves towards a lower level; with an inertia of 16 hours it is
  still on its way for much of the 80 hours, with 4 hours it gets there sooner. The team
  then spends more time below the threshold of the dog (exposure 61.4 % instead of 59.1 %).
- **The reduction of the inequality follows the size of the gain** (−6 % to −31 %): the
  equal rise in log-odds narrows the gaps more when it is larger.

## 9. Consequences for the study of compositions

`composition-study-results.md` is revised with this report:

- "every composition gains" becomes "in this model, where members react to the dog by
  assumption, the gain stays positive in every composition", set by construction;
- the gain of about 0.06 and the reduction of the Gini of 11 % to 14 % are values of frame
  P, not stable properties of the model;
- "about a tenth of the direct gap" (Q2) holds for the weight of the climate of frame P,
  and goes from a twentieth to a fifth over the range tested.

The answers to Q1, Q3 and the targeting of quiet teams are unchanged.

## 10. Running the study again and seeing the figures

From the root of the repository, in a shell (about 100 minutes on two processes):

```
for f in examples/experiments/robustness/*.yaml; do uv run gasp-sim experiment "$f"; done
for d in results/robustness_a1_*; do
  uv run gasp-sim analyze "$d" --settings examples/experiments/compositions/analysis/a1_anxious_member.yaml --format pdf
done
for d in results/robustness_a2_*; do
  uv run gasp-sim analyze "$d" --settings examples/experiments/compositions/analysis/a2_introverts_colleagues.yaml --format pdf
done
```

The figures are in `results/robustness_<file>-…/analysis-…/figures/`, as for the study of
compositions: `across_participation` (level and gain by cell),
`across_speech_gini_per_consultation`, `across_alert_exposure`, `curves_cNN`. The
comparison with frame P (section 5) pairs `run_values.csv` of the two experiments by cell,
condition and seed; the tool does not draw it.
