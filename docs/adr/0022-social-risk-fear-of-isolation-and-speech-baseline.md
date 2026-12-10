# ADR-0022: Social risk, fear of isolation and the speech baseline

- **Status:** Accepted; amended by ADR-0025 (intentions may start in their stationary
  state, `initial_intentions: stationary`; the default start stays empty)
- **Date:** 2026-12-08
- **Refines:** ADR-0004 (the methodological guardrail is decided; form of the term fear of
  isolation × social risk)
- **Amends:** ADR-0017 (the benchmark of 38 % is per consultation; default intercept),
  ADR-0019 (courage `fear`; new method of the `Courage` protocol), ADR-0020 (neuroticism is
  drawn, the fear of isolation comes from it; neuroticism is required in `listed`),
  ADR-0021 (social risk of each message type; intercept set by each speech model; new
  outputs)
- **Related:** ADR-0002 and ADR-0010 (random streams), ADR-0014 and ADR-0018 (presets and
  their merge), ADR-0015 (outputs), ODD 2.1, 7.1, 7.3 and 7.5, decision T6

## Context

Step 6.4a (ADR-0021) separated what members have to say (intentions of six types) from
what they dare to say (expression). It left a known state: with the default speech model
`intentions`, participation does not decline in the control condition and the proxy has
almost no effect. The intercept of the probability of speaking, −0.5, had been calibrated
for one decision per consultation (ADR-0017); with several types, and intentions that
wait, a member speaks far more often than the benchmark it was meant to give.

ADR-0017 also noted that the intercept stood, until this step, for the term "fear of
isolation × social risk", which makes the cost of speaking explicit. The spiral of silence
rests on the fear of isolation [theory]; the article names perceived isolation and
psychological safety as what moves the probability of speaking [article], without
publishing its formula. ADR-0004 recommended a guardrail without deciding it: the proxy
should act on the member (climate or fear), never on a message type, so that the answer
to "riskier or just more?" is not built into the model.

## Decision

### Social risk of message types

1. **Each message type has a social risk**, from 0 to 1 (`social_risk` in
   `message_types`, 0 by default): how much expressing it exposes the member to being
   judged. It is a **fixed property of the type** [modelling assumption]; a risk that
   depends on the content, the audience or the moment is left for later.
2. **Values** [modelling assumptions]: `help_request` 1.0, `disagreement` 1.0, `question`
   0.6, `help_response` 0.3, `status_update` 0.3, `socio_emotional` 0.1; `generic` (the
   article's single type) 0. The *order* (asking for help and disagreeing are the most
   exposed) rests on the literature on psychological safety, help seeking and employee
   voice; candidate references were found and are to be checked by the researcher before
   being cited. The *values* and the gaps between them have no empirical basis; they are
   to be explored (step 7).

### Neuroticism and fear of isolation

3. **Neuroticism (N) is drawn** by `big_five`, from the fifth of the five seeds of the
   `personality` stream (order O, C, E, A, N), through a slot `traits.neuroticism` (beta of
   mean 0.5 and standard deviation 0.15 by default). Extraversion and agreeableness keep
   exactly the draws of step 6.3.
4. **The fear of isolation comes from N** [modelling assumption]: `fear_of_isolation` is a
   range (`low`, `high`, the identity by default) of N, like the other parameters of
   ADR-0020. `fixed` gives a fear of 0.5 (`fear_of_isolation`); in `listed`, every profile
   gives `neuroticism`. `Traits.fear_of_isolation` is 0.5 by default.

### The probability of expressing a message

5. **The term** [modelling assumption]: the log-odds of the `logistic` probability get the
   term `− fear_risk_weight × fear × risk`, with `fear_risk_weight` 2 by default: for the
   most fearful member, a message of risk 1 has odds `e^−2` (about 0.14) times those of a
   message of risk 0; for the average member (fear 0.5), its log-odds are lower by 1. The
   `linear` probability gets the same term, with a weight of 0 by default (earlier files
   keep their meaning). A message of risk 0 is not affected: with the single type
   `generic`, the article's model is unchanged.
