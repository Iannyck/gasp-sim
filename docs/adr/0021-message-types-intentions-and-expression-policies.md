# ADR-0021: Message types, intentions and expression policies

- **Status:** Accepted; amended by ADR-0022 (social risk of each type; each speech model
  sets its intercept; the known state of step 6.4a is revisited) and ADR-0025 (a dotted
  path in an override changes one entry of `message_types`; intentions may start in their
  stationary state)
- **Date:** 2026-12-07
- **Refines:** ADR-0004 (intention-based speech model)
- **Amends:** ADR-0012 (end phases of a simulation), ADR-0014 (lists of presets, fields
  replaced whole), ADR-0016 (`run_single` finishes the simulation), ADR-0018 (components
  inside the sections of a mapping of named sections)
- **Related:** ADR-0002 and ADR-0010 (random streams), ADR-0015 (recording), ADR-0017
  (probability of speaking), ADR-0019 (proxy and reactions), ADR-0020 (personality),
  ODD 2.4, 2.5, 7.3 and 7.6

## Context

ADR-0004 decided the principle of the speech model: members have **intentions** (what they
have to say), each of a message type, and decide whether to **express** them (what they
dare to say). Option C (intentions, then expression) is the framework; options A (one
independent decision per type) and B (decide to speak, then choose a type) are presets.
Up to step 6.3 the model had a single type, `generic`, and one decision per consultation:
the article's model.

Step 6.4 is split in two. This record covers step **6.4a**, the infrastructure: message
types, sources and lifetimes of intentions, expression policies, discipline of the draws,
presets and outputs. All types have the **same** probability of expression. Step 6.4b will
add the social risk of each type, the fear of isolation (from neuroticism) and the
rebalancing of the intercept, in a record of its own. The article says nothing about
message types or intentions: everything below is a modelling assumption or a decision of
this project.

## Decision

### Message types

1. **Types are configuration data**, not code: a mapping `message_types` from a code to a
   section with a `domain`, a `source` and a `lifetime`. Researchers add, remove or rename
   types without writing code; sources and lifetimes, which have a behaviour, are
   extension points.
2. **Six default types**, a simplified adaptation inspired by Bales (1950):
   `help_request`, `disagreement`, `question`, `help_response`, `status_update` (domain
   `task`) and `socio_emotional` (domain `socio_emotional`). The labels and the grouping
   are ours; the original categories are not cited until the work is checked. The single
   type of the article's model, `generic`, has the domain `unspecified`.
3. **Codes** start with a lowercase letter, followed by lowercase letters, digits or `_`
   (they are values and names in the outputs). The **domain** is a closed list (`task`,
   `socio_emotional`, `unspecified`) and is required; it only groups types in analyses.
4. **No social risk in this step:** the setting comes in step 6.4b with the mechanism that
   uses it, so that no setting appears without effect (decision D5).

### Intentions

5. **At most one pending intention per member and type.** A new intention of a type
   **replaces** the pending one, which ends as `replaced`: with a source at a rate, every
   arrival is something different to say, and the member keeps the current one. The
   replaced intention was not expressed and counts in the measure of silence.
6. **Sources** (extension point `intention_source`):
   - `always`: an intention is present at every consultation; no draw (the article);
   - `rate` (`per_hour`): needs appear as a Poisson process; at a consultation, at least
     one appeared since the member's previous consultation (since the start of the run at
     the first one) with probability `1 − exp(−per_hour × elapsed hours)`. One uniform draw
     `u` per type and consultation; the intention appears if `u < p` (strict, so that a
     probability of 0 never gives one). It is dated at the consultation where the member
     notices it.
   Sources triggered by events (being blocked, a request read, progress) come with the
   work module, with `reply_to` and the choice of the respondent (ODD 7.7): until then,
   help requests and help responses are not linked.
7. **Lifetimes** (extension point `intention_lifetime`): `consultation` (the intention ends
   with the consultation at which it appears) and `hours` (it expires at the first
   consultation where its age reaches the duration, a whole number of ticks). A source
   always present requires `consultation`; a shorter `hours` than the time between two
   consultations is accepted and equals `consultation`. `until_resolved` comes with the
   work module.
8. **Order within a consultation:** expiry → appearance (types in alphabetical order of
   codes) → perception → reinforcement → courage → decision; then the intentions not
   expressed have let an occasion pass, and those whose lifetime is over expire.

### Expression

9. **Two extension points:** `expression` (unchanged) gives the probability of expressing
   an intention; `expression_policy` decides what to do with it. Existing files stay valid.
10. **`independent`** (default): each pending intention is expressed or not, independently,
    if `u ≤ p` (equation 1 of the article). A member may write several messages at one
    consultation, at most one per type. Decisions are linked only by their common
    probability [modelling assumption]; a policy linking them could be an extension.
11. **`gate_then_choose`:** the member first decides whether to speak (`u0 ≤ p`); if so,
    one pending intention is expressed, chosen with a chance proportional to its own
    probability of expression (by inversion of the cumulative distribution, `u1`, in
    alphabetical order of codes). In this step all the probabilities are equal and the
    choice is uniform; in step 6.4b it will avoid risky types without a rule of its own,
    which follows the methodological safeguard of ADR-0004. Passing the gate with nothing
    pending sends nothing, and is recorded ("nothing to say").

