# ADR-0023: Experiments: batches of paired runs

- **Status:** Accepted; amended by ADR-0024 (section `analysis` of the experiment file)
  and ADR-0025 (axes of linked values; a condition may replace a component that the grid
  varies inside, with a warning; cells merged as dotted paths)
- **Date:** 2026-12-09
- **Amends:** ADR-0014 (overrides merged over a configuration file), ADR-0015 (layout of
  the outputs of an experiment), ADR-0016 (command `gasp-sim experiment`; overrides in
  `ModelDefinition.load` and `ModelDefinition.parse`)
- **Related:** ADR-0002 and ADR-0010 (random streams), ADR-0008 (levels of recording),
  ADR-0018 (short forms), ADR-0021 (lists of presets), ODD §9, dev-conventions §5

## Context

Until step 6.4b, every exploration (ADR-0019 to ADR-0022) ran with scripts written outside
the package: the researcher could not run them again, and nobody else could. The
conventions already decided that compared conditions share the seed of each repetition
(common random numbers); how seeds are derived, how batch outputs are laid out (an open
point of ADR-0015) and how batches run were left to step 7. This record covers step 7a:
running batches. Analyses and figures come in step 7b, sensitivity analyses in step 7c.

## Decision

### The experiment file

1. **A second YAML file**, next to the configuration file, describes an experiment:

   ```yaml
   name: proxy_vs_control
   base: ../configs/article.yaml     # relative to the experiment file
   seeds: {first: 1, count: 100}     # or a list
   conditions:
     control: {proxy: none}
     gasp: {}
   grid:                             # optional
     reactions.courage.weight: [0.1, 0.2, 0.4]
   recording: {level: summary}       # optional
   ```

   Without `conditions`, one condition named `base` runs the base as it is. The format
   does not depend on the model: it works with any `ModelDefinition`.
2. **Conditions and cells of the grid are partial settings**, merged over the base file as
   if they had been written in it: short forms, presets and blocks replaced as a whole
   work as in a file. A dotted path names one setting; every combination of the values of
   the grid is a *cell*. A grid over `preset` compares speech models.
3. **A setting is set in one place only.** A condition and the grid that touch the same
   setting (one path inside the other), or two paths of the grid one inside the other, are
   an error: otherwise a rule of precedence would be needed, and nobody would see it. The
   seed, the plugins and the recording are settings of the experiment, not of a condition
   or of the grid.
4. **The seed of the base file is replaced** by those of the experiment, and this is said
   when the experiment starts and in its manifest; every example configuration has a seed,
   which a configuration requires, so they can be used as bases as they are.
5. **Every case is checked before anything runs:** each pair of a cell and a condition is
   loaded once (seeds do not change whether a configuration is valid). Every invalid case
   is reported, named by its condition and cell; warnings are given once, with the number
   of cases concerned when not all.

### Seeds and pairing

6. **Consecutive seeds** (`{first: 1, count: 100}` gives 1 to 100) or a list. Every random
   stream of a run is derived from its seed by `SeedSequence`, which gives unrelated
   streams for neighbouring seeds; consecutive seeds are readable and give back the
   explorations of the earlier steps, which used seeds 1 to 100.
7. **Pairing extends to the grid:** repetition *r* has the same seed in every condition and
   in every cell, so that differences between conditions or between cells come from the
   settings, not from the teams drawn.

### Outputs (amends ADR-0015)

8. **One directory per experiment**, `<output>/<name>-<date>-<time>`, holding
   `experiment.yaml` and `base.yaml` (the two files as written), `manifest.json`,
   `runs.csv`, `summary/<name>.csv` and `runs/<run_id>/`.
9. **`runs.csv`:** one row per run, in the order of the plan (cell, then repetition, then
   condition): `run_id`, `cell`, one column per path of the grid, `condition`,
   `repetition`, `seed`, `status`, `error`, then the headline values of the model. Values
   of the grid that are lists or groups are written in YAML flow style.
10. **The seed and the condition stay in `runs.csv`** (open point of ADR-0015): the
    summaries of a run are joined with it on `run_id`. A run gives the same files whether
    it runs alone or in an experiment.
11. **Only the summaries are concatenated**, from the completed runs, in the order of the
    plan; the full tables stay in the directory of each run.
12. **The `summary` level is the default** for experiments (ADR-0008); `recording` in the
    experiment file changes it for every run.
13. **Run identifiers are deterministic**: `<condition>-c<cell>-r<repetition>-seed<seed>`,
    with at least two digits for the cell and three for the repetition (more when needed).
14. **Files are identical, byte for byte, whatever the number of processes:** rows follow
    the order of the plan, not the order in which runs end, and durations are only in the
    manifest.
15. **Manifest** (`manifest_version` 1, `kind: experiment`): model, status (`running`,
    `completed`, `completed_with_failures`, `interrupted`), dates and duration, software
    versions, the plan (seeds, conditions, grid, numbers of cells and runs, order), the
    execution (processes, start method, resumed, completed, failed, completed before
    resuming), the seed of the base that was replaced, and the warnings.

### Execution

16. **Processes started with `spawn`** on every system: the only method on Windows, the
    default on macOS, and a fixed behaviour on Linux, whose default changed in Python 3.14.
    Each process loads the configuration of its run from text. A model definition that
    cannot be sent to another process (a `lambda`, a local function) is refused before
    anything is written when more than one process is asked for.
17. **Number of processes:** `--jobs N`; by default the processors available to the program
    but one, at least one (`os.process_cpu_count`, `os.cpu_count` with Python 3.12).
    Results do not depend on it.
