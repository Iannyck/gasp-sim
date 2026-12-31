# Results of the study of compositions

- **Date:** 2026-12-30
- **Status:** results of the model of version 0.1.0 under its assumptions, not empirical
  findings. No result "validates" or "confirms" anything; directions are "compatible with"
  or "contrary to" a hypothesis.
- **Plan:** `composition-study-plan.md` (questions, hypotheses and criteria written before
  any run)
- **Experiment files:** `examples/experiments/compositions/` (see its README), with the
  settings of the analysis given after the runs in `analysis/`
- **Versions:** runs with version 0.1.0 (tag `v0.1.0`; the model has not changed since);
  analyses with version 0.1.0 (P2, P5, checks), step 7d (`47c9607`; P1, P3, P4, P6, the
  exposure to the proxy) and step 7e (`4d35d37`; plan C)
- **Revised:** 2026-12-30, after the robustness study (`robustness-study-results.md`): a
  positive gain is set by construction (sections 0, 7 and 8), and the size of the gain and
  of the reduction of the Gini are values of frame P, not stable properties of the model.
  No number of this report changed.
- **Revised:** 2026-12-31, after the study of size, threshold and safety
  (`size-threshold-safety-study-results.md`): the answer to Q1 holds for teams of 8 and of
  12, with a reservation for teams of 4; the targeting of quiet teams depends on the
  threshold. No number of this report changed.
- **Related:** ADR-0020 (Big Five), ADR-0022 (fear of isolation), ADR-0023 (paired runs),
  ADR-0024 (analysis), ADR-0026 (members, reference cell), ADR-0027 (groups of members,
  settings after the runs), ADR-0028 (gain and composition); the report of the
  sensitivity analyses (`sensitivity-analyses.md`)

The article notes as a limitation that all its agents react to the proxy in the same way.
This study asked how the effect of the proxy GASP depends on the personalities in a team of
eight.

## 0. Summary

| Question | Answer in this model | Set by construction or emergent |
|---|---|---|
| Q1. Does a very anxious member silence the team? | No: the anxious member speaks much less (−0.065 of speech per consultation), the seven others hardly less (−0.003); the proxy does not change this. Obtained with teams of eight; in a team of 4 the effect on the others is about twice as large (section 8) | The member's own silence: construction. The others' near indifference: emergent, governed by how the climate is perceived |
| Q2. Do extraverts draw introverts into speaking? Does the proxy help introverts most? | A little (+0.010, a tenth of the direct gap between them in frame P; from a twentieth to a fifth when the weight of the climate changes); the proxy does not help introverts more on the absolute scale | Emergent (through the climate); the equal rise in log-odds is construction |
| Q3. At an equal mean, does the spread of a trait matter? | Hardly: every difference of level and gain below 0.006 | Emergent, under independent traits and linear links |
| Q4. Does the proxy reduce the inequality of speech? | Yes, by 11 % to 14 % of the Gini coefficient in frame P (6 % to 31 % when the weights of the climate and of the courage change), about as much in every composition | Mostly construction (logistic function, equal rise in log-odds) |
| Plan C (teams drawn) | After agreeableness (construction), what sets the level of the control (psychological safety, extraversion, neuroticism) also sets the gain; spread and extreme members do not | Partly emergent: the proxy, triggered by low participation, acts more often in quiet teams |

In this model, where members react to the sad dog by assumption, the gain of the proxy
stays positive in every composition (100 % of the paired teams in every cell). This is set
by construction: with a weight of the courage of 0 the two conditions give identical runs,
and the model holds no mechanism that could work against the proxy (distraction,
habituation, rejection of the device). It does not show that a real proxy has an effect.
Apart from agreeableness, whose effect is also set by construction, the differences of gain
between compositions are at most 0.0065, about a tenth of the gain itself. The gain itself
(about 0.06 in frame P) is not a stable property of the model: it goes from about 0.03 to
0.15 when the weights of the climate and of the courage change (`robustness-study-results.md`).

