# Plan of the study of size, threshold and safety

- **Date:** 2026-12-31, written and validated **before any run**, and committed before the
  runs. First proposed on 2026-12-29; revised after the robustness study, before any run
  (section 11).
- **Status:** plan. The runs use version 0.1.0, like the two previous studies. Results
  obtained with a later model (tasks, step 6.5) are not mixed with these. Results will be
  results of the model under its assumptions, not empirical findings.
- **Experiment files:** `examples/experiments/size_threshold_safety/` (see its README)
- **Related:** `composition-study-results.md`, `robustness-study-results.md`; ADR-0019,
  ADR-0020, ADR-0022 to ADR-0028; model specification (ODD) §5, §7, §9, appendix A

The conclusions of the study of compositions depend on three conditions that it did not
vary: the size of the team (eight members), the threshold of the dog (0.5) and the
distribution of psychological safety (U[0, 1], as in the article). This study varies them.

**What it does not ask.** A positive gain of the proxy is **set by construction**: members
react to the sad dog by assumption, and no mechanism of the model works against the proxy
(no distraction, habituation or rejection). The study does not ask whether the proxy helps,
but how the size of this assumed effect varies.

## 1. Decisions

| No. | Decision | Reason, and what is lost |
|---|---|---|
| D1 | Sizes 4, 8 and 12; thresholds 0.25, 0.5 and 0.75 | Threshold × size is a whole number everywhere: every case differs and the share keeps its meaning. Size 6 is lost. |
| D2 | The threshold is a share of the team | It is the definition of the model. The reading in number of members stays possible (section 3). |
| D3 | Uniform distributions of safety, not beta | Every member keeps their rank from cell to cell. The shape of the distribution is not explored. |
| D4 | New seeds, 20001 to 21000 | Seeds 10001 to 12000 fed the hypotheses. The cells of 8 members become a repetition on new teams. |
| D5 | Runs with version 0.1.0, analyses with `main` | A stable reference; the model has not changed since. |
| D6 | Threshold of importance of a slope: 0.05 per unit of safety | The same as 0.01 for a difference of 0.2 in mean safety, the step of plan S (assumption). |
| D7 | Plan R kept, exploratory, weights 0.05 and 0.2 | No earlier result on the reinforcement; the weights come from a benchmark, not from data. |
| D8 | Study before step 6.5 | Results stay comparable with the previous studies. |
| D9 | Targeted robustness of plan T: weight of the climate 1 and 4 | It is where the conclusion on dilution is the most likely to fall. Not the weight of the courage (it does not change the controls) nor plan S (the expected signs hold in every frame). |

## 2. Questions

| Question | Status | Plan |
|---|---|---|
| Q1. Does the silence of an anxious member reach the others more in a small team? | main | T |
| Q2. Does the size of the gain change with the size of the team? | main | T |
| Q3. Does the proxy still act mostly in quiet teams when its threshold changes? | main | T |
| Q4. Is the assumed gain larger in teams with a low mean safety? | main | S |
| Q5. At an equal mean, does the spread of safety change the gain? | main | S |
| Q6. Does the reward widen the gap between those who speak much and the others? | exploratory | R |

## 3. Frame and cells

Frame P of the study of compositions (`compositions/frames/frame_p.yaml`), unchanged except
for the settings below.

### Plan T (`t_size_threshold.yaml`), 24 000 runs

One axis of six cells: 4, 8 or 12 members, neutral or with member 0 anxious (neuroticism
0.9, as in plan A1). `listed` needs exactly one profile per member, hence a single axis.
Four conditions: `control`, `gasp_t25`, `gasp_t50`, `gasp_t75`. The threshold is a condition
because it has no effect without proxy: as an axis it would repeat the controls.

Members who must have written for the dog not to be sad (strict comparison, checked in the
code):

| Threshold | 4 members | 8 members | 12 members |
|---|---|---|---|
| 0.25 | 1 | 2 | 3 |
| 0.5 (frame P) | 2 | 4 | 6 |
| 0.75 | 3 | 6 | 9 |

Members 0 to 3 are **the same people at every size**: the draws depend on the seed and on
the number of the member, not on the size (checked on the initial draws of 200 seeds).
Members 1 to 3, unchanged in every cell, carry the contrast on dilution. Exploratory: cases
that need the same number of members (4 at 0.5 and 8 at 0.25, and so on) give the other
reading of the threshold without another run.