18. **A failed run does not stop the experiment:** it is marked `failed` in `runs.csv`, with
    its error; the experiment ends as `completed_with_failures` and the command exits with
    status 1.
19. **Resuming:** `--resume DIRECTORY` completes an interrupted experiment, if its
    `experiment.yaml` and `base.yaml` are those of the experiment file. Completed runs are
    kept; the directories of the others are moved to `runs/_incomplete/<run_id>-<n>`,
    never deleted, and their runs are started again; `runs.csv` and the summaries are
    written again. An experiment stopped by an interruption is marked `interrupted`.
20. **`--dry-run`** checks every case and shows the plan; nothing is written.

### Command and API (amends ADR-0016)

21. **Command:** `gasp-sim experiment FILE [--output DIR] [--jobs N] [--resume DIR]
    [--dry-run]`. It prints the plan, then one line per run as runs end, then the directory
    and the counts. The name `experiment` replaces `sweep`, planned in the conventions: the
    most frequent experiment, a control condition against GASP, has no grid.
22. **API** (`gasp_sim.api`): `load_experiment`, `check_experiment`, `run_experiment`,
    `Experiment`, `ExperimentResult`, `RunOutcome`, `ExperimentError`. A script that runs
    an experiment with more than one process must protect its main code with
    `if __name__ == "__main__":`, since processes import it again.
23. **Overrides in the loader** (amends ADR-0014): `load_config`, `parse_config`,
    `ModelDefinition.load` and `ModelDefinition.parse` take overrides, merged over the file
    in order, after its presets, with the short forms expanded against what is already
    merged. A `preset` in an override replaces that of the file; `plugins` cannot be
    overridden. `read_yaml` reads YAML as configuration files are read.

### Examples

24. `examples/experiments/proxy_vs_control.yaml` (the `article` preset, without and with
    GASP, seeds 1 to 100) and `speech_models.yaml` (four speech models crossed with a
    control condition and three forms of courage, 1 600 runs).

### Platforms (amends ADR-0009)

25. **Continuous integration also runs the tests on macOS**, with Python 3.14 only: the
    differences between Python versions already show up on Linux, those of the system on
    one version. The other checks stay on Linux, since they do not depend on the system.
    The Linux jobs keep their names, so that required status checks still match.
26. **`.gitattributes` keeps Unix line endings** in the working tree on every system, so
    that reference files compare byte for byte on a Windows checkout too.
27. **Windows is tested in continuous integration before version 0.1**, the first version
    other researchers try (roadmap).

## Verification

The examples give back the values of the earlier explorations exactly (seeds 1 to 100):
`proxy_vs_control` gives a mean participation of 0.307 without the proxy and 0.390 with
it (ADR-0019); the sixteen means of `speech_models` are those of the table of ADR-0022
(for example 0.299, 0.374 and 0.339 for `intentions` without the proxy, with `climate`
and with `fear`). With one and two processes, `runs.csv` and the summaries are identical;
with a courage weight of 0, the two conditions give identical runs (the pairing check of
ADR-0019).

## Alternatives considered

- **Options of the command line** (`--set path=value`): nothing stays written; the
  experiment is not archived with its results.
- **An API only:** researchers who do not code could not run experiments.
- **The experiment inside the configuration file:** a run and a design of experiments are
  different things; the same configuration serves several experiments.
- **Seeds derived from a master seed and the index of the repetition:** statistically the
  same, but seeds become large unreadable numbers and the earlier explorations are not
  given back.
- **Different seeds in every cell:** independent cells, but noisier differences between
  them.
- **The seed and the condition repeated in every summary:** handier in a spreadsheet, but
  the files of a run would depend on whether it ran alone.
- **Concatenating the full tables:** files of several gigabytes for large experiments.
- **Threads instead of processes:** the simulation is pure Python; threads would not run
  in parallel.
- **The default start method of each system:** results would not change, but behaviour
  (and the bugs it can hide) would differ between Linux and the other systems.
- **One process by default:** safer for a laptop, but researchers who do not know the
  option would wait several times longer.
- **A seed in the base file as an error:** unambiguous, but no existing configuration
  could be used as a base without a copy.
- **Windows and macOS in continuous integration from now on:** the most complete
  coverage, but the failures on Windows can only be corrected from its logs, one push
  after another; Windows waits for version 0.1.
- **macOS with every Python version:** little more found, for a longer wait.
- **Stopping at the first failed run:** one faulty case would lose a night of runs.
- **Deleting incomplete directories when resuming:** what they hold could help to
  understand an interruption; they are moved aside.

## Consequences

- Researchers run and re-run the explorations themselves, from one file archived with its
  results; the effects of steps 6.5 and 6.6 will be explored the same way.
- The paired difference between conditions is computed from `runs.csv` or
  `summary/run.csv` with a spreadsheet until step 7b adds the analysis.
- Extension developers run experiments of their own models through the API.

## Open points

- Analyses and figures (paired differences on both scales, intervals, warm-up exclusion,
  curves): step 7b.
- Designs other than a full grid (values varied together, Latin hypercube sampling),
  distributed computing on several machines.
- Windows is tested in continuous integration since version 0.1 (Python 3.14, point 27).
  The tests do not check the commands a researcher types in PowerShell, nor the console
  when its output is redirected to a file in an old code page: the arrow of error messages
  (`expression → climate_weight`) then shows as `\u2192`, without failing.
- Very long paths on Windows (260 characters by default) for results placed deep in a
  folder tree.

## Revisit when

- experiments need designs other than a grid; or
- recording the summaries of every run is too slow or too large for the experiments of
  step 7c.
