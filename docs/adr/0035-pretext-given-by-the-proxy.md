# ADR-0035: The sad dog can give members a pretext to write

- **Status:** Accepted
- **Date:** 2027-01-02
- **Amends:** ADR-0005 (form of the pretext), ADR-0021 (a type given by a reaction, and not
  declared)
- **Related:** ADR-0002 (streams), ADR-0004 (safeguard), ADR-0019 (reactions, episodes),
  ADR-0022 (social risk), ADR-0032 (status `resolved`), ADR-0034 (distraction), ODD 7.5,
  roadmap (step 6.6)

## Context

The project asks by which mechanism the proxy could act: by giving members the **courage** to
express what they already have to say, or a **pretext** for new messages without risk. Until
now only courage existed. ADR-0005 had decided that a pretext creates a low-risk
socio-emotional intention addressed to colleagues, off by default.

The article does not speak of a pretext: it says that the sad dog increases the probability
that members participate. **Every choice below is an assumption of this project.**

## Decision

1. **One line turns it on:** `reactions: {pretext: small_talk}` (extension point `pretext`,
   built-in `none`, the default, and `small_talk`). It works with every speech model, the one
   of the article included, with or without tasks.
2. **Its messages have a type of their own, `pretext`:** domain `socio_emotional`, social risk
   0. The model adds it after the declared types when the reaction is on. A configuration that
   declares this code itself is then refused.
3. **At most one pretext per member and per episode of the proxy.** At the first consultation
   where a member sees the alert of an episode, they find something to say with the probability
   `probability` (1 by default) times their sensitivity to the alert: in one episode out of
   two for an average member of the Big Five.
4. **It waits as long as the member sees the dog sad.** At the first consultation where the
   dog is no longer sad, or is sad for a new episode, it ends as `resolved`.
5. **Whether the member dares to write it is decided as for any other message,** for a risk of
   0. With the policy `gate_then_choose`, it competes with what else they have to say.
6. **Its draws come from a stream of their own,** `pretext` (13, per member), including those
   that the expression policy needs for one more type. Turning the pretext on shifts no other
   draw: runs with and without it can be paired.
7. A proxy must number its episodes to give pretexts, as for the reinforcement.

The safeguard of ADR-0004 (no reaction targets a message type) keeps its meaning for courage.
The pretext is the exception it already named: it adds its own type, and leaves the others
alone.

## Evidence

- Without pretexts, runs are identical to those of the version before this step. With a
  probability of 0, or without a dog, every table is the same but for the row of the type.
- `examples/experiments/pretext.yaml` (8 members, 10 days, seeds 1 to 400), results of the
  model under its assumptions, trigger `participation` at 0.5, default distraction.
  Differences with the control condition and their 95 % intervals:

| | No dog | Courage alone | Pretext alone | Both |
|---|---|---|---|---|
| Participation | 0.328 | +0.048 [+0.046, +0.049] | +0.054 [+0.053, +0.055] | +0.102 [+0.100, +0.104] |
| Disagreements expressed, per occasion | 0.145 | +0.042 [+0.041, +0.043] | +0.009 [+0.008, +0.009] | +0.047 [+0.046, +0.048] |
| Blockages with a request for help | 50.8 % | +7.2 points [+6.4, +8.1] | +2.2 points [+1.4, +3.1] | +8.2 points [+7.3, +9.0] |
| Mean risk of the messages | 0.472 | +0.008 [+0.007, +0.008] | −0.066 [−0.067, −0.065] | −0.071 [−0.072, −0.069] |
| Tasks completed, team | 114.5 | −1.2 [−1.5, −0.9] | −2.1 [−2.4, −1.8] | −1.0 [−1.3, −0.7] |

  Messages of the team over the run: 496 without dog; 584 with courage; 602 with pretexts, of
  which 87 are pretexts; 711 with both, of which 117 are pretexts. Requests for help and
  disagreements: 115, 140, 121 and 143.

- With the default trigger (`silence`), all effects are small: participation +0.005, +0.006 and
  +0.011.

## Reading

- **Courage and pretext raise participation by a similar amount, but not the same speech.**
  Courage raises the expression of every type; most of the messages added by the pretext are
  the pretexts themselves. Participation, the measure of the article, does not tell the two
  apart. Neither does a proxy that only sees activity metadata.
- Small talk still wakes up the other messages a little: it improves the climate, which raises
  the expression of every type, risky ones included, about four to five times less than
  courage does for disagreements.
- That the pretext adds messages without risk, and lowers their mean risk, is set by
  construction. It is not a result.

## Alternatives considered

- **Messages of the type `socio_emotional`:** its risk is 0.1, and messages owed to the dog
  could no longer be told from the others. The article's speech model does not have this type.
- **A source of intentions, `alert_seen`, in the table of types:** no new extension point, but
  turning it on would mean writing the whole table again, and a reaction of the members would
  be described as a property of a type.
- **A new pretext at every consultation where the dog is sad:** with the trigger
  `participation` the dog is sad at 64 % of them, and the channel would be flooded.
- **Always written:** it would take the spiral of silence away from these messages.
- **Draws from the streams already there:** simpler, but every other draw would be shifted.

## Consequences

- The pretext only lasts while the dog is sad: there is no conversation about it afterwards.
- Members do not answer a pretext.
- Conditions with and without pretexts do not have the same types: `gasp-sim analyze` leaves
  the differences of the type `pretext` empty when the baseline does not have it.
- Reading `expression_rate`, `help_request_share` or the messages by type is needed to
  interpret a gain in participation.

## Open points

- The probability, and whether a pretext wears off when episodes follow each other (no
  habituation).

## Revisit when

- data on what members of remote teams write about such a companion are available.
