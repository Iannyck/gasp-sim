# ADR-0019: The GASP proxy, its triggers and the reactions of the members

- **Status:** Accepted; amended by ADR-0020 (default courage weight 0.4, with the Big Five)
  and by ADR-0022 (courage `fear`; the `Courage` protocol gains `fear_of_isolation`; the
  columns about the alert are descriptive)
- **Date:** 2026-12-07
- **Amends:** ADR-0005 (reactions and duration of their effect), ADR-0016 (model checks may
  refuse a configuration), ADR-0017 (meaning of the `article` preset)
- **Related:** ADR-0003 and ADR-0007 (time windows), ADR-0015 (outputs), ADR-0018
  (components inside components), ODD 2.2, 3, 7.4, 7.5 and appendix A

## Context

Step 6.1 (ADR-0017) built the control condition: a team, its channel, its climate and the
decision to speak. Step 6.2 adds the affective proxy of the article, GASP, and the way
members react to it. ADR-0005 fixed the principles: one replaceable proxy per run, absent
in the control condition; the proxy only observes the activity of the channel and shows a
state, translated into a signal (`alert`, `reward`); the reactions belong to the members.

What the article says [article]: the pet is a state machine with three states, *Napping*
(neutral, "the pet sleeps" while the team communicates), *Waiting* (sad, "triggered when
inactivity exceeds a predefined threshold", "a silence that needs to be cared for") and
*Celebrating* (happy, "activated when communication resumes", "rewarding the user for
breaking the Spiral of Silence"). In the simulation of the article, "when participation
levels fell below predefined thresholds, the pet transitioned into a sad emotional state",
and the cue "encourages re-engagement by increasing the probability that team members
participate". The thresholds, the size of the effect and the duration of the states are
not published. Everything below that goes beyond these sentences is a modelling
assumption.

## Decision

### The proxy (extension point `affective_proxy`)

1. **Two components.** `gasp` (default) and `none`, the control condition. `proxy: none`
   is a component like any other (short form, ADR-0018); with it, no output carries a
   proxy state.
2. **The trigger is a component inside the proxy** (extension point `proxy_trigger`,
   ADR-0018). It answers two questions: has the team been silent for too long, and has
   communication resumed?
   - `participation`: the members who wrote during the last `window_hours`, divided by the
     size of the team, are below `threshold`; communication has resumed when the
     participation reaches `threshold + resume_margin`. The reading of the article's
     simulation. The margin is a participation, so it belongs to this trigger.
   - `silence` (default): nobody wrote during the last `silence_hours`; communication has
     resumed as soon as someone writes. The reading of the article's artefact.
   - The choice of the trigger sets the regime of the proxy: a silence trigger fires only
     when the channel is truly quiet; a participation trigger above the usual
     participation keeps the dog sad most of the time. No habituation in version 1.
3. **Transitions.** The proxy starts in `napping`. At each evaluation:
   `napping → waiting` when the trigger fires, which starts a new **episode**;
   `waiting → celebrating` when communication has resumed;
   `celebrating → waiting` when the trigger fires again (a new episode);
   `celebrating → napping` after `celebrating_hours` (0.5 by default).
   One transition at most per evaluation.
4. **Evaluation.** At every tick by default (`evaluation_period_hours` empty), or at every
   multiple of `evaluation_period_hours`, continuously from one day to the next. The
   proxy is evaluated before the consultations of its tick and sees only the messages
   written before it (ODD 3, ADR-0007).
5. **Start.** The proxy does not react before it has observed a full window of its
   trigger: at the start of a run the channel is empty, and a proxy that reacted at once
   would only show the start of the run. It does not react before `start_after_hours`
   (0 by default) either; this also allows a proxy introduced during a run. Until then it
   stays in `napping` and gives no signal. Its evaluations are recorded, with
   `active = false`.
6. **Every duration of the proxy is a whole number of ticks** (`ExactHours`): these are
   moments of the time grid, and another value is an error rather than a rounding.
7. **State kept by the model.** The component holds no state: the model keeps a
   `ProxyState` (name, signal, episode, tick at which the episode started, tick at which
   the state was entered, active) and passes it to `evaluate`, with a view of the channel
   that gives who wrote and when (`ChannelActivity.senders_since`), never what.

### The members

8. **Personality** (extension point `personality_mapper`, component `fixed`). Two
   sensitivities, kept apart because the two signals act at different moments:
   `proxy_sensitivity` (alert) and `reward_sensitivity` (reward), in [0, 1], 1 by default,
   the same for every member in step 6.2. Values from the Big Five come in step 6.3; the
   `personality` random stream of each member (identifier 7) is already given to the
   component, which draws nothing yet.
9. **Courage** (extension point `courage`; the alert acts *before* speaking). At a
   consultation where the member sees the alert, they decide with a raised climate; their
   impression does not change.
   - `climate` (default): decision climate `min(1, perceived + weight × proxy_sensitivity)`.
   - `log_odds`: `weight × proxy_sensitivity` is added to the log-odds of the probability
     of speaking given by any expression probability; 0 and 1 stay as they are. With the
     default logistic probability (`climate_weight` 2), `log_odds` 0.4 gives the same effect
     as `climate` 0.2 as long as the decision climate stays below 1: the two forms then
     differ by their shape, not their size.
10. **Reinforcement** (extension point `reinforcement`, component `climate`; the reward
    acts *after* speaking). At the first consultation where a member sees the reward of an
    episode, their impression of the climate moves towards 1:
    `impression ← impression + weight × reward_sensitivity × share × (1 − impression)`,
    with `share` 1 for an **author** (a member who wrote at least once since the start of
    the episode) and `bystander_share` for the others. Once per episode, so that the effect
    does not depend on how often a member consults. The effect lasts and fades at the pace
    of the inertia of the member's memory. `weight` and `bystander_share` are 0 by
    default: the reward changes nothing until it is switched on.
11. **Order within a consultation:** perception, then reinforcement, then courage, then the
    decision (`r ≤ P`, equation 1 of the article).
12. **Reinforcement needs an impression of one's own.** With a perception that keeps none
    (`shared`, the perception of the `article` preset), a reinforcement weight above 0 is a
    configuration error, reported by `gasp-sim validate`. The perception protocol gains a
    method `keeps_impression()`, and a model check may now refuse a configuration
    (amends ADR-0016).

### Outputs

13. Table `consultations`: `alert_seen`, `reward_seen` (empty without proxy),
    `reward_role` (`author` or `bystander` at the consultation where the reward of an
    episode is applied, empty otherwise), `decision_climate`; `perceived_climate` is the
    climate after the reinforcement.
14. Table `agents`: `proxy_sensitivity`, `reward_sensitivity`.
15. Table `proxy_states`: one row per evaluation (state, alert, reward, episode, active);
    present but empty without proxy, so that both conditions have the same files.
16. Summaries `windows` and `run`: `mean_decision_climate`, `consultations_with_alert`,
    `consultations_with_reward`, `speech_with_alert`, `episodes`, `waiting_share`,
    `celebrating_share`. Summary `agent_run`: `consultations_with_alert`,
    `speech_with_alert`, `rewards_as_author`, `rewards_as_bystander`. Columns about the
    proxy are empty without proxy.
17. Exclusion of a warm-up period from the analysis is not a setting of the model: it
    changes nothing in a run, and it must apply identically to both conditions of a
    comparison. It is declared with the comparisons, in step 7. The tables keep the tick
    of every row.

### Presets and values

18. **`article` now includes the proxy** (amends ADR-0017): GASP with the participation
    trigger, `threshold` 0.5 (fewer than half of the members wrote during the last
    cycle), `window_hours` 0.5 (one cycle), `celebrating_hours` 0.5, courage `climate`
    0.2, no reinforcement. Its control condition is the same preset with `proxy: none`
    (`examples/configs/article_control.yaml`). With seed 42 the control condition gives the
    same results as the `article` preset of step 6.1.
19. **Defaults of the project:** GASP with the `silence` trigger, `silence_hours` 0.5 (a
    whole cycle of consultations without any message), courage `climate` 0.2, no
    reinforcement.
20. **Reference points of the values** [modelling assumptions; not calibrated, decision T6]:
    - courage 0.2: the alert acts like a climate higher by one fifth of the scale; with the
      default logistic probability, odds multiplied by about 1.5. In the `article`
      setting, the climate falls from 0.5 (neutral) to about 0.31: the alert roughly
      brings a member back to the neutral climate while the dog is sad.
    - threshold 0.5: half of the team, the same threshold as `article_threshold`.
    - silence 0.5 hour: a whole cycle without message. A silence of 2 hours practically
      never happens in a team of 8 that consults every 30 minutes.

### Reference runs

21. The outputs of `examples/configs/article.yaml` and `article_control.yaml` (seed 42)
    are kept in `tests/regression/data`, except the manifest. A test runs them again:
    whole numbers, booleans and text must be identical; decimal numbers may differ by a
    relative 1e-12, since mathematical functions can differ in their last digit between
    platforms. They are updated on purpose only, with
    `uv run python -m tests.regression.reference_runs`, and the differences are explained
    in the commit message.

## Exploration (before choosing the values)

Paired runs: seeds 1 to 100, each run once without proxy and once with it; with the same
seed both conditions have the same team and the same draws. These are results of this model
under its assumptions, not empirical findings.

- **Pairing check.** With a courage weight of 0 the two conditions give identical runs:
  the proxy acts only through the reactions.
- **`article` setting, control condition:** mean participation 0.307 (standard deviation
  0.082 between runs). The mean over the runs falls from 0.378 at the first cycle to about
  0.30 at the third, then fluctuates between 0.26 and 0.35 without a trend.
- **`article` setting, GASP, mean paired gain in participation** (thresholds × courage
  weights 0.1 / 0.2 / 0.3 / 0.5):
  - threshold 0.25: +0.014 / +0.026 / +0.037 / +0.058;
  - threshold 0.375: +0.029 / +0.053 / +0.073 / +0.109;
  - threshold 0.5: +0.045 / +0.082 / +0.113 / +0.160;
  - threshold 0.625: +0.056 / +0.109 / +0.152 / +0.210;
  - threshold 0.75: +0.063 / +0.129 / +0.188 / +0.252.
  The gain is positive for at least 98 % of the seeds in every cell with a weight above 0,
  and for all of them from threshold 0.375. With the chosen values (0.5, 0.2) the mean
  participation goes from 0.307 to 0.390 and the dog is sad after about 60 % of the
  evaluations (76 % without courage).
- **Default setting** (individual memory, inertia 16 hours, 10 days), control condition:
  the mean participation falls progressively, from 0.378 at the first cycle to about 0.32
  in the middle of the run and 0.28 at its end. With the silence trigger and courage 0.2,
  the dog is sad after 4.4 % of the evaluations with 0.5 hour, 0.3 % with 1 hour, 0.04 %
  with 2 hours and never with 4 hours; the paired gain is +0.004 with 0.5 hour. With the
  participation trigger at 0.5 it is +0.070.

**Comparison with the article (relational alignment, decision T6):**

1. *Decline in the control condition:* present. In the `article` setting it is immediate
   (three cycles) and then flat; in the default setting it is progressive over the run.
2. *GASP above the paired control condition:* present for every courage weight above 0.
3. *Order of magnitude of the difference:* not reached. The article reports +0.35 (0.50
   to 0.85); this re-implementation gives +0.08 with the chosen values, and at most +0.25
   among the combinations explored. Nothing was adjusted to come closer.

## Alternatives considered

- **A binary signal derived from three states vs. three signals:** the signal stays the
  two named values of ADR-0005; the states are the proxy's own vocabulary.
- **Proxy holding its state:** simpler to write, but different from every other component
  and harder to test; the model keeps the state, as for the impressions of the members.
- **`resume_margin` on the proxy rather than on the trigger:** a margin of participation
  has no meaning for a silence trigger.
- **Rounded durations for the proxy:** a celebration of 0 ticks or a window of 0 ticks
  would make the proxy meaningless; an error is clearer.
- **Proxy reacting at once, or on a partial window:** an empty channel at the start would
  make the dog sad at the first tick; a partial window underestimates participation.
- **A warm-up period of the model that silences the proxy:** the GASP condition would
  start the analysed period from a state without proxy; a warm-up is a matter of
  analysis, common to both conditions (step 7).
- **Courage as a persistent change of the impression:** the alert would then act after it
  disappears; it is a nudge at the moment it is seen.
- **Reinforcement limited to the consultation (as ADR-0005 assumed for every reaction):**
  it would be a second courage, triggered by the happy dog; it would not reinforce.
- **Reinforcement as a bonus to the propensity to speak, with its own inertia:** closer to
  operant conditioning (it reinforces the behaviour rather than the perception of the
  climate), but it needs a new state and a new duration. Kept as a possible second
  component (`propensity`).
- **Additive reinforcement, clipped at 1:** repeated rewards would stick impressions at 1.
- **Author = spoke at the previous consultation:** wrong for members who consult rarely.
- **Reinforcement applied at every consultation where the reward is seen:** members who
  consult often would be rewarded several times for one episode.
- **A warning instead of an error for reinforcement with `shared`:** a setting that has no
  effect is a trap.
- **A participation trigger by default:** the article's artefact is described with a
  silence; the default follows it.
- **Silence of 2 hours by default:** the proxy would never act in the default team.
- **Calibrating the threshold and the weight on the article's 0.50 and 0.85:** circular
  (decision T6).

## Consequences

- Researchers compare the two conditions with `article.yaml` and `article_control.yaml`
  (or any file with `proxy: none`); with the same seed the comparison is paired.
- The meaning of the `article` preset changed: a file written for step 6.1 that uses it
  now runs with the proxy; add `proxy: none` to keep the control condition.
- Every assumption about the proxy and the reactions is a setting, and extension
  developers can add proxies, triggers, personality mappers and reactions.
- The size of the effect depends mostly on two assumptions: the threshold (how often the
  dog is sad) and the courage weight. Their region is to be mapped in step 7.
- With the default silence trigger, the proxy is rarely sad in a team of 8 and its effect
  is small; the participation trigger gives a larger effect. This is a property of the two
  readings of the article, to be kept in mind when interpreting results.
- The reference runs make any change of results visible.

## Open points

- References for the comparison of models (relational alignment, replication): cited
  once checked by the researcher.
- Reinforcement as a bonus to the propensity to speak (`propensity`).
- Formation of a team (impressions that change fast at first, psychological safety that
  grows): a possible extension.
- Graded alert according to the length of the silence; habituation to the proxy.
- Distraction and pretext reactions (step 6.6); warm-up exclusion in comparisons (step 7).
- Silence triggers in small teams, where a silence is more frequent: not explored.

## Revisit when

- the Big Five sensitivities (step 6.3) change the size of the effect a lot; or
- the sensitivity analyses of step 7 show that the conclusions depend on the trigger or on
  the form of the courage.
