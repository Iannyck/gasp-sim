# ADR-0031: Simulated work: tasks, blocking and failure

- **Status:** Accepted
- **Date:** 2027-01-01
- **Amends:** ADR-0020 (conscientiousness has an effect; a fifth parameter of the members)
- **Related:** ADR-0002 and ADR-0010 (random streams), ADR-0007 (work before the
  consultations), ADR-0015 (outputs), ADR-0018 (nested components), ADR-0030 (studies keep
  their model), ODD 2.1, 2.3, 2.6 and 7.7, roadmap (step 6.5)

## Context

One question of the project is whether silence has a cost for the work of a team, and
whether the proxy lowers it. The model had no work. The article has none either: **every
choice below is an assumption of this project**, without empirical values, and none rests
on the results of the studies already made.

Step 6.5 is cut in two. This record covers the first part, the work alone. The second part
links it to speech: a blocked member asks for help, colleagues answer. Until then, work
changes nothing that members say, which can be checked strictly.

## Decision

### Tasks

1. **A component `tasks`** (extension point `task_model`): `none`, the default, and
   `competence_gap`. Off by default, so that existing files and studies keep their meaning.
2. **What matters is the gap** between the difficulty of a task and the competence of the
   member, both in [0, 1], drawn from distributions (beta of mean 0.5 and standard
   deviation 0.15 by default), independent of the personality.
3. **Duration:** 4 hours of work, multiplied by 1 + gap when the gap is unfavourable.
4. **Blocking:** at most once per task, at a point drawn at random. The probability is 0.27
   at a gap of 0; its odds are multiplied by e^(6 × gap): about 0.69 at +0.3 and 0.06 at
   −0.3. A blocked member makes no progress.
5. **Alone, a blocked member finds the way out** after a time drawn from an exponential law
   of mean 4 hours. Without it, a silent member would stay blocked to the end, and the cost
   of silence would be out of proportion.
6. **Failure**, decided at the end of the task: probability 0.05 at a gap of 0, odds
   multiplied by e^(4 × gap): about 0.15 at +0.3. A failed task is not done again.
7. **Diligence:** conscientiousness (C) gives `work_diligence`, linear like the other
   parameters. It only divides the odds of failure by e^(diligence − 0.5).

### Whose task is next

8. **The team has one endless list of tasks** by default. The rule that gives the next task
   of a free member is a component (`task_assignment`): `in_order` (default), the next one;
   `by_competence`, among the next 8, the hardest within one's competence, or the easiest;
   `individual`, a list for each member.
9. **Members free at the same tick take their turn in a random order**, which depends on
   the seed and the tick only.

### Random draws

10. Each list gives one seed per task, and a task carries all its draws. **Task number *k* is
    the same in every condition** of a paired comparison, whoever takes it and whenever.
11. Streams: `tasks` (4, reserved since ADR-0002) for the lists of the members; new ones,
    `competence` (10, per member), `team_tasks` (11) and `task_order` (12, for the team).
    Conscientiousness is drawn from the second of the five seeds of the personality: the
    other traits do not change.

### Outputs and existing files

12. Table `tasks` (one row per task, with those still under way at the end) and summary
    `work` (one row per member), both empty without tasks. Three columns at the end of
    `agents`: `conscientiousness`, `work_diligence` and `competence`.
13. In `listed`, **conscientiousness may be left out** (0.5): required, it would make the
    files of the studies invalid.
14. The new settings are listed with their neutral values for the studies (ADR-0030).

## Evidence

- With and without tasks, for the three assignments and four settings of the model, every
  table and summary is identical byte for byte, but for those that describe work.
- The five reference runs keep every value of their former columns; the 722 cases of the
  studies keep their configuration, and their two recorded runs their results.
- An experiment recorded with version 0.1.0 gives the same analysis, with three empty
  columns in `members.csv`.
- With the default values (8 members, 10 days, seeds 1 to 200), results of the model under
  its assumptions:

| Assignment | Tasks completed, team | Failed, team | Blockages, team | Time blocked |
|---|---|---|---|---|
| `in_order` | 107 | 7.4 | 35 | 21 % |
| `by_competence` | 114 | 6.5 | 32 | 19 % |
| `individual` | 107 | 6.9 | 35 | 21 % |

## Alternatives considered

- **A list for each member as the only rule:** comparing one member between two conditions is
  about twice as precise (measured on a prototype), but a team then never makes up for a
  slow or blocked member. Kept as an option.
- **`by_competence` as the default:** closer to practice, but it assumes that members judge
  well the difficulty of tasks and their own competence, and hard tasks tend to be put off.
- **A project of a fixed number of tasks:** its duration is a telling measure, but members are
  idle at its end and some projects would not end within the run. Can be added later.
- **Diligence acting on speed too:** the way it acts could no longer be told apart.
- **Learning** (competence grows with experience): one more feedback loop, without a precise
  question for it yet.
- **Several blockages per task, or a rate per hour:** more realistic for long tasks, but the
  number of draws of a task would no longer be fixed.
- **A scheduled event at the end of a task instead of an update at every tick:** cheaper, but
  help and distraction will change the pace of a task under way.

## Consequences

- Runs take about 10 % longer with tasks, and as long as before without.
- An extension may provide its own model of work or its own rule for the next task.
- The competence of a member is a trait in `agents`: between a condition with tasks and one
  without, the analysis does not take a member for the same person and leaves their
  differences empty. Between two conditions with the same tasks, it does.
- `gasp-sim analyze` does not compare work between conditions yet: the metrics come with the
  link to speech. Until then, `summary/work.csv` and `tables/tasks.csv` can be read directly.
- Work starts at the same time for everyone, with new tasks: the first hours have fewer
  blockages than the rest.

## Open points

- Help: who answers, what it changes and what it costs; the intentions that come from work;
  the baseline of speech once these replace three of the rates (second part of step 6.5).
- The values above, to be explored with the second part.

## Revisit when

- data on the duration, the blocking or the failure of real tasks are available; or
- a study needs to choose the competence of each member, as `listed` does for personality.