### Targeted robustness of plan T, secondary, 24 000 runs

`t_climate_weight_1.yaml` and `t_climate_weight_4.yaml`: the six cells and the seeds of plan
T, `control` and `gasp_t50`, with a weight of the climate of 1 or 4 instead of 2 (half and
double, the rule of the robustness study).

### Plan S (`s_safety_laws.yaml`), 10 000 runs

Teams of 8, threshold 0.5, traits drawn as in frame P; `control` and `gasp`.

| Cell | Distribution | Mean | Standard deviation |
|---|---|---|---|
| `same` | 0.5 for all | 0.5 | 0 |
| `moderate` | U[0.25, 0.75] | 0.5 | 0.144 |
| `article` | U[0, 1], that of the article | 0.5 | 0.289 |
| `low mean` | U[0.05, 0.55] | 0.3 | 0.144 |
| `high mean` | U[0.45, 0.95] | 0.7 | 0.144 |

### Plan R (`r_reinforcement.yaml`), exploratory, 16 000 runs

The three compositions of plan A2 (members 0 to 3 introverted; colleagues introverted,
neutral or extraverted), and extraverted colleagues with the same sensitivity to the reward
for all (0.5), which cuts the link from extraversion to the reward. Conditions `control`,
`gasp`, `gasp_r05` (weight 0.05) and `gasp_r20` (0.2); bystanders get nothing. Benchmark of
the weights (assumption): with a sensitivity of 0.5, one reward moves the impression of an
author as much as about 1.2 or 4.7 cycles in which everybody else would have written.

**74 000 runs in all**, about 90 minutes on two processes at the pace of the robustness
study (84 000 in 100 minutes).

## 4. Where the expected sizes come from

`examples/experiments/size_threshold_safety/expectations.py` evaluates the formulas of the
model specification (ODD 7.3 to 7.5 and 7.8) in expectation: nobody speaks, the climate
follows the expected participation, the simulator is not used and nothing is fitted. For
teams of 8 it comes close to the published results, including those of the robustness study
(compared after they were known):

| Frame | Gain, expected / published | P1, expected / published |
|---|---|---|
| Frame P | +0.062 / +0.063 | −0.0033 / −0.0031 |
| Shared climate | +0.061 / +0.063 | −0.0029 / −0.0029 |
| Inertia 4 h | +0.072 / +0.073 | −0.0045 / −0.0044 |
| Weight of the climate 1 | +0.028 / +0.028 | −0.0015 / −0.0015 |
| Weight of the climate 4 | +0.151 / +0.154 | −0.0067 / −0.0065 |
| Courage 0.2 | +0.034 / +0.034 | −0.0033 / −0.0031 |
| Courage 0.8 | +0.103 / +0.107 | −0.0033 / −0.0031 |

Much of the answers therefore already follows from the formulas. The study measures above
all whether the full model departs from them at other sizes, thresholds and distributions; a
clear departure would teach more than an agreement.

## 5. Hypotheses, written before any run

**The numbers hold for frame P only.** The published gain goes from +0.028 to +0.154 when
the weights of the climate and of the courage change, two assumptions without empirical
basis.

| Hypothesis | Expected in frame P | Contrary if |
|---|---|---|
| **HT1 (Q1), emergent:** members 1 to 3 speak less beside an anxious member, and the effect **decreases with the size of the team**, roughly as 1 / (n − 1) | −0.007 (4), −0.003 (8), −0.002 (12) | the effect does not decrease with the size; in frame P only, it is notable at 4 |
| **HT2:** the level of the control hardly depends on the size | 12 − 4 within ±0.01 | notable difference |
| **HT3 (Q2), mostly by construction:** at 0.5 the gain grows with the size. The rule counts people: in a large team the share who write varies less around its mean (about 0.34) and exceeds 0.5 less often | +0.051 (4), +0.062 (8), +0.068 (12) | 12 − 4 negative; in frame P only, negligible |
| **HT4:** the effect of the size depends on the threshold: small at 0.25, **without an expected sign**, positive at 0.75 | 12 − 4: −0.002 and +0.019 | notable at 0.25; negative at 0.75; in frame P only, negligible at 0.75 |
| **HT5 (Q3), emergent:** the gain is larger in teams with a low safety at 0.25 and 0.5; at 0.75 the expectation holds for frame P only. **As a share of the gain**, the targeting weakens as the threshold rises | slope at 8: −0.06, −0.09, −0.03; per 0.2 of safety, −73 %, −29 %, −6 % of the gain | slope positive at 0.25 or 0.5; relative order reversed |
| **HT6:** an anxious member hardly changes the gain | less than 0.005 | notable difference |
| **HS1 (Q4):** the gain falls when the mean safety rises, and **falls more between 0.5 and 0.7 than between 0.3 and 0.5** | +0.077 (0.3), +0.068 (0.5), +0.042 (0.7) | larger gain at 0.7 than at 0.3; steeper fall between 0.3 and 0.5 |
| **HS2 (Q5):** at an equal mean, the spread lowers the gain a little | `article` − `same`: −0.009 | positive difference; in frame P only, beyond −0.02 |