## 1. Protocol

The plan gives the details; this section recalls what the results rest on.

### Frame

**Frame P** (`frames/frame_p.yaml`), for plans A, B and C: the defaults of the simulator
(speech model `intentions`, individual memory of the climate, inertia 16 h, 10 working
days, Big Five with beta distributions of mean 0.5 and standard deviation 0.15), with a
stationary start of the intentions (ADR-0025) and the dog sad when fewer than half of the
members wrote during the last 30 minutes (trigger `participation`, threshold 0.5). Courage
`climate`, weight 0.4; no reinforcement. Psychological safety is drawn in U[0, 1], as in
the article.

**Frame AI** (`frames/frame_ai.yaml`, option O1, exploratory): the setting of the article
with the speech model `intentions` and personalities, courage 0.4: a climate shared by
everyone that changes within a few cycles, over 50 working hours.

### Compositions

| File | Cells (team of 8; a trait not named is 0.5) |
|---|---|
| A1 | neutral (reference); one anxious (member 0: N 0.9); two anxious (members 0 and 1) |
| A2 | members 0 to 3 at E 0.2 in every cell; members 4 to 7 at E 0.2, 0.5 (reference) or 0.8 |
| A3 | neutral (reference); one trait split, 0.2 for four members and 0.8 for four (mean 0.5): E, N or A |
| B1 | traits drawn; reference (sd 0.15); for E, N and A in turn: constant 0.5, or sd 0.25 |
| B2 (exploratory) | traits drawn; reference; the mean of E, N or A at 0.35 or 0.65 |
| C (exploratory) | traits drawn with the distributions of the frame, 2 000 teams |

Conditions: control (no proxy) and GASP everywhere; in A1 and A2 also GASP with the courage
`fear` (weight 0.8; option O2, exploratory).

In plan A only some members change from one cell to the next. The others, the **unchanged
members** (2 to 7 in A1, the introverts 0 to 3 in A2), are the same people in every cell:
same profile and, the seeds being paired, the same psychological safety, initial impression
and random draws. A difference in their speech between cells goes through the team (the
climate they perceive, the dog): it emerges from the model.

### Runs

Seeds 10001 to 11000 (plan C: 10001 to 12000), paired across conditions and cells. A pilot
on seeds 1 to 20 (1 480 runs) changed no file. The study: 76 000 runs, all completed, every
manifest giving version 0.1.0, about 68 minutes on two processes. The environment of the
runs (Python 3.13, NumPy 2.5.3) gives the reference runs of the tests byte for byte, and
the example `proxy_vs_control` gives exactly its published difference (+0.0824). On a
second computer, the runs of A1 gave the same values of P1 and P2, the bounds of the
intervals included.

### Measures and criteria of reading

Measures over the whole run (no warm-up): participation per window of 30 minutes; speech per
consultation of each member (a group of members is averaged within each run, then the
Student interval is taken over the repetitions); the Gini coefficient of speech per
consultation; the exposure to the alert of the dog; the mean social risk of the messages
expressed. In plans A and B every interval is a paired 95 % Student interval over 1 000
repetitions (plan C: section 5.2); it measures the uncertainty of the random draws under
the assumptions of the model.

**Threshold of practical importance δ = 0.01** on proportions (participation, speech per
consultation). From its 95 % interval, a difference is **negligible in this model** (within
±δ), **notable** (beyond δ on one side) or **undetermined at this precision** (otherwise).
Log-odds and Gini coefficients have no threshold in the plan: they are reported without a
category.

## 2. Deviations from the plan

- **The runs started before the plan was committed.** The plan was validated and recorded
  in the documents of the project before any run, and committed unchanged after their start
  (its date line says so).
