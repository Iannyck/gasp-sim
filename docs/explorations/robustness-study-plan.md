# Plan of the robustness study of compositions

- **Date:** 2026-12-30, written and validated **before any run**, and committed before the
  runs.
- **Status:** plan. The runs use version 0.1.0, like the study of compositions. Results
  obtained with a later model (tasks, step 6.5) are not mixed with these. Results will be
  results of the model under its assumptions, not empirical findings.
- **Experiment files:** `examples/experiments/robustness/` (see its README)
- **Related:** `composition-study-plan.md`, `composition-study-results.md`; ADR-0020,
  ADR-0022 to ADR-0027; model specification (ODD) §7

The study of compositions (`composition-study-plan.md`, `composition-study-results.md`)
reached its conclusions in one frame, frame P. This study runs plans A1 (an anxious member,
question Q1) and A2 (introverts and their colleagues, question Q2) again with **one setting
of frame P changed at a time**, to learn which conclusions hold and which depend on a
precise modelling assumption. It does not look for "better" values: the other values follow
a rule fixed before the runs (half and double of the value of frame P, or the other
perception), not their results.

## 1. Decisions

| No. | Decision |
|---|---|
| R1 | Files run again: A1 and A2 only (contrasts P1 to P4, Gini, exposure), conditions control and GASP (not `fear`) |
| R2 | A variant changes one setting of frame P |
| R3 | Perception: (a) shared climate; (b) inertia of 4 hours instead of 16 |
| R4 | Weight of the climate: 1 and 4 (half and double of 2) |
| R5 | Weight of the courage: 0.2 and 0.8 (half and double of 0.4) |
| R6 | Values of the compositions: A1 with one anxious member at neuroticism 0.7 and 0.8; a milder A2 (introverts at extraversion 0.35, colleagues at 0.35, 0.5 or 0.65) |
| R7 | Seeds 10001 to 11000, those of the study of compositions: the same teams, so that every run pairs with the run of frame P without running it again |
| R8 | What makes a conclusion hold or fall is declared before the runs (section 4) |

## 2. Files and runs

All in `examples/experiments/robustness/`, with `base: ../compositions/frames/frame_p.yaml`.
In the 12 files of variants the change is written in both conditions; the cells are those
of A1 or A2, copied unchanged.

| Files | Change from frame P | Runs |
|---|---|---|
| `a1_shared_climate.yaml`, `a2_shared_climate.yaml` | `perception: shared` | 2 × 6 000 |
| `a1_inertia_4h.yaml`, `a2_inertia_4h.yaml` | `climate_rule.inertia_hours: 4` | 2 × 6 000 |
| `a1_climate_weight_1.yaml`, `a2_climate_weight_1.yaml` | `expression.climate_weight: 1` | 2 × 6 000 |
| `a1_climate_weight_4.yaml`, `a2_climate_weight_4.yaml` | `expression.climate_weight: 4` | 2 × 6 000 |
| `a1_courage_0_2.yaml`, `a2_courage_0_2.yaml` | `reactions.courage.weight: 0.2` | 2 × 6 000 |
| `a1_courage_0_8.yaml`, `a2_courage_0_8.yaml` | `reactions.courage.weight: 0.8` | 2 × 6 000 |
| `a1_dose.yaml` | cells: neutral; member 0 at neuroticism 0.7; member 0 at 0.8 | 6 000 |
| `a2_mild.yaml` | introverts (0 to 3) at extraversion 0.35; colleagues (4 to 7) at 0.35, 0.5 or 0.65 | 6 000 |

**84 000 runs in all**, about 77 minutes on two processes at the pace of the study of
compositions.

Checked in the code:

- With the individual memory, the impressions follow the climate rule of the team unless
  `perception.inertia_hours` is given: `climate_rule.inertia_hours: 4` changes the inertia
  of the impressions.
- The shared climate is the climate of the whole team, **the member included** (a member
  weighs 1/8 of it instead of 1/7 of what the others see), and it **removes the initial
  impressions drawn** for each member: everyone starts from the initial climate 0.5. These
  are two linked changes, inherent to that perception, not two variants.
