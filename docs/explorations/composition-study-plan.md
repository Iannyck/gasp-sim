# Plan of the study of compositions

- **Date:** 2026-12-13, written and validated **before any run**, and delivered for the
  repository before the runs started. The runs started the same day, with version 0.1.0,
  before this file was committed: the commit adds the plan as it was validated, without
  change after the runs. Results will be reported in a separate report, against this
  plan.
- **Status:** plan. The runs use version 0.1.0 (traits of the members recorded at the
  level `summary`, ADR-0026). Results obtained with a later model (tasks, step 6.5) are not
  mixed with these.
- **Experiment files:** `examples/experiments/compositions/` (see its README)
- **Related:** ADR-0020 (Big Five), ADR-0022 (fear of isolation), ADR-0023 to ADR-0026
  (experiments, analysis, sensitivity tools, members and reference cells), model
  specification (ODD) §5, §7.1, §7.3, §9, appendix A; report of the sensitivity analyses
  (`sensitivity-analyses.md`)

The article notes as a limitation that all its agents react to the proxy in the same way.
This study asks how the effect of the proxy GASP depends on the composition of the team in
terms of personality. Its results will be results of the model under its assumptions, not
empirical findings; no result "validates" or "confirms" anything.

## 1. What is set by construction, and what emerges

Each trait acts through one link, a modelling assumption (ODD 7.1): agreeableness (A)
gives the sensitivity to the alert of the dog, extraversion (E) the propensity to speak
(and the sensitivity to the reward, off here), neuroticism (N) the fear of isolation,
which lowers the expression of a message in proportion to its social risk. A result that
only restates one of these links ("agreeable teams gain more") is set by construction.

The teams written by hand (plan A) change **only some members** from one cell to the next.
The other members, the **unchanged members**, are the same people in every cell: same
profile, and, the seeds being paired, the same psychological safety, initial impression
and random draws (with personality `listed`, no draw depends on the traits). Any difference
in their speech or gain between cells goes through the channel (the climate they perceive,
their exposure to the dog): it emerges from the model. Differences of the changed members
mix both. The main contrasts bear on the unchanged members.

## 2. Questions

| Question | Status | Files |
|---|---|---|
| Q1. Does a very anxious member silence the team through the climate, or do the others carry them? Does the proxy change this? | main | A1 |
| Q2. Do extraverts draw introverts into speaking? Does the proxy help introverts most? | main | A2 |
| Q3. At an equal mean, does the spread of a trait change the level or the gain? | main | B1, and A3 (teams written by hand) |
| Q4. Does the proxy reduce the inequality of speech, depending on the composition? | secondary (a measure read in A and B) | A, B |
| Natural variety of teams | exploratory | C |
| Teams rather extraverted, anxious or agreeable | exploratory, with a check of construction on A | B2 |
| "Riskier or just more?" by composition | **set aside**: the answer is set by the form of courage and the spread of the risks (sensitivity analyses, section 2.3), and a second form of courage is still open (ODD 7.3). The mean social risk of the messages is reported, not interpreted. | — |

## 3. Frames

**Frame P** (`frames/frame_p.yaml`), the same for plans A, B and C: the defaults of the
simulator (speech model `intentions`, individual memory of the climate, inertia 16 h,
10 days, Big Five with beta distributions of mean 0.5 and standard deviation 0.15), with
two changes:

| Setting | Value | Reason |
|---|---|---|
| Intentions at the start | `stationary` | with an empty start, the decline of participation is negative by construction (ADR-0025) |
| Trigger of the dog | `participation`, threshold 0.5 | with the silence trigger the gain is +0.005 in this frame, too small to compare compositions; +0.062 with this trigger (sensitivity analyses, section 2.6) |
| Courage | `climate`, 0.4 (default) | for a member of agreeableness 0.5, the courage of the article (0.2 of climate) |
| Reinforcement | off (default) | extraversion acts only through the propensity to speak |

Why this frame: neuroticism acts only on messages with a social risk, so the speech model
must have typed messages; with the individual memory, each member perceives the others
(themselves excluded), which is how one member's speech reaches the others.

Not known before the runs: the share of time the dog is sad in this frame. If it is close
to 1, the composition cannot change the exposure to the dog (by construction). It is
reported for every cell; the threshold is not changed after the runs.

**Frame AI** (`frames/frame_ai.yaml`; option O1, exploratory): the setting of the article
with the speech model `intentions` (frame AI of the sensitivity analyses), with
personalities and a courage of 0.4. Plans A1 and A2 are run in it too, to see whether the
direction of their main contrasts holds with a climate shared by everyone that changes
within a few cycles.

## 4. Compositions

Teams of eight. In plan A every trait not named is 0.5. The values (0.9, 0.2, 0.8, spreads
and means) are choices of this plan, not empirical values.

| File | Cells | Unchanged members |
|---|---|---|
| A1 `a1_anxious_member` | neutral (reference); one anxious (member 0: N 0.9); two anxious (members 0 and 1: N 0.9) | 2 to 7 |
| A2 `a2_introverts_colleagues` | members 0 to 3 at E 0.2 in every cell; members 4 to 7 at E 0.2, 0.5 (reference) or 0.8 | 0 to 3 |
| A3 `a3_spread_hand_made` | neutral (reference); one trait split, members 0 to 3 at 0.2 and 4 to 7 at 0.8 (mean 0.5): E, N or A | — |
| B1 `b1_spread` | reference (frame); the spread of one trait at mean 0.5: none (`constant`) or wide (sd 0.25), for E, N and A | — |
| B2 `b2_means` (exploratory) | reference; the mean of one trait at 0.35 or 0.65 (sd 0.15), for E, N and A | — |
| C `c_random_teams` (exploratory) | teams drawn with the distributions of the frame | — |

