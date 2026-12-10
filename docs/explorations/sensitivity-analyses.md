# Sensitivity analyses

- **Date:** 2026-12-10 (step 7c2 of the roadmap: first set)
- **Experiment files:** `examples/experiments/sensitivity/` (33 files; see its README)
- **Related:** ADR-0017, ADR-0019, ADR-0021, ADR-0022 (the settings explored), ADR-0023,
  ADR-0024 and ADR-0025 (experiments, analysis, tools), model specification (ODD) §9

These are results of the model under its assumptions, not empirical findings. They say
how the conclusions of the model depend on settings that have no empirical basis yet
(marked [HYPOTHÈSE] in the model specification); they do not say which values are right.
Nothing was adjusted to come near the results of the article (decision T6), and no value
of the simulator was changed after these runs.

## 1. Protocol

### Frames

| Frame | Base | Speech model | Proxy |
|---|---|---|---|
| A | `examples/configs/article.yaml` | `single_type` (one type, risk 0) | participation trigger 0.5, courage `climate` 0.2 |
| AI | `frames/article_intentions_stationary.yaml` | `intentions` (six types and their risks) | the same |
| D | `frames/default_stationary.yaml` | `intentions` | silence trigger 0.5 h, courage `climate` 0.4 |

A and AI last 50 working hours, with the climate perceived by everyone and an inertia of
0.5 h; D lasts 10 days, with Big Five personalities, individual memory of the climate and
an inertia of 16 h. In AI and D members start from the stationary state of their
intentions (`initial_intentions: stationary`, ADR-0025); with an empty start the first
cycle has no speech and the decline of participation is negative by construction
(section 2.9).

### Design

- **E1, one setting at a time**, the others at the values of the frame: strength of the
  climate feedback, `fear_risk_weight`, profile of the social risks, rate and lifetime of
  the intentions, trigger of the dog (frame D), inertia of the climate, period of the
  consultations, intentions at the start.
- **E2, map of the decline** in the control condition: `climate_weight` ×
  `fear_risk_weight` (AI, D), `climate_weight` × inertia (A).
- **E3, map of the gain** of GASP: threshold of the dog × weight of courage (A, AI).
- **Benchmark of speech.** Rates, lifetimes, `fear_risk_weight` and the period change how
  often the average member speaks. Each is explored with the intercept of the frame
  unchanged (the total effect of the setting) and with the intercept that keeps the
  benchmark of 38 % of consultations with speech (its effect at an equal level of
  speech, ADR-0022). The intercepts were computed exactly from the stationary state of the
  intentions; at 0.1 intention per hour and per type the benchmark cannot be reached.
- **Pairing.** Seeds 1 to 100, the same in every condition and every cell (ADR-0023).
- **Measures** (ADR-0024, ADR-0025): mean participation per cycle; its decline (first
  cycle minus the last fifth of the run, positive when participation falls); paired gain
  of GASP over the control condition with its 95 % Student interval; mean social risk of
  the messages expressed and messages per member, for "riskier or just more?". No
  warm-up is excluded: the early decline is what is measured.

### Runs

49 000 runs, none failed; 37 minutes on two processes (frame A about 0.06 s per run and
process, AI 0.08 s, D 0.13 s), and about 8 minutes for the 33 analyses. They were preceded
by a pilot with seeds 1 to 20 (9 800 runs), declared beforehand as a check of the files
only: a range could change only for a technical reason, and none did. The pilot showed
no failure, readable windows at a period of 1 h, and that GASP has no effect at all when
`climate_weight` is 0 (section 2.1). Its numbers are not reported.

### The decline of participation is noisy

The decline compares one cycle with a fifth of the run. The participation of a single
cycle varies a lot from one team to the next (standard deviation of the decline about
0.17 per run), so the interval of a mean over 100 runs is about ±0.035 wide. With seeds 1
to 100 the cells without climate feedback, where the decline must be 0 on average, give
−0.007 (A), −0.047 (AI) and −0.034 (D); with seeds 1001 to 2000 (1 000 runs, outside the
explorations) the same cells of AI and D give −0.0005 [−0.011 ; +0.010] and −0.002
[−0.013 ; +0.009]. These seeds therefore start, by chance, with a quiet first cycle; since
every cell uses the same seeds, this offset is shared by all the cells of a frame. Two
consequences:

- the decline of one cell should be read against another cell of the same file, not
  against 0: differences between cells are paired and much more precise (section 2.1);
- a decline measured on more than one window would be less noisy (section 5).

## 2. Results of E1

Each table gives the participation of the control condition, its decline and the paired
gain of GASP, with 95 % intervals where they matter. Full tables are in `cells.csv` and
`paired_differences.csv` of each analysis.

### 2.1 Strength of the climate feedback (`climate_weight`)

| `climate_weight` | A: control | A: decline | A: gain | AI: control | AI: decline | AI: gain | D: control | D: decline | D: gain |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0.383 | −0.007 | 0 | 0.378 | −0.047 | 0 | 0.377 | −0.034 | 0 |
| 1 | 0.352 | +0.022 | +0.034 | 0.349 | −0.018 | +0.030 | 0.358 | −0.005 | +0.002 |
| 2 (frame) | 0.307 | +0.068 | +0.082 | 0.307 | +0.027 | +0.075 | 0.332 | +0.029 | +0.005 |
| 3 | 0.246 | +0.134 | +0.150 | 0.247 | +0.089 | +0.137 | 0.300 | +0.068 | +0.011 |
| 4 | 0.175 | +0.212 | +0.232 | 0.176 | +0.167 | +0.209 | 0.264 | +0.127 | +0.020 |

- This setting drives both the spiral and the effect of the dog. Without feedback there is
  no decline, and GASP has no effect at all: its courage `climate` acts on the climate
  with which members decide, which then no longer counts (by construction).
- **Decline against the cell without feedback** (paired across cells, seed by seed;
  computed for this report from `run_values.csv`, not by `gasp-sim analyze`): at the
  value of the frame (2), +0.075 [+0.067 ; +0.084] in A, +0.074 [+0.066 ; +0.082] in AI and
  +0.063 [+0.049 ; +0.077] in D; at 4, +0.218, +0.214 and +0.161. The decline caused by
  the feedback is thus of the same size in the three frames, once the shared offset of
  section 1 is removed.
- In frame D the gain stays small at every strength (at most +0.020): the dog, with its
  silence trigger, is rarely sad (section 2.6).

### 2.2 Weight of fear of isolation × social risk (`fear_risk_weight`)

Frame AI; three conditions: control, GASP with courage `climate`, GASP with courage `fear`.

| `fear_risk_weight` | Intercept unchanged: control | gain `climate` | gain `fear` | Benchmark kept: control | gain `climate` | gain `fear` | risk shift with `fear` |
|---|---|---|---|---|---|---|---|
| 0 | 0.467 | +0.044 | 0 | 0.303 | +0.077 | 0 | 0 |
| 1 | 0.383 | +0.062 | +0.019 | 0.305 | +0.074 | +0.020 | +0.013 |
| 2 (frame) | 0.307 | +0.075 | +0.040 | 0.307 | +0.075 | +0.040 | +0.027 |
| 3 | 0.245 | +0.079 | +0.057 | 0.309 | +0.072 | +0.054 | +0.039 |
| 4 | 0.201 | +0.073 | +0.063 | 0.308 | +0.070 | +0.066 | +0.049 |

("Risk shift": mean social risk of the messages expressed, GASP `fear` minus control,
benchmark kept.)

- With the intercept unchanged, the weight moves mostly the level of participation (0.467
  to 0.201), like a change of the intercept.
- With the benchmark kept, the level and the gain of the courage `climate` hardly change
  (+0.070 to +0.077); the gain of the courage `fear` grows with the weight (0 to +0.066),
  and so does the shift towards risky messages. This follows from the courage `fear`,
  which lowers the fear in the term fear × risk: it can only act as much as that term
  weighs.
- Frame D gives the same pattern at a smaller scale (benchmark kept: gain `climate`
  +0.004 to +0.005; gain `fear` 0 to +0.004).