What the formulas give in the seven frames above:

| Difference | Range | As a share of the gain | What holds |
|---|---|---|---|
| Gain 12 − 4, threshold 0.25 | −0.005 to +0.002 | −23 % to +4 % | small; the sign changes |
| Gain 12 − 4, threshold 0.5 | +0.008 to +0.033 | 20 % to 31 % | sign |
| Gain 12 − 4, threshold 0.75 | +0.008 to +0.056 | 17 % to 23 % | sign |
| Slope at 8, threshold 0.75 | +0.003 to −0.155 | +1 % to −18 % per 0.2 | neither size nor sign |
| `high mean` − `low mean` | −0.015 to −0.069 | −40 % to −61 % | sign and curvature |
| `article` − `same` | −0.004 to −0.024 | −11 % to −15 % | sign |
| Others beside an anxious member, 4 members | −0.004 to −0.015 | — | ratio of 4 to 8 members, about 2.2 (2.0 with a shared climate) |

**Targeted robustness**, expected before the runs:

| Weight of the climate | Members 1 to 3 beside an anxious member (4, 8, 12) | Gain 12 − 4, threshold 0.5 |
|---|---|---|
| 1 | −0.004, −0.002, −0.001 | +0.008 |
| 4 | **−0.015**, −0.007, −0.004 | +0.033 |

**Plan R** (does not serve to conclude): the reward raises the speech of its authors by
construction. With extraverted colleagues it would widen the gap of the gains between
colleagues and introverts (about +0.035 at weight 0.05), almost not with an equal
sensitivity (+0.006): the widening would be mostly set by construction. The Gini would still
fall against the control.

## 6. Measures and main contrasts

Measures: participation (level and paired gain), speech per consultation of the members
(both scales), exposure to the alert, Gini, decline of participation. The Gini cannot be
compared between sizes (its maximum is (n − 1) / n): only the effect of the proxy at a given
size.

| No. | Contrast (frame P) | Table (settings) |
|---|---|---|
| **P1** | Q1: members 1 to 3, one anxious minus neutral, **4 members**, control; speech per consultation | `member_cell_differences.csv` (`t_from_4_neutral`) |
| **P2** | Q2: gain at 12 minus gain at 4, neutral, threshold 0.5; participation | `cell_differences.csv` (`t_from_4_neutral`) |
| **P3** | Q3: slope of the gain on the mean safety of the team, 8 members, neutral, at the three thresholds | `composition_effects.csv` (`t_from_8_neutral`) |
| **P4** | Q4: gain `high mean` minus `low mean`; participation | `cell_differences.csv` (`s_from_low_mean`) |
| **P5** | Q5: gain `article` minus `same`; participation | `cell_differences.csv` (`s_from_same`) |

Everything else is secondary (targeted robustness, other sizes, thresholds and steps) or
exploratory (plan R).

## 7. Reading criteria

- **Threshold of importance: 0.01** on proportions, 0.05 per unit of safety on slopes. From
  the 95 % interval: *negligible in this model*, *notable* or *undetermined*. These
  categories serve **frame P only**: with a weight of the climate of 1 the same mechanism
  would give a "negligible" P2.
- **Relative reading, descriptive, without category:** every difference of gains is also
  given as a share of a reference gain: 8 members at the same threshold for plan T,
  `moderate` for P4, `same` for P5 (ratio of the point estimates).