- **Settings of the analysis given after the runs.** The groups of members, the contrasts
  and the metrics compared across cells (steps 7d and 7e, ADR-0027 and ADR-0028) did not
  exist when the runs were made. The plan had named them as needs before any run; the
  outputs of the analyses list them as changed after the runs.
- **Contrast P6 needed settings for A3 and B1,** not only A1 and A2: the plan reads it in
  plans A and B.
- **The threshold δ applies to proportions only.** The plan did not set one for Gini
  coefficients or log-odds; they are reported without a category.
- **P3 is notable by a hair:** the lower bound of its interval is 0.01001.
- **The code of the analysis changed version between readings** (0.1.0, then steps 7d and
  7e). The rows computed by version 0.1.0 are the same in the later analyses.
- **Mean social risk of the messages:** reported per cell, not interpreted, as the plan
  says.

## 3. Checks declared before the runs

| Check | Result |
|---|---|
| K1: in the control condition, cells that change only agreeableness give the runs of the reference cell | 3 000 pairs of runs identical (A3 "split A", B1 "A constant" and "A wide") |
| K2: the reference cells of B1 and B2 give the runs of plan C for seeds 10001 to 11000 | 4 000 pairs of runs identical |
| K3: the gain grows with agreeableness | B2: −0.0161 [−0.0165 ; −0.0157] at mean 0.35, +0.0144 [+0.0141 ; +0.0148] at 0.65; C: r = +0.388 [+0.350 ; +0.424] |

A further check, not declared: cell "split E" of A3 and cell "extraverted colleagues" of
A2 are the same team (four members at E 0.2, four at 0.8). They give the same runs (control
0.3376, gain +0.0610).

## 4. Results by question

Speech per consultation of the members, participation of the team; differences with their
95 % interval; frame P.

### 4.1 Q1: one very anxious member (A1)

| Contrast | Difference | Category | Hypothesis |
|---|---|---|---|
| **P1**, unchanged members (2 to 7), one anxious minus neutral, control | −0.0031 [−0.0033 ; −0.0029] | negligible | H1b: compatible |
| P1, two anxious minus neutral, control | −0.0063 [−0.0066 ; −0.0061] | negligible | H1b: compatible (about double) |
| P1, difference of the gains, one anxious | +0.0017 [+0.0014 ; +0.0019] | negligible | — |
| **P2**, participation, difference of the gains, one anxious | +0.0009 [+0.0006 ; +0.0012] | negligible | H1c: compatible |
| P2, two anxious | +0.0019 [+0.0015 ; +0.0024] | negligible | H1c: compatible |
| Anxious member minus unchanged members, same team, control | −0.0646 [−0.0715 ; −0.0576] | notable | H1a: compatible (0.05 to 0.08 expected) |

In log-odds, the unchanged members speak 0.015 less with one anxious colleague (0.031 with
two). The anxious member's silence reaches the others at about a twentieth of its size
(−0.003 against −0.065), less than the tenth expected by H1b. The participation of the
team, which counts the anxious member, falls by 0.011 (0.022 with two). The dog is sad more
often: the alert is seen at 61.3 % of the consultations with one anxious member and 63.5 %
with two, against 59.1 % in the neutral team (section 5.5).

Figures: `across_participation.png` and `curves_cNN.png` of the analysis of A1. No figure
yet for the groups of members (P1).

### 4.2 Q2: introverts and their colleagues (A2)

| Contrast | Difference | Category | Hypothesis |
|---|---|---|---|
| **P3**, introverts (0 to 3), extraverted minus neutral colleagues, control | +0.0103 [+0.0100 ; +0.0107] | notable (lower bound 0.01001) | H2b: compatible, at the low end (+0.01 to +0.03 expected) |
| P3, introverted minus neutral colleagues, control | −0.0092 [−0.0095 ; −0.0089] | negligible | H2b: compatible |
| P3, difference of the gains, extraverted colleagues | −0.0058 [−0.0063 ; −0.0053] | negligible | — |
| P3, difference of the gains, introverted colleagues | +0.0043 [+0.0039 ; +0.0048] | negligible | — |
| **P4**, with extraverted colleagues, gain of the introverts minus gain of the extraverts | −0.0024 [−0.0033 ; −0.0015] | negligible | H2c: compatible |
| Introverts minus extraverts, same team, control | −0.1099 [−0.1150 ; −0.1049] | notable | H2a: compatible (about 0.1 expected) |