### 2.3 Profile of the social risks ("riskier or just more?")

Four profiles with the same mean risk (0.55), which differ only by the spread between
types (README of the folder). Frame AI, intercept unchanged.

| Profile | Control | Gain `climate` | Messages per member, `climate` − control | Risk shift, `climate` | Gain `fear` | Messages, `fear` − control | Risk shift, `fear` |
|---|---|---|---|---|---|---|---|
| current | 0.307 | +0.075 | +10.8 | +0.008 | +0.040 | +5.8 | +0.027 |
| uniform | 0.298 | +0.077 | +11.1 | 0 | +0.045 | +6.3 | 0 |
| flatter | 0.301 | +0.075 | +10.8 | +0.003 | +0.043 | +6.1 | +0.009 |
| steeper | 0.312 | +0.073 | +10.6 | +0.012 | +0.037 | +5.4 | +0.039 |

- The gain in participation hardly depends on the profile (+0.073 to +0.077 with
  `climate`, +0.037 to +0.045 with `fear`).
- Whether GASP makes members say riskier things depends on the form of courage and on
  the spread of the risks: with `climate`, mostly more messages (+10.8 per member) and a
  small shift of risk (+0.008, +0.012 with the steeper profile); with `fear`, fewer extra
  messages (+5.8) and a larger shift (+0.027, +0.039 with the steeper profile). With equal
  risks, the shift is 0 by construction.
- The answer to "riskier or just more?" is therefore set by two modelling assumptions
  (the form of courage and the spread of the risks), not by the model alone. In frame D
  the effects are too small to read (gains +0.002 to +0.005).

### 2.4 Rate of the intentions

| Rate per hour | AI, intercept unchanged: control | gain | AI, benchmark kept: control | decline | gain |
|---|---|---|---|---|---|
| 0.1 | 0.068 | +0.026 | (not reachable) | | |
| 0.25 | 0.165 | +0.059 | 0.320 | +0.000 | +0.047 |
| 0.5 (frame) | 0.307 | +0.075 | 0.307 | +0.027 | +0.075 |
| 1.0 | 0.493 | +0.051 | 0.306 | +0.057 | +0.086 |

- With the intercept unchanged, the rate sets the level of participation (0.07 to 0.49);
  the gain is largest near the middle.
- With the benchmark kept, a higher rate gives a larger decline and a larger gain: with
  more to say and a lower intercept, members depend more on the climate to say it. In
  frame D the gain stays between +0.003 and +0.005 (benchmark kept) and decreases with the
  rate when the intercept is unchanged (+0.012 to +0.001).

### 2.5 Lifetime of the intentions

| Lifetime | AI, intercept unchanged: control | gain | AI, benchmark kept: control | gain |
|---|---|---|---|---|
| 0.5 h | 0.102 | +0.049 | 0.312 | +0.066 |
| 1 h | 0.190 | +0.076 | 0.308 | +0.071 |
| 2 h (frame) | 0.307 | +0.075 | 0.307 | +0.075 |
| 4 h | 0.385 | +0.060 | 0.305 | +0.073 |

With the benchmark kept, the lifetime matters little (+0.066 to +0.075). In frame D,
intercept unchanged, the gain decreases with the lifetime (+0.015 at 0.5 h to +0.002 at
4 h): with longer lifetimes, the channel is less often silent and the silence trigger
fires less.

### 2.6 Trigger of the dog (frame D)

| Trigger | Gain |
|---|---|
| silence 0.5 h (frame) | +0.005 [+0.004 ; +0.006] |
| silence 1 h | +0.000 |
| silence 2 h | +0.000 |
| participation 0.25 | +0.019 [+0.017 ; +0.021] |
| participation 0.5 | +0.062 [+0.059 ; +0.065] |
| participation 0.75 | +0.094 [+0.091 ; +0.098] |

A silence of one hour or more almost never happens in a team of eight; the dog then never
becomes sad and has no effect. The two readings of the article give very different
effects (ADR-0019), and the size of the effect in the default frame depends on this choice
more than on any other setting explored.

### 2.7 Inertia of the climate