### Draws

12. **Two streams:** `intentions` (new, identifier 8, per member) for the sources, `speech`
    (identifier 3) for the decisions.
13. **A fixed number of draws by construction:** sources and policies receive no
    generator; each declares how many uniform draws it needs, and the model draws them and
    passes them. `always` 0, `rate` 1 per type even when an intention is pending,
    `independent` 1 per declared type even without pending intention, `gate_then_choose` 2
    even when the gate is not passed. Changing a rate, a lifetime or a coefficient never
    shifts another draw; the `article` preset makes exactly one draw per consultation in
    `speech`, as before. Adding or removing a type shifts the draws of the types after it
    in alphabetical order: to compare with and without a type, set its rate to 0.

### Presets

14. **Lists of presets** (amends ADR-0014): `preset: [article, two_stage]` applies the
    presets in order, each over the previous ones, then the file. The list cannot be empty
    or name a preset twice. The length of a run given by a later preset replaces that of
    an earlier one, in either unit. The manifest records the list.
15. **Speech models are presets** that only set `message_types` and `expression_policy`:
    `single_type` (one type `generic`, `always`, `consultation`, `independent`: the
    article's speech model, included in `article`; ADR-0004 called it `article`, a name
    already taken by the whole preset), `independent_types` (the six types, `always`,
    `consultation`, `independent`: option A), `two_stage` (the same with
    `gate_then_choose`: option B) and `intentions` (option C, the default).
16. **`message_types` is replaced as a whole** by a later preset or by the file (fields
    marked `ReplacedWhole`): merged type by type, `[article, two_stage]` would give seven
    types.
17. **Values of `intentions`** [modelling assumptions, without empirical basis yet]: the
    same rate for every type, 0.5 per working hour, and the same lifetime, 2 hours. With
    six types and consultations every 30 minutes, at most `1 − exp(−3 × 0.5)`, about 78 %,
    of the members find something new to say at a consultation. Equal values keep types
    different only by their name in this step, and only by their risk in step 6.4b, so
    that the answer to "riskier or just more?" does not depend on an assumed composition.

### Outputs

18. **Tables:** `message_types` (one row per type: domain, source, lifetime) and
    `intentions` (one row per intention when it ends: member, type, domain, tick of
    appearance, status `expressed`, `expired`, `replaced` or `pending`, age in hours,
    occasions let pass, number of the message). Columns `pending_intentions`,
    `messages_sent` and `gate_passed` (empty with `independent`) in `consultations`;
    `intention` and `intention_age_hours` in `messages`.
19. **Summary `types`:** one row per type and run: intentions, expressed, expired,
    replaced, pending at the end, share of silence ((expired + replaced) / ended) and mean
    age at expression. In the long format, files of different configurations can be
    stacked. Participation, climate and the proxy are unchanged.
20. **`speech_per_consultation`** of `agent_run` counts the consultations at which the
    member wrote, not the messages (identical with a single type).

### Implementation notes

21. **End of a run in the engine** (amends ADR-0012 and ADR-0016): a simulation may have
    *end phases*, run once by `Simulation.finish()` with a context whose tick is the first
    tick not executed; after it, the simulation cannot step again. `run_single` calls it
    before the recorder finishes, so that intentions still pending are reported (with
    that tick: the end of the run). Without this, pending intentions would have no row,
    and the delays of help requests would lose their censored observations.
22. **Components inside a mapping of named sections** (amends ADR-0018): a field typed
    `dict[str, Section]` may hold sections with slots. Their paths hold `*` in place of the
    key; short forms, error locations, duration checks and the resolved configuration work
    as at the top level. The default of such a field is written as plain data with every
    component as a block with `type`.
23. **Configuration checks:** a source always present with a lifetime other than one
    consultation is refused by `gasp-sim validate` (and by the model itself).

## Exploration (before freezing the values)

Paired runs, seeds 1 to 100, without and with the proxy. These are results of this model
under its assumptions, not empirical findings. Nothing was adjusted.

- **Setting of the article:**

  | Speech model | Control | GASP | Paired gain (95 % interval) |
  |---|---|---|---|
  | `single_type` (= `article`) | 0.307 | 0.390 | +0.082 [+0.079, +0.086] |
  | `two_stage` | 0.309 | 0.390 | +0.082 [+0.078, +0.085] |
  | `independent_types` | 0.986 | 0.986 | 0.000 |
  | `intentions` | 0.634 | 0.643 | +0.010 [+0.008, +0.011] |

  `single_type` gives the results of step 6.2. `two_stage` has the same mean as
  `single_type` (differences 0.001 and 0.000, standard errors 0.012 and 0.010), with other
  draws. `independent_types` inflates participation, as ADR-0004 expected; the dog never
  waits.