In log-odds, P3 is +0.056 (extraverted colleagues) and −0.051 (introverted colleagues);
P4 is +0.032 [+0.028 ; +0.036] **in favour of the introverts**, on gains of about 0.3. By
construction, at equal agreeableness, the courage raises the log-odds of a single decision
equally for everyone; speech per consultation is not a single decision (a member can
express several intentions), so this small gap is not set exactly by construction, and its
origin (the aggregation of intentions or the climate) is not determined.

The effect of the colleagues on the introverts is about a tenth of the direct gap between
introverts and extraverts. The participation of the team moves more (−0.036 and +0.038),
since it counts the colleagues themselves. The exposure to the alert changes markedly:
72.7 % of the consultations with introverted colleagues, 66.1 % with neutral ones, 59.2 %
with extraverted ones.

Figures: `across_participation.png` and `curves_cNN.png` of the analysis of A2. No figure
yet for the groups of members (P3, P4).

### 4.3 Q3: spread at an equal mean (A3, B1)

| Cell (against the reference) | Level, control | Difference of the gains | Category | Hypothesis |
|---|---|---|---|---|
| A3, E split (0.2 / 0.8) | +0.0018 [+0.0012 ; +0.0024] | −0.0021 [−0.0028 ; −0.0014] | negligible | H3b: compatible |
| A3, N split | +0.0058 [+0.0052 ; +0.0064] | −0.0027 [−0.0034 ; −0.0020] | negligible | H3b: compatible |
| A3, A split | 0 (identical runs) | −0.0003 [−0.0007 ; +0.0001] | negligible | H3a: compatible |
| B1, E constant | −0.0003 [−0.0013 ; +0.0006] | +0.0007 [+0.0002 ; +0.0012] | negligible | H3b: compatible |
| B1, E wide (sd 0.25) | +0.0005 [−0.0003 ; +0.0013] | −0.0011 [−0.0015 ; −0.0006] | negligible | H3b: compatible |
| B1, N constant | −0.0014 [−0.0023 ; −0.0004] | +0.0007 [+0.0003 ; +0.0012] | negligible | H3b: compatible |
| B1, N wide | +0.0026 [+0.0019 ; +0.0034] | −0.0007 [−0.0012 ; −0.0003] | negligible | H3b: compatible |
| B1, A constant and A wide | 0 (identical runs) | −0.0000 and −0.0002 | negligible | H3a: compatible |

This is contrast **P5**, participation of the team. Whether these small differences come
from the curvature of the logistic function or from the feedback of the climate, as H3b
supposed, is not separated by this design.

Figures: `across_participation.png` of the analyses of A3 and B1.

### 4.4 Q4: inequality of speech (P6)

| Measure | Value |
|---|---|
| Gini of speech per consultation, GASP minus control, neutral team of A1 | −0.0241 [−0.0249 ; −0.0233], on a Gini of 0.173 in the control (about −14 %) |
| Same, every cell of A1, A2, A3 and B1 | from −0.020 to −0.027 (about −11 % to −14 %) |
| Difference of this effect between a cell and its reference | at most 0.0045 in absolute value in every file |
| A3 "A split", against the neutral team | +0.0045 [+0.0034 ; +0.0055]: the reduction is a little smaller |
| B1 "A wide", against the reference | +0.0017 [+0.0012 ; +0.0022] |

Compatible with H4: the proxy lowers the inequality, and a little less when agreeableness
is spread, as H4 allowed, but the second effect is very small. In the control condition,
splitting E or N raises the Gini by 0.019 and 0.013 (A3); splitting A changes nothing
(construction, K1).

