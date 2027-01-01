# ADR-0029: Summaries read one run at a time by the analysis

- **Status:** Accepted
- **Date:** 2027-01-01
- **Amends:** ADR-0024 (the summaries are no longer all read in memory; the rows of a
  summary must be in the order of the runs)
- **Related:** ADR-0023 (summaries of an experiment, `--resume`), ADR-0026, ADR-0027 and
  ADR-0028 (comparisons of members), roadmap (need M8 of the studies)

## Context

ADR-0024 was to be revisited when "experiments become too large for the summaries to be read
in memory". The study of size, threshold and safety reached that point: one of its
experiments has 24 000 runs with windows of 30 minutes, and `gasp-sim analyze` took about
5.7 GB on a computer with 8 GB. `gasp-sim experiment` had been stopped for lack of memory
while it gathered the same summaries; that was fixed apart.

Almost all of that memory is one summary. Measured on the 4 000 runs of plan C of the study
of compositions, `windows.csv` (640 000 rows) takes 806 MB of the 928 MB in use once the
summaries are read, because every row becomes a dictionary. The analysis needs these rows
only to compute the values of the metrics of each run and the points of its curves.

## Decision

1. **The summaries are read together, one run at a time**, in the order of the plan. What
   the analysis needs from a run is computed from its rows, which are then forgotten.
2. **What is kept, for every run:** the values of the metrics; the curves, in arrays of
   numbers, with the time windows shared by the runs that have the same ones; and the
   summaries of the members (`MemberSummaries`: for GASP, `agents` and `agent_run`), which
   are short and which the comparisons of members, groups and compositions read several
   times. Those comparisons do not change.
3. **Metrics do not change.** The protocol `Metric` still receives the summaries of one run
   (`RunTables`): a metric written by an extension works unchanged. `analyze` accepts, as
   before, a mapping of every run to its summaries, and now also an iterator of pairs (run
   identifier, summaries), read once.
4. **The rows of a summary must be in the order of the runs**, as an experiment writes them
   (ADR-0023). This is checked for every file before anything is computed: a file sorted or
   edited since is an error, which gives the command that writes it again
   (`gasp-sim experiment FILE --resume DIR`, which keeps the completed runs). Until now the
   order did not matter. Rows of runs that are not completed runs of the plan are ignored,
   as before.

## Verification

- The tables and figures are identical, byte for byte, to those of the previous code on five
  experiments run with the code of version 0.1.0: plan C of the study of compositions
  (4 000 runs), plans A1 and A2 (20 seeds), `proxy_vs_control` (10 seeds) and a map of step
  7c2 (3 seeds), also with the settings of steps 7d and 7e (groups of members, metrics
  across cells, composition). In the manifest, only the date differs.
- On a synthetic experiment of 24 000 runs (plan C repeated in six cells, 3.84 million rows
  in `windows.csv`), with figures, groups of members and composition: 0.94 GB instead of
  5.86 GB, in about the same time (150 s and 143 s), with identical tables and figures.
- On small experiments (a few hundred runs), the memory is set by the libraries of the
  figures and hardly changes.
- Tests cover the iterator against the mapping, runs in another order and runs out of the
  plan given to `analyze`, missing runs, curves with empty windows, files out of order and
  the advice of the message, rows of other runs, and the memory taken: the test fails if the
  rows are gathered again.

## Alternatives considered

- **Keeping only the columns that the metrics read:** a smaller change in the reading, but
  every row would stay in memory, and metrics would have to declare their columns: the
  protocol `Metric`, and every extension that implements it, would change.
- **Reading the files of each run in `runs/`:** independent of the order of the rows, but
  five files to open for each run (120 000 for 24 000 runs), and the analysis would no longer
  rest on the gathered summaries that the user sees.
- **Reading the whole file when its rows are out of order:** tolerant, but two ways of reading
  to maintain, and the memory problem would return without a word.
- **pandas, or a database such as SQLite:** compact storage, but a new dependency or a new
  file to manage, for a need that one pass over the files meets.

## Consequences

- An analysis of 24 000 runs fits on a computer with 8 GB.
- The memory still grows with the number of runs: at its peak, about 36 MB for 1 000 runs of
  8 members in the synthetic experiment. Of what is kept from the runs, the summaries of the
  members are about half, the curves a third, the values of the metrics the rest.
- A file of `summary/` sorted in a spreadsheet and saved is refused instead of analysed.
- In `gasp_sim.analysis.files` (not part of the public API), `read_table` is replaced by
  `read_rows`, which reads row by row.

## Revisit when

- experiments of about 100 000 runs are needed (the summaries of the members would then have
  to be read in passes too); or
- the analysis needs the rows of several runs together for something else than the members.