- **With `intentions`, participation does not decline in the control condition:** by
  fifths of the run 0.58, 0.65, 0.64, 0.64, 0.65 (against a decline from 0.5 to 0.31 with
  `single_type`), and the proxy has almost no effect (the dog waits 12 % of the time).
  Members have something to say at 93 % of their consultations, more than the 78 %
  ceiling, since intentions wait from one consultation to the next. A likely reading, not
  a measure: an intention lives four consultations, so a member who does not feel safe
  often says it in the end; participation then exceeds the neutral initial climate, and
  the climate rises instead of falling.
- **Default setting** (Big Five, individual memory, silence trigger, 10 days): control
  0.624, gain +0.0002: half an hour of complete silence almost never happens with eight
  members who have things to say (the dog waits 0.2 % of the time).
- **Rate per type** (lifetime 2 hours): 0.10, 0.25 and 0.50 per hour give in the setting
  of the article a control condition of 0.161, 0.381 and 0.634 and gains of +0.029, +0.033
  and +0.010; in the default setting gains of +0.006, +0.001 and +0.000; no rate restores
  the decline or the size of the effect of `single_type`. The level of participation is
  set by the intercept, calibrated for one decision per consultation; its rebalancing is
  part of step 6.4b.

**Decision:** the values of point 17 are kept, without adjustment. The state of the
default model after this step (no decline, almost no effect of the proxy) is a known
result of step 6.4a, to be revisited in step 6.4b; it is not published as a version.

**Comparison with the article (relational alignment, decision T6):** with the `article`
preset, nothing changes (decline present, GASP above the control condition, order of
magnitude not reached: +0.08 against +0.35). With the default speech model, the decline
of the control condition is absent and the effect of the proxy almost vanishes; this is
reported as it is.

## Alternatives considered

- **One pull request for the whole of step 6.4:** mixes software and modelling; harder to
  review and to verify.
- **Types in code (an enumeration), or one extension point per type:** a type has no
  behaviour of its own; adding one would need a change of the package.
- **A list of types with a `name` field, or a catalogue of types separate from a section
  of intentions:** duplicates must be checked apart, or a type lives in two places.
- **A free label for the domain:** does not block the full grid of Bales, but two studies
  could name the same domain differently.
- **A queue of intentions per type:** realistic for high rates, but the number of
  decisions, and so of draws, would vary.
- **Keeping the oldest intention when a new one of the same type arrives:** the member
  would keep a stale subject, lose the current one, and the absorbed arrival would never
  be recorded.
- **A source triggered by reading a request (`on_read`) in this step:** links requests and
  responses earlier, but every reader would want to answer, which would fix the choice of
  the respondent without saying it.
- **A single section `expression: {type: independent, probability: {...}}`:** every
  configuration file, the preset and the documentation would change shape.
- **Choice of `gate_then_choose` by the oldest intention, or by weights per type:** the
  first ignores the risk, the second adds an arbitrary weight per type.
- **Components receiving the generator, checked by a test:** an extension could break the
  discipline without anything telling it at run time.
- **A sub-stream per type** (derived from the code): adding a type would not change the
  others, at the cost of an extension of `RandomStreams`; worth it when typologies are
  compared.
- **Merging `message_types` type by type, with `null` to remove one:** shorter for a fine
  change, but forgetting a `null` adds a type silently.
- **Complete presets (`article_two_stage`, ...)** instead of lists: the combinations
  multiply.
- **A lower rate (0.25 per hour), or keeping `single_type` as the default until step
  6.4b:** the first is an adjustment without basis that does not restore the decline; the
  second leaves a default that shows the phenomenon, but postpones the decision of
  ADR-0004.
- **Recording pending intentions without an end of run in the engine** (the model told
  the length of the run, or counts only): the model would depend on the length, or the
  censored observations would be lost.

## Consequences

- Silence is measured directly, as intentions that existed and were not expressed
  (expired or replaced), distinct from having nothing to say.
- Researchers compare speech models with one line (`preset: [article, two_stage]`), and
  switch a type off with a rate of 0, keeping the draws of the others.
- Extension developers can add sources, lifetimes and policies; the number of draws stays
  fixed by construction. The engine offers end phases to every model.
- Files without preset change results (default speech model); files with the `article`
  preset do not (new columns and tables only).
- Comparisons are valid only between runs with the same speech model and the same sources;
  both are in the resolved configuration of every run.

## Open points

- Social risk of each type, fear of isolation and rebalancing of the intercept (step 6.4b),
  with the question "riskier or just more?".
- Rates and lifetimes per type: candidate references on the frequency of messages in team
  chats were found and are to be checked by the researcher before being cited; a
  sensitivity analysis is needed (step 7).
- Sources triggered by events, `until_resolved`, `reply_to` and the choice of the
  respondent (work module).
- Whether a repeated need should extend a pending intention rather than replace it.
- The full grid of Bales; a sub-stream per type for comparing typologies.

## Revisit when

- step 6.4b calibrates the intercept and the risk; or
- a checked source gives frequencies of messages by type in team chats; or
- the analyses of step 7 show that conclusions depend on the rates or the lifetimes.