6. **One probability per type.** The probability of expressing an intention is computed
   for the risk of its type. The *probability of speaking*, given to the policies and
   recorded in `consultations.probability`, is the one of a message of risk 0. With
   `gate_then_choose`, the gate uses it (deciding to speak does not depend on what one has
   to say, ADR-0004 option B), and the choice among pending intentions is proportional to
   their own probabilities: the less risky ones are chosen more often. `SpeakerView` gains
   `fear_of_isolation` (0.5 by default) and `social_risk` (0 by default).

### The speech baseline

7. **Benchmark** (reformulates ADR-0017): a member of average safety, propensity and fear
   (0.5 each), in a neutral climate, speaks at about 38 % of their *consultations*
   (`1 / (1 + e^0.5)`, about 37.75 %), whatever the speech model. How often a member speaks
   depends on how many types they can express and how often they have something to say,
   so each speech model sets its own intercept:

   | Speech model | `intercept` | Share of consultations with speech (exact) |
   |---|---|---|
   | `single_type` | −0.5 | 37.75 % |
   | `two_stage` | −0.5 | 37.75 % (the gate has no risk) |
   | `independent_types` | −2.0 | 37.84 % |
   | `intentions` | −1.27 | 37.83 % (stationary state of the intentions) |

   For `intentions`, the share is computed on the stationary state of the intentions of
   one type (a new one appears with probability `1 − e^(−rate × period)` and replaces a
   pending one; a pending one is expressed or waits until its lifetime is over), types
   being independent. A test recomputes the four shares, in pure Python, from the settings
   of each preset, and checks them within half a percentage point. The default intercept
   is −1.27, the one of the default speech model.
8. **Speech presets set the expression probability**: `expression: {type: logistic,
   intercept: …}`, the other weights being those of the setting or the defaults. Given
   after a preset that chooses `linear`, a speech preset brings back `logistic`; the
   documentation says to give the speech model first. The `type` is needed: a block without
   `type` is refused when no earlier preset gives one (ADR-0018).
9. **Ruled out: an intercept computed at load time** (`intercept: auto`): the value of a
   run would come from a numerical solver hidden from the researcher, and would change
   with every setting.

### The proxy acts on the member, not on a type

10. **Guardrail [decided]** (refines ADR-0004): no reaction to the proxy targets a message
    type. Reactions act on the member (their decision climate, their log-odds or their
    fear); the type acts only through its social risk.
11. **New courage `fear`** (amends ADR-0019): when the alert is seen, the member decides
    with the fear `fear × max(0, 1 − weight × proxy_sensitivity)`, weight 0.8 by default.
    It helps most with risky messages and not at all with messages of risk 0. It is not
    the default: `climate` stays the default courage.
12. **The `Courage` protocol gains `fear_of_isolation(fear, *, alert, sensitivity)`**:
    `climate` and `log_odds` return the fear unchanged. This changes the public API before
    version 1.0: a courage written by an extension must add this method.
13. Reinforcement is unchanged.

### Presets and examples

14. `article` sets `intercept: -0.5`, `fear_risk_weight: 2.0` and a `fixed` fear of 0.5
    explicitly; its single type has risk 0. `article`, `article_control` and
    `article_big_five` give the same values as before in every former column.
    `article_intentions` changes (intercept −1.27 and risks); `article_two_stage` keeps the
    same participation (the gate has no risk), but other types are chosen.
15. `default.yaml` shows the risks, `fear_risk_weight`, neuroticism and its range, and the
    courage `fear` as a commented option.

### Outputs

16. New columns, added after the former ones so that these keep their place:
    - `agents`: `neuroticism` (empty without profile), `fear_of_isolation`;
    - `windows` and `run`: `mean_neuroticism`;
    - `message_types` and summary `types`: `social_risk`;
    - `consultations`: `decision_fear` (the fear with which the member decided);
      `probability` is now the probability of a message of risk 0;
    - `intentions`: `alert_decisions`, `expressed_with_alert`;
    - summary `types`: `decisions` (occasions to express the type), `decisions_with_alert`,
      `expressed_with_alert`, `expressed_without_alert`.