- A and AI (0.25 to 4 h): almost no effect (gain +0.077 to +0.082 in A, +0.071 to +0.076 in
  AI; decline unchanged).
- D (4 to 64 h): with a longer inertia the climate follows the participation more slowly
  within 10 days: the control condition rises from 0.312 to 0.357, its decline falls from
  +0.038 to −0.004 and the gain from +0.006 to +0.003.

### 2.8 Period of the consultations (30 min against 1 h)

| Frame | 30 min: control | gain | 1 h, intercept unchanged: control | gain | 1 h, benchmark kept: control | gain |
|---|---|---|---|---|---|---|
| A | 0.307 | +0.082 | 0.307 | +0.081 | (same) | |
| AI | 0.307 | +0.075 | 0.370 | +0.075 | 0.310 | +0.084 |
| D | 0.332 | +0.005 | 0.387 | +0.003 | 0.335 | +0.005 |

With the windows that follow the rhythm, a period of one hour changes the results little;
with the intentions, it raises the level of speech unless the intercept is rebalanced.

### 2.9 Intentions at the start

| Frame | Start | Control | Decline | Gain |
|---|---|---|---|---|
| AI | empty | 0.299 | −0.313 | +0.075 |
| AI | stationary | 0.307 | +0.027 | +0.075 |
| D | empty | 0.326 | −0.312 | +0.005 |
| D | stationary | 0.332 | +0.029 | +0.005 |

The start changes the decline completely (an empty start makes the first cycle silent)
and the mean participation and the gain very little.

## 3. E2: maps of the decline in the control condition

- **A** (`climate_weight` × inertia 0.25 to 4 h): the decline grows with the strength of
  the feedback (about −0.01, +0.02, +0.07, +0.13 to +0.14 and +0.21 for 0 to 4) and hardly
  depends on the inertia.
- **AI** (`climate_weight` × `fear_risk_weight`, benchmark kept): the decline grows with
  the strength of the feedback (about −0.05 at 0, +0.02 to +0.03 at 2, +0.15 to +0.18 at
  4); a larger `fear_risk_weight` lowers it slightly at strong feedback (at 4: +0.177 at
  weight 0, +0.150 at weight 4). The gain of GASP follows the same pattern (+0.198 to
  +0.214 at strength 4).
- **D** (same axes): the same pattern, smaller (about −0.04 at 0, +0.12 to +0.14 at 4); the
  gain stays at most +0.022.

In the three frames the decline of the control condition grows steadily with the
strength of the climate feedback: against the cell without feedback, about +0.03 at 1,
+0.06 to +0.08 at 2 (the value of the frames) and +0.16 to +0.22 at 4 (section 2.1); the
other settings of the maps change it little. There is no threshold in these values: the
spiral is stronger or weaker, not present or absent.

## 4. E3: maps of the gain of GASP

| Threshold \ weight of courage | 0.1 | 0.2 | 0.4 | 0.6 | 0.8 | 1.0 |
|---|---|---|---|---|---|---|
| A, 0.25 | +0.014 | +0.026 | +0.048 | +0.070 | +0.083 | +0.083 |
| A, 0.5 | +0.045 | +0.082 | +0.137 | +0.175 | +0.180 | +0.180 |
| A, 0.75 | +0.063 | +0.129 | +0.229 | +0.258 | +0.259 | +0.259 |
| A, 1.0 | +0.067 | +0.144 | +0.269 | +0.297 | +0.298 | +0.298 |
| AI, 0.25 | +0.013 | +0.024 | +0.044 | +0.064 | +0.079 | +0.080 |
| AI, 0.5 | +0.040 | +0.075 | +0.125 | +0.159 | +0.164 | +0.164 |
| AI, 0.75 | +0.057 | +0.110 | +0.196 | +0.225 | +0.227 | +0.227 |
| AI, 1.0 | +0.060 | +0.119 | +0.221 | +0.252 | +0.254 | +0.254 |

- The gain grows with both settings and stops growing beyond a weight of about 0.6: the
  climate with which members decide is capped at 1 (`min(1, climate + weight ×
  sensitivity)`, ADR-0019), which is the likely reason; it was not measured separately.
