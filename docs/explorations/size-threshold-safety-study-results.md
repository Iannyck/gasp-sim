# Results of the study of size, threshold and safety

- **Date:** 2026-12-31
- **Status:** results of the model of version 0.1.0 under its assumptions, not empirical
  findings. No result "validates" or "confirms" anything; directions are "compatible with"
  or "contrary to" a hypothesis.
- **Plan:** `size-threshold-safety-study-plan.md`, committed before the runs (commit
  `f789427`, merged as `8c03fe3` by pull request #34)
- **Experiment files:** `examples/experiments/size_threshold_safety/` (see its README), with
  the settings of the analyses, committed with the plan
- **Versions:** runs with version 0.1.0 (stated in the manifest of each of the 5
  experiments); analyses with the development version (`8c03fe3`)
- **Related:** `composition-study-results.md` (revised with this report),
  `robustness-study-results.md`; ADR-0019,
  ADR-0020, ADR-0022 to ADR-0028

The conclusions of the study of compositions were reached with teams of eight, a dog that is
sad when fewer than half of the members wrote, and a psychological safety drawn in U[0, 1].
This study varied these three conditions (plans T and S), ran plan T again with two other
weights of the climate, and explored the reward of the happy dog (plan R).

## 0. Summary

| Question | Answer in this model (frame P unless stated) | Kind |
|---|---|---|
| Q1. Does the silence of an anxious member reach the others more in a small team? | **Yes, about twice as much at 4 members as at 8** (−0.0070 against −0.0032 of speech per consultation); negligible in frame P, but **notable at 4 members with a weight of the climate of 4** (−0.0141) | emergent |
| Q2. Does the size of the gain change with the size of the team? | It grows with the size at thresholds 0.5 (+0.0152 from 4 to 12 members) and 0.75; hardly changes at 0.25 | mostly construction (the rule of the threshold counts people) |
| Q3. Does the proxy still act mostly in quiet teams when its threshold changes? | Yes at 0.25 and 0.5; hardly at 0.75, where the dog is sad most of the time | emergent |
| Q4. Is the assumed gain larger in teams with a low mean safety? | Yes: −0.0332 from a mean of 0.3 to 0.7, mostly because it drops above 0.5 | emergent |
| Q5. At an equal mean, does the spread of safety change the gain? | Little: −0.0079, negligible | emergent |
| Q6. Does the reward widen the gap between those who speak much and the others? (exploratory) | Yes in absolute value, mostly through the assumed link from extraversion to the reward | mostly construction |

**What this study does not show.** A positive mean gain is set by construction: members react
to the sad dog by assumption, and no mechanism of the model works against the proxy. The
study reads how the size of this assumed effect varies, not whether a real proxy helps.

**Little is new in mechanism.** The results follow closely the sizes computed before the runs
from the formulas of the model, without the simulator (section 7). The study makes the
conditions of the previous conclusions precise; it does not reveal a mechanism that the
formulas do not contain.

## 1. Protocol

The plan gives the details. Frame P of the study of compositions, seeds 20001 to 21000 (new
teams), paired across conditions and cells; 74 000 runs.

| File | Cells | Conditions | Runs |
|---|---|---|---|
| `t_size_threshold.yaml` (T, main) | 4, 8 or 12 members × neutral or member 0 anxious (neuroticism 0.9) | control; GASP at thresholds 0.25, 0.5, 0.75 | 24 000 |
| `s_safety_laws.yaml` (S, main) | safety: 0.5 for all; U[0.25, 0.75]; U[0, 1]; U[0.05, 0.55]; U[0.45, 0.95] | control, GASP | 10 000 |
| `t_climate_weight_1.yaml`, `t_climate_weight_4.yaml` (secondary) | those of plan T | control, GASP at 0.5; weight of the climate 1 or 4 instead of 2 | 2 × 12 000 |
| `r_reinforcement.yaml` (R, exploratory) | introverts with introverted, neutral or extraverted colleagues; the last also with the same sensitivity to the reward for all | control, GASP, GASP with a reward of weight 0.05 or 0.2 | 16 000 |

Members 1 to 3 are the same people in every cell of plan T and of its variants, whatever the
size of the team. Intervals are paired 95 % Student intervals over 1 000 repetitions; they
measure the uncertainty of the draws under the assumptions of the model. In frame P, with
δ = 0.01 (0.05 per unit of safety for a slope), a difference is negligible (interval within
±δ), notable (beyond δ on one side) or undetermined. Differences of gains are also given as
a share of a reference gain, because the size of the gain depends on two weights without
empirical basis (`robustness-study-results.md`).

## 2. Departures from the plan

- **One experiment was finished in two steps.** `t_size_threshold` ran out of memory (8 GB)
  while its tables were being gathered, after its 24 000 runs were complete. No run was made
  again: it was finished with the function of the tool that resumes an experiment, and a
  gathering that writes the tables run by run. On the pilot this gives the files of the tool
  byte for byte.
- **"Set by construction" holds for the mean gain, not for every team.** The plan says that
  no mechanism works against the proxy; yet 6 of the 30 000 paired comparisons of
  plan T and of its variants give a slightly negative gain (down to −0.006), all at a
  threshold of 0.25. Probable: an intention expressed earlier, under the alert, is no longer
  there to be expressed later.
- **Duration:** about 80 minutes for the runs on two processes, not 90.
- No other departure: files, criteria and thresholds are those committed before the runs. No
  main contrast was undetermined, so no seed was added.

## 3. Checks

| Check | Result |
|---|---|
| K1 (static, before the runs): the cases shared with the study of compositions have the same configuration | Passed |
| K2: in plan R, without reward, the link from extraversion to the reward changes nothing | 2 000 identical pairs |
| K3: the same members at every size; in plan S, the same rank of safety | 3 000 people identical in plan T and its variants; ranks kept for the 8 000 members of plan S |
| K4: plan A1 on new teams (8 members, threshold 0.5) | Intervals overlap: unchanged members −0.0032 [−0.0033 ; −0.0030] against −0.0031 [−0.0033 ; −0.0029]; difference of gains +0.0011 [+0.0007 ; +0.0014] against +0.0009 [+0.0006 ; +0.0012] |
| K5: the exposure to the alert grows with the threshold | In each of the 6 cells of plan T |
| Environment | Reference runs of the tests: 16 passed; `proxy_vs_control`: +0.0824 [+0.0789 ; +0.0859] |

The five main contrasts were computed again, apart from the tool, from `members.csv` and
`run_values.csv`: same values.

## 4. Main contrasts (frame P)

| Contrast | Difference | Category | Share of the reference gain |
|---|---|---|---|
| **P1** (Q1): members 1 to 3, one anxious minus neutral, 4 members, control; speech per consultation | −0.0070 [−0.0074 ; −0.0067] | negligible | — |
| **P2** (Q2): gain at 12 members minus gain at 4, threshold 0.5 | +0.0152 [+0.0143 ; +0.0161] | notable | +24 % (8 members) |
| **P3** (Q3): slope of the gain on the mean safety, 8 members, threshold 0.25 | −0.065 [−0.069 ; −0.062] | notable | −71 % per 0.2 of safety |
| P3, threshold 0.5 | −0.084 [−0.090 ; −0.078] | notable | −27 % |
| P3, threshold 0.75 | −0.028 [−0.037 ; −0.019] | negligible | −6 % |
| **P4** (Q4): gain at a mean safety of 0.7 minus 0.3 | −0.0332 [−0.0342 ; −0.0322] | notable | −49 % (`moderate`) |
| **P5** (Q5): gain with U[0, 1] minus gain with 0.5 for all | −0.0079 [−0.0088 ; −0.0070] | negligible | −11 % (`same`) |

## 5. Secondary results

### 5.1 An anxious member, by size and weight of the climate

Members 1 to 3, one anxious minus neutral, control:

| Weight of the climate | 4 members | 8 members | 12 members | Ratio 4 / 8 |
|---|---|---|---|---|
| 1 | −0.0036 [−0.0038 ; −0.0034] | −0.0015 [−0.0016 ; −0.0013] | −0.0010 [−0.0011 ; −0.0009] | 2.4 |
| 2 (frame P) | −0.0070 [−0.0074 ; −0.0067] | −0.0032 [−0.0035 ; −0.0030] | −0.0022 [−0.0023 ; −0.0020] | 2.2 |
| 4 | **−0.0141 [−0.0149 ; −0.0133]** | −0.0068 [−0.0072 ; −0.0064] | −0.0042 [−0.0044 ; −0.0039] | 2.1 |

- "The effect decreases with the size" **holds** with the three weights.
- "Negligible at 4 members" holds with weights 1 and 2 and **falls with a weight of 4**.
- The effect at 4 minus the effect at 8, frame P: −0.0038 [−0.0042 ; −0.0034] (computed
  apart from `members.csv`; the tool does not give it).
- The proxy hardly changes this effect: difference of the gains of members 1 to 3 from
  −0.0001 to +0.0028 over sizes and thresholds, all negligible.

### 5.2 Gain by size and threshold (neutral teams)

| Threshold | 4 members | 8 members | 12 members | 12 − 4 |
|---|---|---|---|---|
| 0.25 | +0.0189 (18.1 %) | +0.0185 (17.3 %) | +0.0167 (15.8 %) | −0.0022 [−0.0028 ; −0.0016], negligible |
| 0.5 | +0.0528 (49.5 %) | +0.0631 (58.9 %) | +0.0680 (63.8 %) | +0.0152 [+0.0143 ; +0.0161], notable |
| 0.75 | +0.0836 (78.5 %) | +0.0971 (91.4 %) | +0.1014 (96.0 %) | +0.0178 [+0.0168 ; +0.0188], notable |

In brackets, the share of consultations at which the alert was seen. The level of the
control does not depend on the size (0.3357, 0.3361 and 0.3369; 12 − 4: +0.0011
[−0.0028 ; +0.0051]). At a threshold of 0.5 the gain also grows with the size with a weight of
the climate of 1 (+0.0078 [+0.0073 ; +0.0083], 28 % of the gain at 8) and of 4 (+0.0303
[+0.0284 ; +0.0321], 20 %).

Exploratory: read as a number of members instead of a share, the threshold gives very
different gains (two members needed: +0.0528 in a team of 4, +0.0185 in a team of 8). A
setting of the dog "in number of members" would not transfer from one size to another.

### 5.3 Targeting of quiet teams, by size

Slope of the gain on the mean safety of the team, and share of the gain per 0.2 of safety:

| Threshold | 4 members | 8 members | 12 members |
|---|---|---|---|
| 0.25 | −0.047 [−0.051 ; −0.044] (−50 %) | −0.065 [−0.069 ; −0.062] (−71 %) | −0.076 [−0.080 ; −0.073] (−91 %) |
| 0.5 | −0.063 [−0.068 ; −0.057] (−24 %) | −0.084 [−0.090 ; −0.078] (−27 %) | −0.096 [−0.103 ; −0.089] (−28 %) |
| 0.75 | −0.037 [−0.044 ; −0.030] (−9 %) | −0.028 [−0.037 ; −0.019] (−6 %) | −0.010 [−0.019 ; −0.001] (−2 %) |

At every size, the lower the threshold, the more the gain is concentrated, as a share, in
teams with a low safety; and the smaller the gain is.

### 5.4 Distributions of psychological safety

| Safety | Control | Gain | Exposure to the alert |
|---|---|---|---|
| 0.5 for all (`same`) | 0.3308 | +0.0697 | 58.4 % |
| U[0.25, 0.75] (`moderate`) | 0.3321 | +0.0679 | 58.7 % |
| U[0, 1], that of the article | 0.3376 | +0.0618 | 58.8 % |
| U[0.05, 0.55], mean 0.3 | 0.2327 | +0.0767 | 77.6 % |
| U[0.45, 0.95], mean 0.7 | 0.4458 | +0.0435 | 39.2 % |

From a mean of 0.3 to 0.5 the gain falls by 0.0088 [0.0078 ; 0.0097]; from 0.5 to 0.7, by
0.0245 [0.0236 ; 0.0253]. The difference between the two falls is 0.0157 [0.0142 ; 0.0172].
The level of the control with U[0, 1] minus 0.5 for all is undetermined (+0.0067
[+0.0033 ; +0.0102]).

### 5.5 Inequality of speech

The proxy lowers the Gini coefficient of speech per consultation in every cell. In plan T, at
a threshold of 0.5, by 12 % (4 members), 14 % (8) and 15 % (12); between 5 % and 32 % with the
other weights of the climate; at a threshold of 0.25, by about 4 %. The coefficients
themselves cannot be compared between sizes.

## 6. Exploratory: the reward (plan R)

Extraverted colleagues minus introverts, difference of their gains over the control:

| Condition | With the link from extraversion to the reward | Same sensitivity for all |
|---|---|---|
| No reward | +0.0026 [+0.0017 ; +0.0035] | +0.0026 (identical runs) |
| Weight 0.05 | +0.0375 [+0.0362 ; +0.0388] | +0.0071 [+0.0058 ; +0.0084] |
| Weight 0.2 | +0.0667 [+0.0649 ; +0.0685] | +0.0079 [+0.0062 ; +0.0096] |

- What the reward adds to the gap (against GASP without reward) is +0.0349 at weight 0.05
  with the link and +0.0045 without it: **about nine tenths of the widening come from the
  assumed link**, not from who writes.
- The introverts gain too: +0.0597 without reward, +0.0743 and +0.1041 with it.
- The Gini stays below that of the control in every cell (−0.025 to −0.049). Against GASP
  without reward it rises in one case only, very little (+0.0012 [+0.0007 ; +0.0018],
  extraverted colleagues, weight 0.05).
- The reward also raises the gain of the team (from +0.061 to +0.093 and +0.137 with
  extraverted colleagues), by construction. Its weights have no empirical basis.

## 7. Hypotheses and expectations

| Hypothesis | Verdict |
|---|---|
| HT1: the effect of an anxious member decreases with the size, roughly as 1 / (n − 1) | Compatible: ratio 2.2 between 4 and 8 members, 1.5 between 8 and 12 (2.3 and 1.6 for 1 / (n − 1)) |
| HT2: the level of the control hardly depends on the size | Compatible |
| HT3: at 0.5 the gain grows with the size | Compatible, a little less than expected |
| HT4: small effect of the size at 0.25, without an expected sign; positive at 0.75 | Compatible; the sign at 0.25 is not interpreted |
| HT5: larger gains in teams with a low safety at 0.25 and 0.5; as a share of the gain, the targeting weakens as the threshold rises | Compatible, at the three sizes |
| HT6: an anxious member hardly changes the gain (less than 0.005) | Compatible: at most 0.002 |
| HS1: the gain falls with the mean safety, more between 0.5 and 0.7 than between 0.3 and 0.5 | Compatible |
| HS2: the spread lowers the gain a little | Compatible |

Expectations (formulas of the model in expectation, `expectations.py`) against results:

| Quantity | Expected | Found |
|---|---|---|
| Members 1 to 3 beside an anxious member, 4 / 8 / 12 members | −0.007 / −0.003 / −0.002 | −0.0070 / −0.0032 / −0.0022 |
| The same, 4 members, weight of the climate 1 and 4 | −0.004 and −0.015 | −0.0036 and −0.0141 |
| Gain at 0.5, 4 / 8 / 12 members | +0.051 / +0.062 / +0.068 | +0.0528 / +0.0631 / +0.0680 |
| Gain 12 − 4 at 0.25 / 0.5 / 0.75 | −0.002 / +0.017 / +0.019 | −0.0022 / +0.0152 / +0.0178 |
| Gain 12 − 4 at 0.5, weight of the climate 1 and 4 | +0.008 and +0.033 | +0.0078 and +0.0303 |
| Slope at 8 members, 0.25 / 0.5 / 0.75 | −0.06 / −0.09 / −0.03 | −0.065 / −0.084 / −0.028 |
| Gain at a mean safety of 0.3 / 0.5 / 0.7 | +0.077 / +0.068 / +0.042 | +0.0767 / +0.0679 / +0.0435 |
| `article` − `same` | −0.009 | −0.0079 |
| Gap with the reward 0.05, with and without the link | +0.035 and +0.006 | +0.0375 and +0.0071 |

The largest departure is on the effect of the size at 0.5: the formulas give +0.0167, outside
the interval found, because they place the gain at 4 members a little too low.

## 8. Interpretation

What follows reads the results; claims marked "probable" are not measured by this study.

- **The dilution depends on the size of the team.** Every member perceives the share of the
  others who wrote: one silent member weighs a third of it in a team of 4, a seventh in a
  team of 8. The effect on the others is about twice as large at 4, whatever the weight of
  the climate. The conclusion "an anxious member hardly reaches their colleagues" was
  obtained with teams of 8; in a team of 4 it holds only if the spiral is not too strong.
- **The gain grows with the size because the rule of the dog counts people.** With the same
  mean participation (about 0.34), the share who write at a given moment varies less in a
  large team, and reaches half of the team less often: the dog is sad more often (63.8 % of
  the consultations at 12 members, 49.5 % at 4). It is a property of the trigger, not a sign
  that a proxy suits large teams better.
- **The threshold trades the size of the gain for its targeting.** A low threshold gives a
  small gain, concentrated in teams with a low safety; a high threshold gives a larger gain,
  almost the same for all, with a dog that is sad most of the time (91.4 % at 8 members). The
  model holds no habituation: whether a dog that is nearly always sad would still be heeded
  is outside its reach.
- **Safe teams gain less.** Probable: with a mean safety of 0.7 the dog is sad half as often
  as with 0.3 (39.2 % against 77.6 %). The spread of safety matters little beside its mean.
- **The reward mostly returns the link that was put in.** The widening of the gap between
  extraverts and introverts nearly disappears when all are equally sensitive to the reward.

## 9. Limits, and what this adds to the study of compositions

- Sizes, thresholds, distributions and weights are choices of the plan, without empirical
  basis. The sizes of gains hold for frame P; only plan T was run with other weights of the
  climate, not plans S and R.
- The rule of perception of the climate, on which Q1 depends most, was not varied. A rule in
  which a single silence stands out could give another answer, above all in a small team.
- Not explored: the shape of the distribution of safety, its relation to personality,
  sizes other than 4, 8 and 12, an anxious member together with other traits.
- No comparison with the article: it studies teams of eight only and does not publish the
  threshold of the pet.

For the study of compositions: its answer to Q1 (one anxious member hardly reaches the
others) holds for teams of 8 and 12, and for teams of 4 only if the weight of the climate
is not much higher than in frame P. Its finding that the proxy acts more in quiet teams holds
at thresholds of 0.25 and 0.5, and almost disappears at 0.75. Its report is revised with this
one; none of its numbers changes.

## 10. Running the study again and seeing the figures

The commands are in `examples/experiments/size_threshold_safety/README.md`: 5 experiments
(about 80 minutes on two processes), then 14 analyses, one for each reference cell.

**Memory.** Gathering the tables of `t_size_threshold.yaml` did not fit in 8 GB, and each of its
analyses takes about 6 GB. If the command stops at that point, the runs are kept:
`gasp-sim experiment <file> --resume <directory>` finishes the experiment, on a computer with
more memory, without running them again.

The figures are in `results/size_threshold_safety_<file>-…/analysis-…/figures/`:
`across_participation` (level and gain by cell), `across_alert_exposure`,
`across_speech_gini_per_consultation`, `curves_cNN`. They show unpaired intervals across
cells, wider than the paired differences of the tables: read the tables, look at the figures.
There is no figure yet for groups of members (P1), differences between cells (P2, P4, P5) and
slopes (P3). The runs are deterministic; two analyses of the same runs on two computers agree
within a relative tolerance of 1e-12.