17. **The columns about the alert are descriptive.** The alert comes when the climate is
    already low; the rate of expression with alert is lower than without it, even with
    courage. Their descriptions say so (also for the former `speech_with_alert`): the
    effect of the proxy is measured against the paired control condition.

### Implementation notes

18. The risk term comes last in the sum of the log-odds: with a risk of 0, it subtracts
    0.0, which leaves the former probability identical to the last bit.
19. The probabilities are computed once per distinct risk at a consultation. The risks
    change no draw: the number of draws depends only on the policy and the number of types.
20. A risk out of [0, 1] is refused by the configuration and by `check_types`; a fear out
    of [0, 1], after personality or courage, by the model.

## Exploration (before freezing the values)

Paired runs, seeds 1 to 100, without and with the proxy; courage forms at equivalent
weights (`article`: `climate` 0.2, `log_odds` 0.4, `fear` 0.4; default setting: 0.4, 0.8,
0.8). These are results of this model under its assumptions, not empirical findings.
Nothing was adjusted.

- **`climate` and `log_odds` give identical results**: with the logistic probability and
  these weights they are the same mechanism, except when the decision climate reaches 1.
  They are shown together.
- **Setting of the article**, mean participation and paired gain (95 % interval):

  | Speech model | Control | GASP, `climate` | GASP, `fear` |
  |---|---|---|---|
  | `single_type` | 0.307 | 0.390, +0.082 [+0.079, +0.086] | 0.307, 0 |
  | `two_stage` | 0.309 | 0.390, +0.082 [+0.078, +0.085] | 0.309, 0 |
  | `independent_types` | 0.308 | 0.408, +0.100 [+0.096, +0.105] | 0.358, +0.051 [+0.048, +0.054] |
  | `intentions` | 0.299 | 0.374, +0.075 [+0.072, +0.078] | 0.339, +0.040 [+0.038, +0.042] |

  The gain is positive for every seed wherever it is not 0. In log-odds: +0.38, +0.38,
  +0.47 and +0.35 with `climate`; +0.25 and +0.19 with `fear`. The four speech models now
  start from the same level of the control condition (in step 6.4a: 0.986 for
  `independent_types`, 0.634 for `intentions`). The courage `fear` does nothing with
  `single_type` (risk 0) nor, on participation, with `two_stage` (the gate has no risk):
  there it changes *what* members say, not *whether* they speak.
- **Default setting** (Big Five, individual memory, silence trigger, 10 days): control
  0.326 to 0.340; gains +0.004 to +0.005 with `climate` (83 % to 96 % of the seeds), +0.002
  or 0 with `fear`. The dog is rarely sad with the silence trigger: members see the alert
  at 4 % to 5 % of their consultations (63 % in the setting of the article, with
  `intentions`), as ADR-0019 had found (+0.004). In step 6.4a the gain of `intentions` was
  +0.0002.
- **Effect by type** (setting of the article, `intentions`, GASP minus control, rate of
  expression per occasion):

  | Type (risk) | `climate`: absolute; log-odds | `fear`: absolute; log-odds |
  |---|---|---|
  | `disagreement` (1.0) | +0.029; +0.37 | +0.026; +0.33 |
  | `help_request` (1.0) | +0.029; +0.36 | +0.025; +0.33 |
  | `question` (0.6) | +0.039; +0.37 | +0.023; +0.23 |
  | `help_response` (0.3) | +0.048; +0.37 | +0.018; +0.15 |
  | `status_update` (0.3) | +0.047; +0.36 | +0.018; +0.15 |
  | `socio_emotional` (0.1) | +0.054; +0.37 | +0.013; +0.10 |

  The scale changes the reading: in absolute terms `climate` seems to help the less risky
  types most, in log-odds it helps every type alike; `fear` helps the risky types most on
  both scales. Share of the messages of risk 1 (`help_request`, `disagreement`): 0.234 in
  the control condition, 0.242 with `climate`, 0.264 with `fear` (`two_stage`: 0.229,
  0.237, 0.260). Share of silence (intentions expired or replaced): 0.724, 0.641, 0.680.