- **Targeted robustness:** "the effect decreases with the size" holds if the point estimates
  of members 1 to 3 are ordered 4 > 8 > 12 in absolute value; "negligible at 4 members"
  holds if the interval is within ±0.01, falls if it is notable; "the gain grows with the
  size" holds if the interval of 12 − 4 is above 0.
- For every hypothesis: the sign, then the size against the expectation; "compatible with" or
  "contrary to". A gain above 0 is a check, never a result.
- **One extension only:** an undetermined main contrast gets seeds 21001 to 22000, for its
  file. If it stays undetermined, it is reported "of the order of the threshold". No
  extension for secondary contrasts.
- Foreseeable: P5 (−0.009 expected) may stay undetermined; P1 will probably be negligible.
- No correction for multiple comparisons (ADR-0024), hence five main contrasts.

## 8. Checks

Done without running (`tests/examples/test_size_threshold_safety_experiments.py`):

- The five files are valid, without warning, with version 0.1.0 and with `main`.
- **K1 (static):** at 8 members and threshold 0.5, plan T has the configurations of A1;
  `article` has that of plan C; the first three cells of plan R, without reward, those of
  A2. The two robustness files differ from plan T by the weight of the climate only.
- The code of the model is the same in version 0.1.0 and in `main` (`7f0c93d`).

On the runs, before any reading:

- **K2:** in plan R, the two cells of extraverted colleagues give identical runs without
  reward (`control` and `gasp`, 2 000 pairs).
- **K3:** members 1 to 3 have identical rows of `summary/agents.csv` in every cell of plan T
  and of its variants; in plan S every member keeps their rank of safety between the four
  spread distributions.
- **K4 (repetition on new seeds):** at 8 members and threshold 0.5, the intervals overlap
  those of A1: −0.0031 [−0.0033, −0.0029] for the unchanged members, +0.0009
  [+0.0006, +0.0012] for the difference of gains.
- **K5:** in every cell of plan T the mean exposure to the alert grows with the threshold.
- Environment: the reference runs of the tests, and `proxy_vs_control` (+0.0824).

If K2, K3 or K5 fails, nothing is read before the cause is found. K4 is statistical: a
failure is reported and examined. The analysis of cells of different sizes was checked by
reading the code only; the pilot will try it.

## 9. Steps

1. Commit, before the runs: this plan, the experiment files, the settings of the analyses,
   `expectations.py`, a README and a test.
2. Pilot on seeds 1 to 20 (1 480 runs): technical check, numbers not reported.
3. Runs with version 0.1.0, the folders `compositions/` and `size_threshold_safety/` copied
   over the tag.
4. K2 to K5, then the analyses with `main`, then the reading and the report.

Version 0.1.0 refuses groups of members in an experiment file: the settings are in
`analysis/`, and the outputs will list them as changed after the runs although they are
committed before.

## 10. Limits

- Sizes, thresholds, distributions and weights are choices of the plan, without empirical
  basis.
- **The sizes of the gains and of their differences hold for frame P.** Outside it, only the
  signs named in section 5 are expected, and only plan T is run with other weights of the
  climate; plans S and R are not.
- An inertia of 4 hours lowers the control (−0.020) and raises the gain (+0.010) in the
  robustness study; it is not varied here.
- The shape of the distribution of safety and its relation to personality are not explored.
- The rule of perception of the climate, on which Q1 depends most, is unchanged.
- No new reference.

## 11. Changes since the first proposal, made before any run

| Change | Reason |
|---|---|
| A positive gain is said to be set by construction; Q4 and plan R reworded | Robustness study: the model cannot give a negative gain |
| Expected sizes limited to frame P; table of their range | The gain goes from +0.028 to +0.154 with two weights without empirical basis |
| Relative reading added; categories limited to frame P | The same mechanism changes category with the frame |
| HT1 bears on the decrease with the size | At 4 members the effect could be notable with a weight of the climate of 4 |
| HT4: no expected sign at 0.25; HT5: relative order added, 0.75 limited to frame P | The formulas give a sign that changes with the frame |
| HT3 and HS2: numeric criteria limited to frame P; HS1: curvature added to the criteria | Same reason; the curvature holds in every frame |
| D9, two robustness files | To run the case in which the conclusion on dilution may fall, rather than rely on the formulas |
| Duration: 90 minutes instead of 45 | 24 000 more runs, and the pace of the robustness study |
