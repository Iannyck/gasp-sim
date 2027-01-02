# ADR-0034: A proxy that is awake costs members some of their time at work

- **Status:** Accepted
- **Date:** 2027-01-01
- **Amends:** ADR-0005 (form of the distraction; its effect lasts until the next
  consultation), ADR-0031 (time lost at work)
- **Related:** ADR-0019 (reactions), ADR-0020 (sensitivities), ADR-0030 (studies), ADR-0032
  (help), ADR-0033 (metrics of work), ODD 7.5 and 7.7, roadmap (step 6.6)

## Context

With simulated work, the proxy helps: it gives members the courage to ask for help, and help
ends blockages. A model with this link alone could only show the advantages of the proxy.

The article names a cost, among its limitations: the presence of the companion "may introduce
a small degree of cognitive distraction for some users", particularly when they need to
concentrate. It also says that the dog sleeps while the team communicates so as not to
distract. It gives no size. ADR-0005 had decided that distraction slows current work and is
zero when no signal is emitted, and left its form and size open.

**Every choice below is an assumption of this project**, without empirical values.

## Decision

1. **A member who sees the proxy awake at a consultation loses a share of their time at work
   until the next one.** What they saw last holds: members perceive the signal at their
   consultations only (ODD 4). The cost does not depend on how often they consult.
2. **The share is multiplied by the sensitivity of the member to the signal:** the one to the
   alert (from agreeableness) while the dog is sad, the one to the reward (from extraversion)
   while it is happy. No new trait. If a proxy gives both signals at once, the larger share
   counts.
3. **Everything slows down:** the task, the answers to colleagues, and the search for a way
   out of a blockage.
4. **The share is 0.05 for a member of sensitivity 1**, for both signals: about 1.5 minutes
   per hour for an average member of the Big Five (sensitivity 0.5). It was chosen before the
   exploration below, as a reading of "a small degree", and was not adjusted after it.
5. **On by default, and without effect without tasks.** The studies and the sensitivity
   analyses, which have no tasks, keep their results.
6. Lost time adds up until it makes a whole tick of 5 minutes, which is then lost. **No random
   draw** is needed, so paired comparisons stay precise.
7. A component, `reactions.distraction` (extension point `distraction`, built-in `share` with
   `alert_share` and `reward_share`). The preset `work` names it, so that the grid of an
   experiment can vary its shares.
8. Outputs: `distracted_hours` at the end of `tasks` and `work`; metric
   `distracted_time_share`. `blocked_time_share` counts the hours lost among the hours of the
   members. In results recorded before this step, the hours lost count as 0.

## Evidence

- With shares of 0, 60 runs (with and without proxy, both triggers, four settings) are
  identical to those of the version before this step. The five reference runs without tasks
  keep every value.
- The hours lost are worked out again in the tests from the consultations and the
  sensitivities, for each signal.
- `examples/experiments/distraction.yaml` (8 members, 10 days, seeds 1 to 400), results of
  the model under its assumptions: tasks completed by the team, difference with the control
  condition (114.5 tasks) and its 95 % interval:

| Share (sensitivity 1) | Trigger `participation`, 0.5 | Time lost | Trigger `silence` | Time lost |
|---|---|---|---|---|
| 0 | +1.2 [+0.9, +1.5] | 0 % | +0.2 [+0.1, +0.3] | 0 % |
| 0.01 | +0.8 [+0.5, +1.1] | 0.4 % | +0.2 [+0.0, +0.3] | 0.0 % |
| 0.02 | +0.1 [−0.2, +0.4] | 0.9 % | +0.1 [−0.0, +0.3] | 0.1 % |
| **0.05** (default) | **−1.2 [−1.5, −0.9]** | 2.2 % | +0.0 [−0.2, +0.3] | 0.2 % |
| 0.1 | −3.9 [−4.2, −3.5] | 4.5 % | −0.2 [−0.4, +0.1] | 0.5 % |

  With `participation`, **the balance tips at a share of about 0.02**: about 0.6 minutes per
  hour for an average member. The dog is then awake at 90 % of the consultations. With
  `silence`, it is awake at 10 % of them: it helps little and costs little. The gain in
  participation hardly changes (+0.046 to +0.049 with `participation`).

## Alternatives considered

- **A fixed cost each time the dog changes its state:** closer to an interruption, but it
  needs a second value without a source.
- **The same share for every member:** simpler, but the article speaks of "some users".
- **A trait of its own for distraction:** it would need a link to the Big Five without a
  verified source.
- **The task alone slows down:** a blocked member would then never be distracted.
- **A random draw at each tick:** more noise in paired comparisons, for the same mean.
- **Off by default:** the model would only show the advantages of the proxy.

## Consequences

- **The size of the share largely decides whether the proxy helps or harms the work.** As no
  source gives it, the result to report is where the balance tips, not the sign of the
  difference for one value. With the default and the trigger `participation`, the balance is
  negative.
- By construction, the members whom the proxy helps most are also those it distracts most.
- With `[article, work]`, all members have a sensitivity of 1: they lose twice as much as an
  average member of the Big Five.
- The differences in work given in ADR-0032 and ADR-0033 are those without distraction; to
  find them again, set both shares to 0.
- The distraction does not change how members speak, except through their work.

## Open points

- The size of the share: a source on the cost of distractions at work is to be found and
  checked by the researcher.
- The proxy does not distract less as members get used to it (no habituation).

## Revisit when

- data on distraction by a companion on the screen are available; or
- rhythms differ between members: some would then keep what they saw last for longer.
