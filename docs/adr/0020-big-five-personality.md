# ADR-0020: Big Five personality and the parameters that come from it

- **Status:** Accepted; amended by ADR-0022 (neuroticism is drawn and gives the fear of
  isolation; `listed` profiles give `neuroticism`)
- **Date:** 2026-12-07
- **Amends:** ADR-0018 (components inside the sections of the parameters of a component),
  ADR-0019 (default weight of the courage)
- **Related:** ADR-0002 and ADR-0010 (random streams), ADR-0017 (probability of speaking),
  ADR-0019 (proxy and reactions), ODD 2.1, 5 and 7.1, step 6 decision D5

## Context

The article notes as a limitation that all its agents react to the proxy in the same way
[article]. The project answers with a personality model in two levels (ODD 2.1, 7.1): a
Big Five profile as input, translated by a replaceable component into the mechanical
parameters of the model. Step 6.2 introduced the `personality_mapper` extension point with
a single component, `fixed`, giving every member the same sensitivities to the proxy.
Step 6.3 gives members different profiles. The article says nothing about personality:
everything below is a modelling assumption or a decision of this project.

A parameter appears only at the step where it has an effect (decision D5). In step 6.3 the
parameters with an effect are the two sensitivities to the proxy (ADR-0019) and a
propensity to speak, which enters the probability of speaking.

## Decision

### Profiles

1. **Three components of `personality_mapper`:** `fixed` (no profile, the same values for
   every member; the `article` preset), `big_five` (a profile drawn for each member; the
   default) and `listed` (the profile of each member given in the file, for studying
   precise compositions of teams).
2. **Traits in [0, 1], drawn independently,** each from a distribution of the
   `distribution` extension point (`beta`, `uniform`, `constant`), in a table with fixed
   keys (`traits:`). The default is a beta distribution of mean 0.5 and standard deviation
   0.15: most profiles near the middle, extreme ones rare. The value 0.15 is a reference
   point (a moderate spread), not an empirical value. The uniform distribution is one
   setting away.
3. **Only the traits that have an effect appear:** extraversion (E) and agreeableness (A)
   in step 6.3; neuroticism comes in step 6.4, conscientiousness in step 6.5; openness has
   no planned use.
4. **Draws that never shift.** The `personality` stream of a member gives one seed per
   trait of the Big Five, always five, in a fixed order (openness, conscientiousness,
   extraversion, agreeableness, neuroticism); each trait is drawn from its own generator,
   using the pinned bit generator (ADR-0010). Changing the distribution of one trait, or
   adding a trait in a later step, never changes the draws of the others.
5. **`listed`** takes one profile per member, in the order of the members. A list that
   does not give exactly one profile per member is a configuration error, reported by
   `gasp-sim validate`.

### Parameters

6. **Links** [modelling assumptions]:
   - `proxy_sensitivity` from agreeableness: the sad dog uses "puppy eyes" and the baby
     schema "to trigger an empathy-driven response" [article], and agreeableness is the
     trait of empathy and concern for others;
   - `speak_propensity` from extraversion: extraverts speak up more readily. Without this
     parameter personality would act only through the proxy, and the control condition
     would be the same whatever the composition of the team;
   - `reward_sensitivity` from extraversion, which a part of the literature in personality
     psychology links to the sensitivity to rewards. This is the least certain link, and
     it adds up with the previous one on the same members.
7. **Form:** each parameter is a linear function of its trait,
   `low + (high - low) × trait`, with `low` ≤ `high` in [0, 1]; the identity by default
   (`low` 0, `high` 1). A range with `low` > `high` is refused: it would contradict the
   direction of the links. Other links (weighted combinations of traits, other traits)
   would be other components.
8. **Propensity in the probability of speaking:** a fourth term of the logistic, on the
   same scale and centred like the others:
   `logit P = intercept + safety_weight (safety − 0.5) + climate_weight (climate − 0.5)
   + propensity_weight (propensity − 0.5)`. A member of neutral propensity (0.5) is
   neither pushed nor held back; `exp(propensity_weight)` is the odds ratio between the
   most and the least inclined to speak. Still one draw per consultation (`r ≤ P`,
   equation 1 of the article). `propensity_weight` is 1 (odds ratio about 2.7, against
   7.4 for safety): the article names safety and the climate as the factors of speaking,
   not personality, so personality modulates the decision without dominating it.
   The `linear` probability gets `propensity_weight` too, 0 by default, so that earlier
   files stay valid although its other parameters have no default.
9. **`fixed`** gets `speak_propensity`, 0.5 (neutral) by default: the `article` preset and
   every configuration without profile give exactly the same results as before.

### Presets, defaults and outputs

10. **`article` keeps `fixed`** (the agents of the article have no personality). Its
    results do not change.
11. **The default personality is `big_five`:** a file without preset describes the model
    of this project. The results of such files change.
12. **Default courage weight 0.4** (amends ADR-0019; `log_odds` 0.8 to stay equivalent).
    With the Big Five the average member has a sensitivity to the alert of about 0.5, so
    the reference point validated in step 6.2 (the alert brings the *average* member back
    to about the neutral climate) needs a weight of 0.4. The `article` preset keeps its
    explicit 0.2 with sensitivities of 1.