- **With and without alert**: within a run, the rate of expression is *lower* at
  consultations with alert, even with courage, since the alert comes when the climate is
  low (point 17).
- **Not explored:** other values of the risks and of `fear_risk_weight`.

**Comparison with the article (relational alignment, decision T6):**

1. *Decline in the control condition.* Setting of the article: present with
   `single_type`, `two_stage` and `independent_types` (from 0.38 at the first cycle to
   about 0.30 within a few cycles, as in ADR-0019). With `intentions` it is not visible:
   at the first consultation nobody has anything to say yet (the time since the start of
   the run is 0, ADR-0021), so participation rises from 0 to about 0.30 at the sixth cycle,
   then stays at the level of the other models (about 0.31). Default setting: present and
   progressive for the four models (about 0.36 to 0.38 between cycles 6 and 20, about 0.31
   in the last fifth of the run).
2. *GASP above the paired control condition:* present, except with the courage `fear` for
   `single_type` and `two_stage` (by construction); very small in the default setting.
3. *Order of magnitude of the difference:* not reached. The article reports +0.35; this
   re-implementation gives +0.04 to +0.10 in the setting of the article.

**Decision:** the values of points 2, 5, 7 and 11 are kept, without adjustment.

## Alternatives considered

- **A risk that depends on the opinion, the content or the audience:** closer to the
  theory, but needs opinions or recipients that the model does not have yet.
- **A fear of isolation as a trait of its own, not from neuroticism:** one more
  distribution without a link to the personality model; the range keeps the link
  replaceable.
- **One intercept for every speech model:** the same number would not mean the same
  baseline; in step 6.4a it gave 0.986 for `independent_types`.
- **An intercept computed at load time (`auto`):** see point 9.
- **The gate of `gate_then_choose` with the risk:** whether to speak would depend on the
  typology and the risks, which option B was meant to avoid.
- **A reaction per type** (the proxy raising the risky types): the answer to "riskier or
  just more?" would be built in (point 10).
- **The courage `fear` as the default:** it does nothing in the article's speech model, so
  the `article` preset would have needed another courage than the default.
- **Speech presets without `type`, with the loader completing it:** changes the rules of
  configuration of ADR-0018 for one case.

## Consequences

- The cost of speaking is explicit, per type and per member; the question "riskier or just
  more?" can be studied, since the proxy acts on the member and the type only through its
  risk.
- The four speech models give the same baseline and can be compared on the effect of the
  proxy. Files without preset change results (intercept, risks, neuroticism); files with
  the `article` preset do not (new columns only).
- Researchers switch the risk off with `fear_risk_weight: 0`, or a type's risk with
  `social_risk: 0`. Extension developers get the fear and the risk in `SpeakerView`, and
  must add `fear_of_isolation` to their courage.

## Open points

- The values of the risks and of `fear_risk_weight`: sensitivity analysis (step 7).
- A risk that depends on the context (help seeking depends on the situation, not only on
  the type).
- Intentions start empty: no one has anything to say at the first consultation, which hides
  the early decline with `intentions`. A start from the stationary state is possible later.
- `climate` and `log_odds` coincide with the logistic probability at equivalent weights; a
  second functional form that really differs is still to be found (ODD 7.3).
- Candidate references on neuroticism and the fear of isolation, and on the order of the
  risks, are to be checked by the researcher before being cited.

## Revisit when

- a checked source gives the relative risk of message types; or
- the analyses of step 7 show that conclusions depend on the risks or on
  `fear_risk_weight`; or
- the model gets opinions or recipients (risk depending on the context).