- In `a1_dose.yaml` only member 0 is anxious, as in the cell "one anxious" of A1.
- The analyses use the settings of `examples/experiments/compositions/analysis/` for A1 and
  A2 unchanged (same groups of members, same metrics).

## 3. Expectations, written before any run

**Where the numbers come from (an assumption of method):** a linear approximation of the
feedback of the climate, set on the result P1 of frame P only, without running the
simulator. A member perceives the share of the seven others who wrote; if their speech
answers the perceived climate with a slope k, the effect on the unchanged members is
ΔS = (k · Δq / 7) / (1 − 6k/7), where Δq is the drop of the anxious member (−0.068).
P1 = −0.0031 gives **k ≈ 0.25** for a weight of the climate of 2, and k is taken
proportional to that weight. The approximation ignores the change of the level of
participation, the curvature of the logistic function and the triggering of the dog: **the
sizes are orders of magnitude (within about 50 %)**; the directions are surer. For A2, the
same computation with the same k needs a direct rise of the speech of the colleagues of
about 0.056 to give P3 = +0.010: that rise is **deduced, not measured**, and is used for
the other variants.

| Variant | P1 (unchanged members, one anxious, control) | P3 (introverts, extraverted colleagues, control) | Gain of the neutral team | Reasoning |
|---|---|---|---|---|
| Frame P (reminder) | −0.0031 | +0.0103 | +0.063 | published results |
| Shared climate | ≈ −0.003 | ≈ +0.009 | ≈ +0.06 | a member weighs 1/8 instead of 1/7: little change |
| Inertia 4 h | −0.003 to −0.005 | +0.010 to +0.015 | ≈ +0.06 | same equilibrium, reached sooner within the 80 hours: a slightly larger effect on average over the run |
| Weight of the climate 1 | ≈ −0.0014 | ≈ +0.0045 | smaller | k halved, weaker feedback |
| Weight of the climate 4 | ≈ −0.008 | ≈ +0.03 | uncertain | k doubled, and the feedback grows (denominator 1 − 6k/7 ≈ 0.57) |
| Courage 0.2 | **identical** to frame P (−0.0031) | **identical** (+0.0103) | ≈ +0.033 | without proxy the courage does nothing: identical controls by construction |
| Courage 0.8 | **identical** | **identical** | ≈ +0.10 to +0.12 | gain a little less than doubled: a larger gain makes the dog sad less often (step 6.3: gains almost proportional to the weight, slightly concave) |
| Dose N 0.7 / 0.8 | ≈ −0.0016 / −0.0024 | — | — | drop of the anxious member about proportional to their fear (≈ −0.033 / −0.049) |
| Milder A2 | — | ≈ +0.005 | — | direct gap between introverts and extraverts about halved (≈ −0.055); ratio P3 / direct gap unchanged (≈ 0.09) |

| Hypothesis | Statement | Contrary if |
|---|---|---|
| **HR1** (emergent) | The dilution (P1 negligible) holds for the perception (a, b), the weight of the climate 1 and both courages | P1 notable in one of these variants |
| **HR2** (emergent) | With a weight of the climate of 4, the effect on the colleagues grows more than proportionally: P1 about 2.5 times that of frame P, still negligible or undetermined; P3 notable, and the ratio P3 / direct gap above 0.2 | P1 and P3 grow less than twice |
| **HR3** (mostly built in) | The gain of the proxy grows with the weight of the courage, a little less than proportionally; the differences between compositions grow in the same proportion as the gain | gain at 0.8 more than twice that at 0.4, or a ratio of the differences to the gain that changes by more than half |
| **HR4** (built in) | Dose: P1 and the drop of the anxious member vary about in proportion to N − 0.5; milder A2: P3 about halved, ratio P3 / direct gap unchanged | an effect clearly faster than linear at the extremes |
| **HR5** | Every composition gains, and the proxy lowers the Gini, in every variant | a gain or an effect on the Gini whose interval contains 0 or changes sign in a cell |

What this predicts: the conclusions hold everywhere **except perhaps with a weight of the
climate of 4**, where the weak spread of an individual would depend on the strength of the
feedback. If so, it will be the main reservation to add to the conclusions of the study of
compositions.

## 4. What makes a conclusion hold or fall

