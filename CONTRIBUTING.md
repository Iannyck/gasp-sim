# Contributing to gasp-sim

Thank you for your interest in gasp-sim. This guide explains how to set up a development
environment and the conventions the project follows. A full guide to writing extensions
(new behaviours, personalities, proxies or measures) will be added with the GASP model; in
the meantime, `examples/toy_chatter/extra_rules.py` is a complete example of a plugin
(see ADR-0014).

## Language

All code, comments, docstrings, documentation, commit messages and issues are in English.

## Development setup

The project uses [uv](https://docs.astral.sh/uv/) to manage dependencies; the lockfile
`uv.lock` is committed so that everyone works with the same versions. The development
Python version (3.14) is pinned in `.python-version`; uv installs it automatically if it
is missing.

```bash
git clone https://github.com/Iannyck/gasp-sim.git
cd gasp-sim
uv sync --extra dev --extra docs   # create .venv with all development dependencies
uv run pre-commit install          # run ruff and mypy before each commit
```

## Running the checks

These are the same checks as in continuous integration:

```bash
uv run ruff check .          # lint
uv run ruff format --check . # formatting
uv run mypy                  # static typing (strict)
uv run lint-imports          # layer rules between subpackages
uv run pytest --cov          # tests with coverage
uv run sphinx-build -W -b html docs docs/_build/html   # documentation
```

Property-based tests use Hypothesis. Locally they explore new examples on each run; in
continuous integration they are deterministic (`HYPOTHESIS_PROFILE=ci`).

Continuous integration runs the tests on Linux with Python 3.12 to 3.15, and on macOS and
Windows with Python 3.14; the other checks run on Linux only, as they do not depend on the
operating system.

## Conventions

- **Python ≥ 3.12** (development on 3.14), type annotations everywhere, NumPy-style
  docstrings for every public function and class, no `print` in library code (use
  `logging`).
- **Randomness:** never use the global `random` module or `np.random.seed`. Ask the stream
  provider for a named stream (see ADR-0002).
- **Layers:** the engine core (`gasp_sim.core`) depends only on NumPy; the model never
  imports the user-facing layers; only the figures (`gasp_sim.viz`) use matplotlib, and
  only the analysis (`gasp_sim.analysis`) uses scipy. These rules are checked by
  import-linter.
- **Studies:** the files of a study keep the meaning they had in the version used to run
  them. A new setting of the model is listed with its neutral value in
  `tests/studies/records.py`, and the records of `tests/studies/data` are never updated
  (see ADR-0030).
- **Model documentation:** every formula or modelling assumption in the code refers to the
  matching section of the ODD model specification. A changed assumption is written in the
  specification first, then implemented.

## Git workflow

- `main` always works. Work on a branch per feature and open a pull request.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/)
  (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`…).
- Versions follow [Semantic Versioning](https://semver.org/); notable changes go in
  `CHANGELOG.md`.

## Releasing

Releases are published on GitHub only (not on PyPI). For version X.Y.Z:

1. On a branch `release/X.Y.Z`, set the version in `pyproject.toml` and `CITATION.cff`
   (with `date-released`), run `uv lock`, and turn `[Unreleased]` of `CHANGELOG.md` into
   `[X.Y.Z] - date`, with a new empty `[Unreleased]` and the comparison links at the end.
   A test checks that these agree.
2. Open a pull request; merge it once continuous integration passes.
3. On GitHub, *Releases > Draft a new release*: create the tag `vX.Y.Z` on `main` when
   publishing, title *gasp-sim X.Y.Z*, paste the release notes.
4. Download the archive *Source code (zip)* of the release, unzip it, and check that
   `uv sync` and `uv run gasp-sim run examples/configs/article.yaml` work.
5. On a branch, set the version of `main` to the next development version, and remove
   `date-released` from `CITATION.cff`, so that runs made with later code do not record the
   version of the release. Use a number that `main` has not had yet (`0.2.0.dev1` after
   `0.2.0.dev0`): runs record it, and one number must not name two models.

**A published tag is never moved or deleted**, even to fix a mistake: a mistake is fixed
by a new version (for example 0.1.1). A rule on tags `v*` in the settings of the
repository can enforce it.

## Architecture decisions

Structural decisions are recorded as Architecture Decision Records in `docs/adr/`. An
accepted record is not rewritten: a decision that changes gets a new record that
supersedes the old one.