Conditions: control (no proxy) and GASP in every file; in A1 and A2 also GASP with the
courage `fear` (weight 0.8; option O2, exploratory), since who gains most depends on the
form of courage (`fear` lowers the fear in proportion to it).

## 5. Hypotheses

Written before any run. The sizes are rough expectations computed by hand from the
formulas of ODD 7.3, not results.

- **H1a [construction].** The anxious member speaks less than at N 0.5 (about 0.05 to 0.08
  of speech per consultation) and says less risky things, in both conditions.
- **H1b [emergent, main].** The unchanged members of A1 speak less in the cell "one
  anxious" than in the neutral cell, about ten times less than the anxious member
  (around −0.005), since one silence among seven colleagues observed is diluted: in this
  model, one anxious member does not silence the team; about twice as much with two.
- **H1c.** The interaction with the proxy is small (below 0.005 of participation); no
  direction is expected.
- **H2a [construction].** Within a cell, about 0.1 of speech per consultation between
  members at E 0.2 and at E 0.8.
- **H2b [emergent, main].** The unchanged introverts of A2 speak more with extraverted
  colleagues than with neutral ones (about +0.01 to +0.03), less with introverted ones. The
  direction nearly follows from the structure of the feedback loop; the information is the
  size, compared with H2a.
- **H2c.** The proxy does not help introverts most. By construction, at equal
  agreeableness the courage adds the same log-odds for everyone, so the absolute gain is
  equal or smaller for members who speak less; a gap in the other direction would be
  emergent. Caveat: speech per consultation is not a single logistic decision (several
  intentions can wait).
- **H3a [construction, check].** In the control condition, spreading agreeableness changes
  nothing, run by run (agreeableness acts only on the reaction to the alert).
- **H3b.** For E and N, at an equal mean, the differences of level and gain stay small
  (below 0.01), and come mostly from the curvature of the logistic function rather than
  from the feedback loop; no direction is expected.
- **H4.** In teams homogeneous in A, the proxy lowers the Gini coefficient of speech per
  consultation slightly: the same rise in log-odds raises the speech of members who speak
  little more, relatively. When A is spread, this may weaken, since agreeable members gain
  more (construction). Low confidence.
- **C.** Check of construction: the gain grows with the mean agreeableness of the team (as
  found at step 6.3). Exploratory, without hypothesis: once A is accounted for, is the gain
  related to the mean or maximum of N, or to the spread of E?

## 6. Main contrasts

| No. | Contrast | Measure | Given by `gasp-sim analyze` |
|---|---|---|---|
| P1 | Q1: members 2 to 7, "one anxious" minus neutral, control condition | speech per consultation | not yet (need N1) |
| P2 | Q1: difference of the gains, "one anxious" against neutral | participation | yes (`cell_differences.csv`) |
| P3 | Q2: members 0 to 3, extraverted (and introverted) colleagues minus neutral ones, level in the control condition and difference of the gains | speech per consultation | not yet (need N1) |
| P4 | Q2: with extraverted colleagues, gain of the introverts minus gain of the extraverts | speech per consultation | not yet (need N2) |
| P5 | Q3: spread cells against the reference, level and gain | participation | yes |
| P6 | Q4: Gini, GASP minus control, per cell; then between cells | Gini of speech per consultation | per cell yes; between cells not yet (need N3) |

Everything else is exploratory and reported as such: the cell "two anxious", the spread of
A, B2, C, the measures per message type (both scales), the decline of participation (read
against the reference cell), options O1 and O2. No correction for multiple comparisons
(ADR-0024), hence the short list above.

Tools needed to read the main contrasts (planned separately; none is needed to run):
N1, members compared between a cell and the reference cell, for members whose traits are
identical, averaged over a group of members within each run before the interval over the
repetitions (members of a run are not independent); N2, the gain of one group of members
minus that of another within a cell; N3, a choice of the metrics of `cell_differences.csv`
(Gini, speech per consultation, messages, mean risk); N4, the gain related to the
composition drawn (plan C).

## 7. Criteria of reading

- **Threshold of practical importance δ = 0.01** on proportions (participation, speech per
  consultation): about a sixth of the gain of the proxy in frame P, or one more consultation
  with speech every 100 consultations. A modelling choice.
- **Three categories**, from the 95 % interval: negligible in this model (the interval lies
  within ±δ); notable (the interval lies beyond δ, on one side); undetermined at this
  precision (otherwise). The size of a difference is read first (appendix A, pitfall 20);
  a direction is "compatible with" or "contrary to" a hypothesis.
- **One extension, declared now:** a main contrast that is undetermined gets 1 000 more
  seeds (11001 to 12000), for its file only; nothing else is added after the runs.
- **Checks declared now:** K1, H3a gives a difference of exactly 0 (A3 and B1, control);
  K2, the reference cells of B1 and B2 give exactly the runs of C for seeds 10001 to 11000;
  K3, the cells of A in B2, and plan C, show the gain growing with agreeableness. If a check
  fails, nothing is read before its cause is found.

## 8. Seeds and runs

- **Seeds 10001 to 11000** (plan C: 10001 to 12000), paired across conditions and cells.
  They do not overlap seeds 1 to 100, whose results informed the hypotheses.
- **Pilot** with seeds 1 to 20, a check of the files only, as for the sensitivity analyses:
  a file may change only for a technical reason; its numbers are not reported.
- **Runs:** A1 9 000, A2 9 000, A3 8 000, B1 14 000, B2 14 000, C 4 000 (frame P, about
  0.13 s per run and process), and option O1 18 000 (frame AI, about 0.08 s): 76 000 runs,
  about 2.5 hours of one process.