- In the region explored, the gain stays below the +0.35 of the article: at most +0.298
  in A and +0.254 in AI, reached with a dog sad unless every member wrote in the last
  cycle and a courage that brings most members to the highest climate. These values are
  there to situate the map, not chosen.
- With the intentions (AI), the gain is a little smaller than in A for the same settings,
  and comes with a small shift towards risky messages (+0.034 at most).

## 5. Comparison with the article (decision T6)

Criteria fixed beforehand: (i) participation falls in the control condition; (ii) it is
higher with GASP, in paired runs; (iii) the difference is of the same order of magnitude
as in the article (+0.35).

| Frame | (i) decline | (ii) GASP above control | (iii) order of magnitude |
|---|---|---|---|
| A | present: +0.068 [+0.034 ; +0.103]; +0.075 against the cell without feedback | present: +0.082 | not reached: at most +0.298 (E3), +0.232 with `climate_weight` 4 |
| AI | present against the cell without feedback (+0.074 [+0.066 ; +0.082]); +0.027 [−0.008 ; +0.062] alone, within the noise of the measure | present: +0.075 | not reached: at most +0.254 (E3) |
| D | present against the cell without feedback (+0.063 [+0.049 ; +0.077]); +0.029 [−0.005 ; +0.064] alone | very small: +0.005 (silence trigger); +0.062 with the participation trigger at 0.5 | not reached |

Criterion (i) in frames AI and D is reached only when the decline is compared with the
cell without feedback; read alone, the decline of seeds 1 to 100 is not distinguishable
from 0 (section 1). Both readings are reported. Nothing was adjusted.

## 6. Summary: what the conclusions depend on

- **Strongly:** the strength of the climate feedback (`climate_weight`) sets both the
  spiral and the effect of the dog; the trigger and the weight of courage set the size of
  the effect; in the default frame, the silence trigger makes the effect almost vanish.
- **On the answer to "riskier or just more?":** the form of courage (`climate` or `fear`),
  the spread of the risks and `fear_risk_weight`.
- **On the level of participation, through the benchmark of speech:** rates, lifetimes,
  `fear_risk_weight` and the period; with the benchmark kept, their effect on the gain is
  moderate (rate) or small (lifetime, period).
- **Little:** the inertia of the climate (except over 10 days in frame D), the period of
  the consultations, the profile of the risks for the participation, the intentions at the
  start for the mean participation and the gain.

## 7. Observations on the tools

- **Base files and dotted paths.** A setting changed by the grid is merged into what a
  file or a preset wrote, not into the defaults of the simulator: with a base that only
  says `days: 10`, `expression.climate_weight` is refused (a block needs a `type`) and
  `message_types.question.social_risk` too (no type `question` written). This follows the
  rules of ADR-0018 and ADR-0021; the base of frame D names its components for this
  reason. A clearer message, or merging into the defaults, could be considered later.
- **Comparing cells.** The decline against a reference cell (section 2.1) had to be
  computed from `run_values.csv`; `gasp-sim analyze` compares conditions within a cell,
  not cells with each other.
- **The decline on one window** is noisy (section 1). `PeriodChange` already accepts more
  than one early window (`early_windows`); the GASP metric uses one.
- A long label of an axis can touch the edge of a figure (`e1/trigger_d`); the figure
  stays readable.

## 8. Open points (not decided)

- Measure the decline on more than the first cycle (for example the first two hours), and
  compare cells with a reference cell in the analysis.
- Whether the default of the simulator should become `initial_intentions: stationary`.
- A second form of courage that really differs from `climate` (ADR-0022), since the
  answer to "riskier or just more?" depends on it.
- Global methods (Latin hypercube, Sobol indices) after version 0.1.

## 9. Running them again

    for f in examples/experiments/sensitivity/e*/*.yaml; do uv run gasp-sim experiment "$f"; done
    for d in results/e*-*; do uv run gasp-sim analyze "$d"; done

The runs are deterministic: the same files give the same numbers, whatever the number of
processes.
