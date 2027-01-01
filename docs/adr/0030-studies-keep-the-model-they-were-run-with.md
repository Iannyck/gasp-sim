# ADR-0030: Studies keep the model they were run with

- **Status:** Accepted
- **Date:** 2027-01-01
- **Related:** ADR-0014 (resolved configuration), ADR-0019 (reference runs), ADR-0021 and
  ADR-0025 (message types, grids), ADR-0023 (experiments), roadmap (steps 6.5 and 6.6)

## Context

The sensitivity analyses and three studies were run with the model of version 0.1.0: 60
experiment files, 722 cases (a cell of the grid in a condition). These files leave most
settings to the defaults of the simulator. The next steps change the model: step 6.5 adds
tasks, step 6.6 other reactions to the proxy.

The tests compared the frame (base file) P of the studies and the frame D of the sensitivity
analyses with the *current* defaults. Changes simulated on a copy of the repository show what
this misses:

| Simulated change | Cases changed | Former tests of the studies |
|---|---|---|
| Default weight of the courage `climate`, 0.4 to 0.3 | 152, sensitivity only | fail, on frame P, which does not change |
| Default `propensity_weight`, 1 to 1.5 | 380 | pass |
| New setting of the model, active by default | 722 | pass |
| New setting of the personality `listed` | 192, no frame | pass |
| New setting of the courage `fear` | 40, no frame | fail |
| Impressions of `individual_memory` computed differently | 0 (same settings) | pass |

The five reference runs (ADR-0019) use the climate shared by the team and the courage
`climate`: they do not see a change of `individual_memory` or of `fear`.

## Decision

1. **A study keeps the meaning it had in the version used to run it.** That version is its
   reference version. For the sensitivity analyses, run just before the release with the same
   model, it is 0.1.0 too.
2. **The resolved configuration of every case is recorded** with the reference version, in
   `tests/studies/data/<study>.json`: the frames in full, then what each case changes in its
   frame. A test compares every case with its record, and names the settings that differ.
3. **A setting added since then is listed with its neutral value** in `ADDED_SETTINGS`
   (`tests/studies/records.py`). The test fails if a new setting is not listed, or if a
   study gets another value than the neutral one. The studies do not write the new setting
   themselves: their reference version would refuse it.
4. **Two runs are recorded with the reference version**, at the level `summary`, with the
   first seed of the studies: frame P (personalities drawn, courage `climate`), and plan A1
   with one anxious member (personalities listed, courage `fear`). Both use the individual
   memory of the climate, the trigger `participation` and the stationary start. Their values
   are compared as those of the reference runs (decimal numbers within a relative 1e-12);
   columns and files added since are ignored.
5. **The records are never updated.** The module that writes them refuses any other version
   than that of the study. When a test fails, either the change is corrected so that the
   studies keep their meaning, or an ADR says that they can only be run with their version.
6. **The studies are no longer tied to the current defaults:** the tests that compared frames
   P and D with `examples/configs/default.yaml` are removed.

## Evidence

- The 722 cases have the same configuration in version 0.1.0 and in the version of this ADR.
- The recorded run of frame P has the same values, in its five summaries, as the run
  `gasp-c00-r0000-seed10001` of plan C made separately with version 0.1.0 and
  `gasp-sim experiment`.
- With the six simulated changes above and a change of the computation of `fear`, the new
  tests fail each time.

## Alternatives considered

- **Comparing the frames only:** lighter, but two of the simulated changes reach cells and
  conditions without touching any frame.
- **A fingerprint (hash) per case:** smaller files, but a failure would not say which setting
  changed.
- **Writing every setting in the frames:** no default left to change, but a new setting would
  still be active, and the files used for the runs would no longer be those of the
  repository.
- **Writing `tasks: none` in the frames:** version 0.1.0 refuses a setting it does not know,
  so the studies could no longer be run with their reference version.
- **Running more cases:** a better cover of the behaviour, for larger data and slower tests.
  Two runs cover the components that no reference run used.
- **Keeping the frames equal to the current defaults:** the studies would change with the
  simulator, and their reports would no longer describe their files.

## Consequences

- The defaults of the simulator can still evolve. If a study relied on the former default, its
  former value is written in the files of the study, which version 0.1.0 accepts since it
  knows the setting. A new setting cannot be written there: its default must be neutral, as
  decided for the tasks of step 6.5 (disabled by default).
- `examples/configs/article.yaml` is the base of frame A of the sensitivity analyses: it is
  now held by these records too.
- A change of the model meant to change results, with the same settings, makes the recorded
  runs fail: the README of the studies and an ADR must then say so.
- About 600 kB of test data, and about ten seconds of tests.
- **Limit:** two runs do not cover every behaviour. The trigger `silence` of frame D and
  teams of other sizes, for example, are covered by unit tests only.

## Revisit when

- a study is run with another version (it is added to `STUDIES` with its version); or
- the records have to be given up for a study, because the model has changed on purpose.