Figures: `across_speech_gini_per_consultation.png` of the analyses of A1, A2, A3 and B1.

## 5. Exploratory results

### 5.1 B2: teams rather extraverted, anxious or agreeable

| Cell (mean of a trait) | Level, control | Difference of the gains |
|---|---|---|
| E 0.35 | −0.0370 [−0.0376 ; −0.0365] | +0.0053 [+0.0046 ; +0.0059] |
| E 0.65 | +0.0381 [+0.0375 ; +0.0386] | −0.0065 [−0.0071 ; −0.0059] |
| N 0.35 | +0.0384 [+0.0378 ; +0.0389] | −0.0058 [−0.0064 ; −0.0052] |
| N 0.65 | −0.0357 [−0.0362 ; −0.0351] | +0.0045 [+0.0039 ; +0.0051] |
| A 0.35 | 0 (identical runs) | −0.0161 [−0.0165 ; −0.0157] |
| A 0.65 | 0 (identical runs) | +0.0144 [+0.0141 ; +0.0148] |

Moving the mean of extraversion or neuroticism changes the level of participation markedly,
and the gain a little, in the opposite direction. Agreeableness changes only the gain
(construction).

### 5.2 Plan C: the gain related to the composition drawn

2 000 teams, all kept. Correlation of each descriptor with the paired gain of participation
(95 % interval from Fisher's transformation), and in parentheses with the level of the
control:

| Descriptor | With the gain | With the level |
|---|---|---|
| Mean agreeableness | +0.388 [+0.350 ; +0.424] | −0.007 |
| Mean psychological safety | −0.594 [−0.621 ; −0.565] | +0.896 |
| Mean extraversion | −0.174 [−0.217 ; −0.132] | +0.259 |
| Mean neuroticism | +0.138 [+0.095 ; +0.181] | −0.217 |
| Standard deviations of E, A and N | \|r\| ≤ 0.023 | \|r\| ≤ 0.025 |
| Distance of the most extreme member (E, A, N) | \|r\| ≤ 0.047 | \|r\| ≤ 0.053 |

Linear models of the gain (coefficient for one standard deviation of the descriptor between
teams, 95 % interval with HC3 standard errors):

| Term | M1 (R² = 0.558) | M2 (R² = 0.547) |
|---|---|---|
| Mean psychological safety | −0.0087 [−0.0092 ; −0.0083] | −0.0088 [−0.0092 ; −0.0083] |
| Mean agreeableness | +0.0056 [+0.0052 ; +0.0061] | +0.0057 [+0.0052 ; +0.0061] |
| Mean extraversion | −0.0024 [−0.0028 ; −0.0019] | −0.0024 [−0.0028 ; −0.0019] |
| Mean neuroticism | +0.0021 [+0.0016 ; +0.0025] | +0.0021 [+0.0017 ; +0.0026] |
| Sd of psychological safety | −0.0016 [−0.0020 ; −0.0011] | — |
| Sd of E, A and N | at most 0.0003 in absolute value, intervals around 0 | — |
| Most anxious member above the mean | — | −0.0001 [−0.0005 ; +0.0004] |
| Least extraverted member below the mean | — | −0.0001 [−0.0005 ; +0.0004] |

Inflation factors are at most 1.01. The coefficients of M1 and M2 were computed again
independently from `summary/agents.csv` and `run_values.csv` (relative difference at most
2 × 10⁻¹²). No figure yet for plan C (open point of ADR-0028).

### 5.3 Option O1: frame AI

The directions of the main contrasts are the same as in frame P: P1 −0.0042 [−0.0045 ;
−0.0039] (negligible); P2 +0.0009 [+0.0004 ; +0.0014]; P3 +0.0135 [+0.0129 ; +0.0140]
with extraverted colleagues and −0.0126 [−0.0131 ; −0.0120] with introverted ones (both
notable); P4 −0.0063 [−0.0076 ; −0.0050] (negligible). In this faster frame, with a
shared climate, the colleagues weigh a little more on the introverts.

### 5.4 Option O2: who gains most depends on the form of courage

Gain of the anxious member minus gain of the unchanged members, same team (A1, one anxious):

| Courage | Absolute | Log-odds |
|---|---|---|
| `climate` | −0.0063 [−0.0077 ; −0.0049] | +0.0014 [−0.0056 ; +0.0084] |
| `fear` | +0.0110 [+0.0098 ; +0.0122] | +0.0750 [+0.0691 ; +0.0810] |

This is the expectation set by construction: `climate` raises the log-odds of everyone
equally, `fear` helps in proportion to the fear. With `fear`, the gain of the team is
smaller (+0.035 against +0.063 in the neutral team) and grows a little with anxious
members (difference of the gains +0.0026 and +0.0054).

### 5.5 Exposure to the proxy (need N5)

Share of the consultations at which the alert was seen, GASP, cell minus reference:
+0.0223 (one anxious), +0.0439 (two anxious); +0.0660 (introverted colleagues), −0.0693
(extraverted colleagues); at most 0.0071 in absolute value for the spreads (A3, B1). The
share of the evaluations of the dog in WAITING moves the same way. Figures
`across_alert_exposure.png` and `across_waiting_share.png` show the values per cell; their
lower panel is empty (no difference with the control condition, which has no proxy).

### 5.6 Decline of participation

Read against the reference cell, start of two hours (ADR-0026). Control: +0.0032 (one
anxious), +0.0054 (two anxious), +0.0089 (introverted colleagues), −0.0126 (extraverted
colleagues); spreads within ±0.0035. The proxy changes none of these by more than 0.003.
Figures: `across_participation_decline.png`.

### 5.7 Mean social risk of the messages expressed (reported, not interpreted)

| File, cell | Control | GASP minus control (`climate`) | GASP minus control (`fear`) |
|---|---|---|---|
| A1 neutral / one anxious / two anxious | 0.4667 / 0.4593 / 0.4517 | +0.0080 / +0.0083 / +0.0085 | +0.0258 / +0.0283 / +0.0309 |
| A2 introverted / neutral / extraverted colleagues | 0.4587 / 0.4630 / 0.4685 | +0.0077 / +0.0078 / +0.0077 | +0.0317 / +0.0286 / +0.0250 |
| B2 reference / N 0.35 / N 0.65 | 0.4691 / 0.4960 / 0.4412 | +0.0073 / +0.0049 / +0.0096 | — |

## 6. Hypotheses

| Hypothesis | Verdict |
|---|---|
| H1a [construction]: the anxious member speaks less (0.05 to 0.08) | Compatible (−0.065) |
| H1b [emergent, main]: the unchanged members speak less, about ten times less than the anxious member; about double with two | Compatible in direction and dose; the size is about a twentieth, not a tenth |
| H1c: small interaction with the proxy (below 0.005), no direction | Compatible (+0.0009) |
| H2a [construction]: about 0.1 between E 0.2 and E 0.8 | Compatible (−0.110) |
| H2b [emergent, main]: introverts speak more with extraverted colleagues (+0.01 to +0.03), less with introverted ones | Compatible, at the low end (+0.010; −0.009) |
| H2c: the proxy does not help introverts most | Compatible on the absolute scale (−0.002); a small gap in their favour in log-odds (+0.03), not expected |
| H3a [construction, check]: spreading A changes nothing in the control condition | Compatible (identical runs) |
| H3b: small differences (below 0.01) for E and N | Compatible (at most 0.006) |
| H4: the proxy lowers the Gini a little, less when A is spread | Compatible (−11 % to −14 %; +0.0045 when A is split) |
| C: the gain grows with the mean agreeableness | Compatible (r = +0.388) |

No main contrast was undetermined: the extension of the seeds declared by the plan was not
needed.

## 7. Interpretation

What follows reads the results; claims marked "probable" are not measured by this study.

| Result | Set by construction or emergent |
|---|---|
| The gain is positive in every composition | Construction (members react to the sad dog by assumption; nothing in the model works against the proxy) |
| Agreeable teams gain more | Construction (agreeableness gives the sensitivity to the alert) |
| An anxious member speaks less; introverts speak less than extraverts | Construction (neuroticism gives the fear of isolation, extraversion the propensity to speak) |
| Who gains most depends on the form of courage (O2) | Construction |
| The proxy lowers the Gini | Mostly construction (equal rise in log-odds on a logistic function) |
| One member barely reaches the others | Emergent, governed by the rule of perception of the climate |
| The proxy acts more in quiet teams | Emergent, governed by the trigger of the dog and its threshold |
| Spread and extreme members do not matter | Emergent, under independent traits and linear links |

- **The climate dilutes the individual.** Each member perceives the share of the seven
  others who wrote recently; one silent member weighs a seventh of it, and the climate then
  changes slowly (inertia 16 h) and passes through a logistic function. In this model the
  spiral of silence is a matter of the team's average, not of contagion from one person. A
  perception in which a single silence stands out (the last message, a visible minority)
  could give another answer to Q1; this is the main limit of that answer. The dilution also
  depends on the size of the team: with 4 members, one silence weighs a third of what each
  member perceives.
- **The proxy targets quiet teams by itself.** With a trigger at a participation of 0.5,
  the dog is sad more often in teams that participate less: teams with an anxious member,
  introverted members or low psychological safety. Probable: this is why the unchanged
  members of A1 gain slightly more beside an anxious colleague, and why, in plan C and B2,
  what raises the level of the control lowers the gain. The property depends on the
  threshold, an assumption: it holds at 0.25 and 0.5, and almost disappears at 0.75.
- **The proxy narrows the gaps of speech** by raising everyone's log-odds by the same
  amount, which raises the speech of those who speak little more, relatively. It does not
  aim at them.
- **Psychological safety weighs more than personality** on the gain of a team drawn at
  random: about 1.5 times the mean agreeableness and more than 3 times the mean extraversion
  or neuroticism, for one standard deviation between teams. It is drawn in U[0, 1] as in
  the article, independently of the traits.
- **The limitation of the article, revisited.** When members react differently to the
  proxy according to their personality, the size of the gain changes from team to team,
  but not its direction: in this model, where members react to the dog by assumption, the
  gain stays positive in every composition, which is set by construction. Apart from
  agreeableness (construction), the differences between compositions are at most about a
  tenth of the gain. The robustness study adds that the size of the gain itself depends
  strongly on two weights without an empirical basis.

## 8. What the conclusions depend on

- **Strongly:** the rule of perception of the climate (individual memory of the others'
  participation, inertia 16 h), for Q1 and Q2; the trigger of the dog and its threshold,
  for the targeting of quiet teams; the form of courage, for who gains most (O2).
- **On two weights without an empirical basis** (robustness study): the weight of the
  climate and the weight of the courage set the size of the gain (from +0.028 to +0.154 in
  the neutral team of A1) and of the reduction of the Gini (from −6 % to −31 %); the pull
  of the colleagues on the introverts (Q2) goes from a twentieth to a fifth of the direct
  gap as the weight of the climate goes from 1 to 4. The answer to Q1, the targeting of
  quiet teams and the order between compositions hold over the range tested.
- **On the size of the team, for Q1** (study of size, threshold and safety): the effect of
  an anxious member on the others is −0.0070 with 4 members, −0.0032 with 8 and −0.0022 with
  12. It stays negligible with 4 members in frame P, but becomes notable (−0.0141) with a
  weight of the climate of 4. "One member hardly reaches the others" therefore does not
  extend to small teams without reservation.
- **On the links from traits to parameters:** linear, independent traits, values chosen by
  the plan (N 0.9, E 0.2 and 0.8), without empirical coefficients. The candidate references
  for these links are not yet checked by the researcher and are not cited here.
- **On what the model leaves out:** tasks and help requests (step 6.5; an anxious member
  who does not ask for help could cost the team more than their silence); distraction and
  pretext (step 6.6); habituation to the dog; consultations at the same time for everyone.
- **Not comparable with the article:** the gain of the proxy here (+0.06) is far from the
  +0.35 of the article.

## 9. Propositions for empirical study and the next simulations

Propositions the model makes, to be tested with real teams:

1. The silence of one anxious member spreads little to the others when members perceive
   the activity of the team as a whole.
2. A proxy triggered by low participation acts mostly in teams of low psychological safety,
   and helps them more.
3. A proxy that encourages everyone narrows the gaps of speech between members.

Simulations that the current version allows, for a next study with its own plan: the
threshold of the dog crossed with the compositions of A1 and A2 (does the targeting hold?);
the size of the team crossed with one anxious member (in a team of 4, one member weighs a
third of the climate: a direct test of the dilution); the perception of the climate crossed
with the compositions (a first test of the main limit of Q1); the distribution of
psychological safety crossed with the proxy.

## 10. Observations on the tools

- Steps 7d and 7e (ADR-0027, ADR-0028) let these contrasts be read on the runs of version
  0.1.0 without running them again; outputs say which settings were given after the runs.
- Every computation checked independently gave the same values: P1 from `members.csv`, M1
  and M2 from `summary/agents.csv`, the rows of version 0.1.0 in the later analyses.
- Rows without pair are numerous (half of `member_cell_differences.csv` in A1 and A2); the
  column `reason` (ADR-0028) says why, and a filter on an empty `reason` keeps the others.
- No figure yet for the groups of members, the paired differences between cells, or plan C
  (open points of ADR-0027 and ADR-0028).
- The bounds of the intervals can differ in their last digits from one computer to another;
  compare two analyses with a relative tolerance.

## 11. Running the study again and seeing the figures

The runs need version 0.1.0 or later (the model has not changed since); the analyses with
the settings of `analysis/` need step 7e (`4d35d37`) or later. From the root of the
repository, in a shell (the 76 000 runs took about 68 minutes on two processes;
`gasp-sim experiment` uses every processor but one):

    for f in examples/experiments/compositions/*.yaml; do uv run gasp-sim experiment "$f"; done
    for d in results/compositions_*; do uv run gasp-sim analyze "$d"; done
    for s in examples/experiments/compositions/analysis/*.yaml; do
      uv run gasp-sim analyze results/compositions_$(basename "$s" .yaml)-* --settings "$s"
    done

The second line gives the analyses as declared before the runs (P2, P5, checks); the third
the analyses with the settings given after the runs (P1, P3, P4, P6, exposure, plan C). The
figures are in `results/compositions_<experiment>-…/analysis-…/figures/`:

| Results | Figures |
|---|---|
| Participation and gain across cells (P2, P5) | `across_participation.png` |
| Inequality of speech (P6) | `across_speech_gini_per_consultation.png` |
| Decline of participation | `across_participation_decline.png` |
| Exposure to the proxy | `across_alert_exposure.png`, `across_waiting_share.png` |
| Participation over time, per cell | `curves_cNN.png` |
| Distribution of the gains, per cell | `distribution_cNN.png`, `differences_cNN.png` |
| Expression per type of message, per cell | `expression_rate_by_group_cNN.png`, `silence_share_by_group_cNN.png` |

The figures across cells show intervals that are not paired, wider than the paired
differences of the tables: read the tables, look at the figures. The runs are deterministic;
two analyses of the same runs on two computers agree to a relative tolerance of 1e-12.