13. **New example** `examples/configs/article_big_five.yaml`: the `article` preset with
    `personality: big_five` (and so the courage weight of 0.2 of the preset). Add
    `proxy: none` for its control condition.
14. **Outputs:** table `agents`: `extraversion`, `agreeableness` (empty with `fixed`),
    `speak_propensity`; summaries `windows` and `run`: `mean_extraversion`,
    `mean_agreeableness` (the composition of the team, empty with `fixed`). Results by
    profile are computed by joining `agent_run` and `agents`.
15. **Reference runs:** `article_big_five.yaml` (seed 42) is added. The two existing
    references were updated on purpose: new settings in `config.yaml` and new columns; the
    values of every existing column are unchanged.

### Implementation notes

16. **Components inside the sections of the parameters of a component** (amends ADR-0018):
    `Registry.create` now also builds the components declared in a section of the
    parameters (here `traits:`), and passes them to the factory under their path, such
    as `"traits.extraversion"`.
17. **Beta distribution:** its default standard deviation becomes 0.15 everywhere (it was
    0.1). Otherwise `extraversion: beta`, written in short form, would give 0.1 while the
    default trait distribution gives 0.15. Only a file that chooses `beta` for
    psychological safety without giving `sd` is affected.

## Exploration (before choosing the values)

Paired runs, seeds 1 to 100, each run without and with the proxy. These are results of
this model under its assumptions, not empirical findings.

- **`article_big_five`** (the `article` setting with Big Five profiles,
  `propensity_weight` 1): control 0.308; mean paired gain of the proxy +0.022, +0.043,
  +0.063 and +0.080 with a courage weight of 0.1, 0.2, 0.3 and 0.4, positive for every
  seed; with 0.2 the effect is about half that of the `article` preset (+0.082), as
  expected from point 7.
- **Propensity weight** (0.5, 1, 2): the mean participation of the control condition does
  not change (0.307 to 0.308), nor does the gain of the proxy (+0.042 to +0.044); speech
  per consultation of the least and the most extraverted thirds of the members: 0.289 and
  0.330, 0.273 and 0.348, 0.240 and 0.385.
- **Composition of the team** (courage 0.2): the gain grows with the mean agreeableness of
  the team (+0.037 for the less agreeable half of the teams, +0.048 for the more agreeable
  half; correlation about +0.5) and does not depend on the mean extraversion. This follows
  directly from the links of point 6; it is not a finding.
- **Default setting** (Big Five, individual memory, 10 days): control 0.334, falling from
  0.365 to 0.310; gain +0.002 (courage 0.2) and +0.004 (0.4) with the silence trigger,
  +0.036 and +0.068 with the participation trigger.

**Comparison with the article (relational alignment, decision T6):** (i) the decline of
the control condition is still present; (ii) GASP stays above the paired control
condition; (iii) the order of magnitude is still not reached (+0.04 to +0.08, against
+0.35). Nothing was adjusted to come closer.

## Alternatives considered

- **Correlated traits** (multivariate normal, copula): more realistic, but it needs a
  matrix of correlations from a checked source; a later component.
- **The five traits from step 6.3:** stable columns, but three settings without effect.
- **One stream for all the traits, drawn in order:** simpler, but changing the
  distribution of one trait would shift the draws of the others.
- **A uniform default distribution of the traits:** maximal diversity, but extreme
  profiles as frequent as average ones.
- **`reward_sensitivity` from agreeableness, or constant:** the two sensitivities would
  be identical, or the reinforcement would not depend on personality.
- **Weighted combinations of traits, logistic links, the source trait as a setting:**
  more coefficients without basis, or a link that becomes a setting; later components.
- **Propensity as a factor of the probability, or a decision in two stages:** leaves the
  logistic scale, or needs two draws and departs from equation 1 of the article.
- **An interaction between propensity and climate** (extraverts less sensitive to the
  climate): close to an idea of the spiral of silence, but without reference point for
  its coefficient; a possible extension.
- **Keeping `fixed` as the default:** the default model would ignore what distinguishes
  the project from the article.
- **Keeping the courage weight at 0.2:** the weight would mean the effect for the most
  agreeable member, and the default proxy would have half the effect validated in 6.2.
- **A default distribution of the traits given by the slot** (`Slot(..., settings=…)`):
  `extraversion: beta` in short form would then not give the same distribution as the
  default.

## Consequences

- Researchers study compositions of teams with `big_five` (drawn) or `listed` (chosen),
  and the effect of the proxy can differ between members and between teams.
- With the default personality, speech becomes unequal between extraverts and introverts
  (a ratio of about 1.3 between the extreme thirds), without changing the mean level.
- Extension developers can add other mappings (other links, other traits, correlated
  traits) as components of `personality_mapper`.
- Files written for step 6.2 without preset change results (default personality and
  courage); files with the `article` preset do not.

## Open points

- References for the three links of point 6: candidates were found and are to be checked
  by the researcher before being cited.
- Neuroticism and fear of isolation (step 6.4); conscientiousness and diligence (step 6.5).
- Correlated traits; interaction between propensity and climate.
- Whether `article_big_five` should use the default courage weight (0.4) rather than the
  weight of the preset (0.2).

## Revisit when

- a checked source gives the spread or the correlations of Big Five scores; or
- the analyses of step 7 show that conclusions depend on the links or on the weights.