For every variant (12 files), with the threshold δ = 0.01 and the categories of the study of
compositions (negligible, notable, undetermined, from the paired 95 % interval):

| Conclusion of the study of compositions | Holds if | Falls if | Status |
|---|---|---|---|
| **C1. An anxious member hardly reaches their colleagues** | P1 (one anxious, control) negligible | P1 notable | **main** |
| **C2. The colleagues weigh about a tenth of the direct gap** | P3 (extraverted colleagues, control) / \|direct gap introverts − extraverts\| ≤ 0.2 (ratio of the point estimates) | ratio > 0.2 | **main** |
| **C3. Every composition gains** | interval of the gain of participation above 0 in every cell | an interval contains 0 or is negative | **main** |
| **C4. The differences of gain between compositions are small** | every difference of gains (participation, cell minus reference) ≤ 20 % of the gain of the reference (point estimates) | a difference beyond 20 % | **main** |
| C5. The proxy does not help mostly the introverts | P4 negligible in absolute value | P4 notable | secondary |
| C6. The proxy lowers the inequality of speech | interval of GASP − control of the Gini below 0 in every cell | otherwise | secondary |
| C7. The proxy acts more in silent teams | exposure to the alert: one anxious > neutral; introverted > neutral > extraverted colleagues (paired differences) | an order reversed | secondary |

- **Undetermined:** a main contrast left undetermined gets seeds 11001 to 12000, for its file
  only, as in the study of compositions. If it stays undetermined, the conclusion is
  reported "at the limit" for that variant.
- **Dose and milder A2** are read for HR4 (shape of the relation between dose and effect);
  they do not enter the verdicts on C1 to C7, since they change the composition itself.
- **Variants of the courage:** C1 and C2 are identical to frame P there by construction
  (identical controls); they serve C3, C4 and C6.
- The thresholds 0.2 (C2) and 20 % (C4) are choices of this plan, with a margin over the
  values of frame P (0.094 and at most 10 %); they come from no source.
- No correction for multiple comparisons (ADR-0024); hence four main conclusions only.

## 5. Comparison with frame P

Every file is analysed with the settings of `compositions/analysis/` (one call per file, 14
in all). The comparison **variant minus frame P**, run by run (same seed, same cell, same
condition), is computed from `run_values.csv` and `members.csv` of the two experiments: the
tool does not compare two experiments with each other. It is descriptive and does not
enter the verdicts of section 4.

## 6. Checks

Done before the runs, without running:

- The 14 files are valid, without warning, with version 0.1.0 and with `main` (`77df606`);
  84 000 runs planned.
- **K0 (static):** for every cell and condition, the resolved configuration of every
  variant differs from that of A1 or A2 only by the setting announced (the shared climate
  also removes the three settings of the initial impressions, section 2). The neutral cell
  of `a1_dose.yaml` has the configuration of that of A1.
- The code of the model is identical between version 0.1.0 and `main`.

On the runs, before any reading:

- **K1:** the neutral cell of `a1_dose.yaml` gives the runs of the neutral cell of A1 again
  (2 000 identical pairs).
- **K2:** the controls of the four files of the courage give the controls of A1 and A2
  again (12 000 identical pairs).
- **K3:** environment: the reference runs of the tests, and `proxy_vs_control` (+0.0824).

If K1 or K2 fails, nothing is read before the cause is found.

## 7. Steps

1. Commit, before the runs: this plan, the 14 files, a README and a test.
2. Runs with version 0.1.0 (the folder `robustness/` copied over the tag with
   `compositions/`), without a first batch: the files differ from those of the study of
   compositions by one setting, and K0 is checked.
3. K1 to K3, then the analyses with `main` and the comparison with frame P.
4. Reading by section 4, then the report.

## 8. Limits

- The other values follow a rule (half, double) without an empirical basis; they do not
  cover the whole plausible space.
- One setting at a time: interactions between settings are not explored.
- The shared climate is a weak test of the dilution (1/8 instead of 1/7). A test in which a
  single silence stands out would need another rule of reading (`last_messages`), whose
  effect is not known well enough to include it.
- The expectations of section 3 come from a rough approximation: a departure from them is a
  result, not an error.
