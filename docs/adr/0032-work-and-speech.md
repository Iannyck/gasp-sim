# ADR-0032: Work gives members something to say, and help changes work

- **Status:** Accepted
- **Date:** 2027-01-01
- **Amends:** ADR-0021 (sources given by events, lifetime `until_resolved`, status
  `resolved`), ADR-0031 (work is linked to speech)
- **Related:** ADR-0004 (intentions), ADR-0007 (order within a tick), ADR-0017 (reading),
  ADR-0022 (baseline of speech), ODD 2.4, 2.5, 7.3 and 7.7, roadmap (step 6.5)

## Context

Step 6.5a gave members tasks, without any link to what they say. This step makes the link,
to ask whether silence has a cost for work and whether the proxy lowers it. The article has
no tasks: **every choice below is an assumption of this project**, without empirical values,
and none rests on the results of the studies already made.

Until now requests for help and answers appeared at independent rates: no answer was linked
to a request.

## Decision

### What work gives members to say

1. **A preset `work`** sets the tasks, the sources of three message types and its own
   intercept. `preset: intentions` with `tasks: competence_gap` keeps the meaning it had:
   work alone.
2. **Three sources of intentions given by events** of the work, without random draws:
   `blocked` (the member is blocked), `request_read` (the member has read a request they can
   answer) and `task_finished` (completed or failed). In the preset they replace the rates of
   `help_request`, `help_response` and `status_update`; the other three types keep theirs.
3. **A blockage gives one intention to ask**, from the first consultation that follows it,
   the one of the same tick included. It waits until the blockage ends (`until_resolved`).
4. **Any colleague more competent** than the member who asked, and who has read the request,
   has something to answer. If they have read several, the oldest comes first; requests of
   the same tick are in a random order that depends on the seed and the tick.
5. **An intention with no point any more ends as `resolved`:** the member is no longer
   blocked, or the reader has read an answer to the request. That a colleague found the way
   out alone is assumed to be known to all; without it, members would answer requests that
   no longer need it.
6. Whether a member *dares* to ask or to answer is decided as for any other intention. No
   reaction to the proxy targets a type (ADR-0022).

### What help changes, and what it costs

7. A component, `tasks.help` (extension point `help_model`, built-in `more_competent`):
   - the answer **ends the blockage when it is read**;
   - the gap falls by `gap_reduction` (0.5) times the difference between the two
     competences. It counts for the risk of failure only, not for the work that remains;
   - an answer takes `helping_hours` (0.25) from the helper, whose own task, or search for a
     way out, stops meanwhile.
8. If several answers are read at once, the most helpful counts; later ones change nothing
   but the time of those who wrote them.
9. What is read and written at a tick changes the work once all consultations of the tick
   are over: **the order of the members has no effect**.

### Baseline of speech

10. The intercept of the preset is **−0.6**, with the benchmark of ADR-0022: an average
    member, in a neutral climate, speaks at about 38 % of their consultations. How often
    work gives something to say depends on the whole team, so the share is measured on
    simulated runs (37.5 %, 200 seeds) instead of computed. With the −1.27 of `intentions`
    it would be about 26 %.

### Outputs

11. `messages` has `reply_to`; `tasks` has the request, its delay, the help received, the gap
    after it and the time spent helping; `work` has requests, mean delay, blockages ended by
    help, answers and hours of help; `types` has `resolved`. All come after the former
    columns.
12. `silence_share` keeps its meaning, the share of the ended intentions that were not
    expressed: it counts `resolved`. For answers, this includes those that a colleague made
    unnecessary.

## Evidence

- Without the preset `work`, nothing changes: the five former reference runs keep every value
  of their former columns, the 722 cases of the studies keep their configuration, and their
  two recorded runs their results.
- A team that never writes works exactly as with tasks alone.
- With the members taken in reverse order, work and speech are identical.
- 8 members, 10 days, seeds 1 to 200, results of the model under its assumptions
  (differences with their 95 % interval; GASP with the trigger `participation`, threshold
  0.5):

| | Nobody writes | No proxy | GASP | GASP minus no proxy |
|---|---|---|---|---|
| Participation | 0 | 0.329 | 0.377 | +0.048 ± 0.002 |
| Tasks completed, team | 107.3 | 114.7 | 115.8 | +1.1 ± 0.4 |
| Tasks failed, team | 7.4 | 7.5 | 7.6 | +0.1 ± 0.2 |
| Requests | 0 | 19.2 | 21.8 | +2.6 ± 0.5 |
| Blockages ended by help | 0 | 12.8 | 14.9 | +2.2 ± 0.4 |
| Answers | 0 | 23.3 | 29.5 | +6.2 ± 0.9 |
| Time blocked | 20.7 % | 14.6 % | 13.4 % | −1.1 points ± 0.2 |

  With the default trigger (`silence`), participation is 0.334 and 115.0 tasks are completed:
  almost no effect, as without tasks (ADR-0022).

## Alternatives considered

- **The link made as soon as tasks are on:** simpler, but it would change what
  `tasks: competence_gap` means in existing files, and the intercept with it.
- **One helper chosen by the model:** fewer useless answers, but silence could no longer be
  collective, each one waiting for another to answer.
- **Asking again after a while:** one more setting without a value to give it. Can be added
  as another source.
- **Help that shortens the work that remains:** more complete, but it would mix two effects.
- **Free help:** speaking would then have advantages only.
- **More social risk in the news of a failed task:** plausible, without a verified source.
- **Members who do not know that a colleague found the way out alone:** closer to a channel
  read only in part, but it needs a rule for how long a request is believed to be open.

## Consequences

- **The direction of the effect is largely set by construction:** writing ends blockages, so
  more speech gives more help. The model can tell how much silence costs under its
  assumptions, not that it has a cost in real teams.
- Useless answers are common (23 answers for 13 blockages ended by help without proxy):
  colleagues who read a request at the same consultation answer without seeing each other.
- The most competent member never gets help.
- Members do not learn from help.
- An extension may provide its own model of help.
- `gasp-sim analyze` does not compare work between conditions yet, and its `silence_share`
  does not count `resolved`: both come with the second part of this step. Until then, read
  `summary/work.csv` and `summary/types.csv` for runs with the preset `work`.

## Open points

- The values (`gap_reduction`, `helping_hours`, those of ADR-0031) are to be explored.

## Revisit when

- data on requests for help in remote teams are available; or
- rhythms differ between members: what each one knows of the requests will then matter more.
