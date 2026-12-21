"""Entry point of the ``gasp-sim`` command-line interface (ADR-0016).

Commands:

- ``gasp-sim validate CONFIG [--resolved]`` checks a configuration file and reports every
  error and warning; ``--resolved`` prints every setting, defaults included.
- ``gasp-sim run CONFIG [--output DIR] [--run-id ID]`` runs the model and records the run
  in a new directory inside ``DIR`` (``results`` by default).
- ``gasp-sim experiment EXPERIMENT [--output DIR] [--jobs N] [--resume DIR] [--dry-run]``
  runs every run of an experiment file (conditions, grid, seeds; ADR-0023) and records
  them in a new directory inside ``DIR``.
- ``gasp-sim analyze DIRECTORY [--baseline NAME] [--warmup-hours H] [--format FORMAT]
  [--figures/--no-figures]`` compares the conditions of a finished experiment (paired
  differences, intervals, curves, figures; ADR-0024) and writes the results in a new
  directory inside it.

Exit status: 0 on success; 1 if a configuration is invalid, a run fails, a run of an
experiment fails or an experiment cannot be analysed; 2 if the command itself is
mistyped. A command for the user interface (``ui``) will be added in a later step.

The commands only read their arguments and print results; the work is done by the
experiment layer (:func:`gasp_sim.experiment.single.run_single`,
:func:`gasp_sim.experiment.batch.run_experiment`,
:func:`gasp_sim.experiment.analyze.analyze_experiment`).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, NoReturn

import typer

from gasp_sim import __version__
from gasp_sim.analysis.core import AnalysisError, PairedRow
from gasp_sim.analysis.files import parse_value
from gasp_sim.analysis.metrics import Value
from gasp_sim.config.loader import ConfigError, LoadedConfig
from gasp_sim.experiment.analyze import ExperimentAnalysis, analyze_experiment
from gasp_sim.experiment.batch import (
    ExperimentError,
    RunOutcome,
    check_experiment,
    default_jobs,
    load_experiment,
    run_experiment,
)
from gasp_sim.experiment.definition import ModelDefinition
from gasp_sim.experiment.gasp import GASP
from gasp_sim.experiment.single import RunFailedError, run_single
from gasp_sim.recording.tables import format_value
from gasp_sim.registry import PluginError

__all__ = ["app", "default_model", "make_app"]

#: Directory of the results when ``--output`` is not given.
DEFAULT_OUTPUT = Path("results")


def default_model() -> ModelDefinition[Any]:
    """Return the definition of the GASP model."""
    return GASP


def make_app(model: Callable[[], ModelDefinition[Any]] = default_model) -> typer.Typer:
    """Create the command-line application for the model returned by ``model``.

    The model is obtained only when a command needs it, so that ``--help`` and
    ``--version`` always work.
    """
    application = typer.Typer(
        name="gasp-sim",
        help="Agent-based simulator of the spiral of silence and affective social proxies.",
        no_args_is_help=True,
        add_completion=False,
    )

    @application.callback()
    def main(
        version: Annotated[
            bool,
            typer.Option(
                "--version",
                callback=_version_callback,
                is_eager=True,
                help="Show the version and exit.",
            ),
        ] = False,
    ) -> None:
        """Run gasp-sim from the command line."""

    @application.command()
    def validate(
        config: Annotated[Path, typer.Argument(help="Configuration file (YAML).")],
        resolved: Annotated[
            bool,
            typer.Option("--resolved", help="Print every setting, defaults included."),
        ] = False,
    ) -> None:
        """Check a configuration file and report every error and warning."""
        loaded = _load(model(), config)
        if resolved:
            typer.echo(loaded.to_yaml(), nl=False)
        else:
            typer.echo(f"{config}: valid configuration.")

    @application.command()
    def run(
        config: Annotated[Path, typer.Argument(help="Configuration file (YAML).")],
        output: Annotated[
            Path,
            typer.Option(
                "--output",
                help="Directory in which a new directory is created for the run.",
            ),
        ] = DEFAULT_OUTPUT,
        run_id: Annotated[
            str | None,
            typer.Option(
                "--run-id",
                help="Name of the directory of the run (default: date, time and seed).",
            ),
        ] = None,
    ) -> None:
        """Run the model and record the run (tables, summaries, manifest)."""
        definition = model()
        loaded = _load(definition, config)
        try:
            result = run_single(definition, loaded, output, run_id=run_id)
        except RunFailedError as error:
            _fail(f"error: {error}\npartial results: {error.path}")
        except FileExistsError as error:
            # The message of the system differs from one system to another ("[Errno 17]
            # File exists", "[WinError 183] Cannot create a file..."): say it in our words.
            _fail(f"error: the directory of the run already exists: {error.filename}")
        except ValueError as error:
            _fail(f"error: {error}")
        typer.echo(f"results: {result.path}")
        for column, value in result.headline:
            typer.echo(f"  {column}: {format_value(value) if value is not None else '(none)'}")

    @application.command()
    def experiment(
        file: Annotated[Path, typer.Argument(help="Experiment file (YAML).")],
        output: Annotated[
            Path,
            typer.Option(
                "--output",
                help="Directory in which a new directory is created for the experiment.",
            ),
        ] = DEFAULT_OUTPUT,
        jobs: Annotated[
            int | None,
            typer.Option(
                "--jobs",
                min=1,
                help="Number of processes (default: the available processors but one).",
            ),
        ] = None,
        resume: Annotated[
            Path | None,
            typer.Option(
                "--resume",
                help=(
                    "Directory of an interrupted run of this experiment, to complete instead "
                    "of starting a new one."
                ),
            ),
        ] = None,
        dry_run: Annotated[
            bool,
            typer.Option("--dry-run", help="Check every configuration and show the plan only."),
        ] = False,
    ) -> None:
        """Run an experiment: conditions, grid and seeds around a configuration file."""
        definition = model()
        try:
            loaded = load_experiment(file)
            warnings = check_experiment(definition, loaded)
        except ExperimentError as error:
            _fail(str(error))
        for warning in warnings:
            typer.echo(f"warning: {warning}", err=True)
        plan = loaded.runs()
        settings = loaded.settings
        processes = jobs if jobs is not None else default_jobs()
        typer.echo(
            f"{file}: {len(plan)} runs = {_plural(len(loaded.cells), 'cell')} x "
            f"{_plural(len(settings.conditions), 'condition')} x "
            f"{_plural(len(loaded.seeds), 'seed')}"
        )
        if loaded.base_seed is not None:
            typer.echo(
                f"note: seed {loaded.base_seed} of {loaded.base_path.name} is replaced by the "
                "seeds of the experiment"
            )
        if dry_run:
            typer.echo("valid experiment; nothing was run (--dry-run).")
            return
        counter = iter(range(1, len(plan) + 1))

        def report(outcome: RunOutcome) -> None:
            state = "already completed" if outcome.previous else outcome.status
            line = f"[{next(counter)}/{len(plan)}] {outcome.run.run_id}: {state}"
            if outcome.error is not None:
                line += f" ({outcome.error})"
            typer.echo(line, err=outcome.status == "failed")

        typer.echo(f"processes: {processes}")
        try:
            result = run_experiment(
                definition, loaded, output, jobs=processes, resume=resume, on_run=report
            )
        except ExperimentError as error:
            _fail(str(error))
        typer.echo(f"results: {result.path}")
        typer.echo(
            f"  runs: {len(result.outcomes) - result.failed} completed "
            f"({result.previous} before resuming), {result.failed} failed"
        )
        if result.failed:
            raise typer.Exit(code=1)

    @application.command()
    def analyze(
        directory: Annotated[Path, typer.Argument(help="Directory of a finished experiment.")],
        baseline: Annotated[
            str | None,
            typer.Option(
                "--baseline",
                help="Condition the others are compared with (default: as declared in the "
                "experiment file, or its first condition).",
            ),
        ] = None,
        warmup_hours: Annotated[
            float | None,
            typer.Option(
                "--warmup-hours",
                min=0,
                help="Working hours excluded from the start of every run (default: as "
                "declared, or 0).",
            ),
        ] = None,
        figure_format: Annotated[
            str | None,
            typer.Option("--format", help="Format of the figures: png, svg or pdf."),
        ] = None,
        figures: Annotated[
            bool | None,
            typer.Option("--figures/--no-figures", help="Draw the figures or not."),
        ] = None,
        decline_start_hours: Annotated[
            float | None,
            typer.Option(
                "--decline-start-hours",
                min=0,
                help="Length of the start period of the decline, in working hours after the "
                "warm-up (default: as declared, or the first time window).",
            ),
        ] = None,
        reference_cell: Annotated[
            list[str] | None,
            typer.Option(
                "--reference-cell",
                metavar="AXIS=VALUE",
                help="With a grid: value of an axis of the cell the other cells are compared "
                "with; repeat for every axis that varies (default: as declared, or none).",
            ),
        ] = None,
        settings_file: Annotated[
            Path | None,
            typer.Option(
                "--settings",
                metavar="FILE",
                help="YAML file with settings of the section analysis: (groups of members, "
                "metrics across cells...), given after the runs; they replace those "
                "declared, and the options replace them.",
            ),
        ] = None,
    ) -> None:
        """Compare the conditions of a finished experiment: tables, figures, manifest."""
        definition = model()
        try:
            analysis = analyze_experiment(
                definition,
                directory,
                baseline=baseline,
                warmup_hours=warmup_hours,
                figures=figures,
                figure_format=figure_format,
                decline_start_hours=decline_start_hours,
                reference_cell=_axis_values(reference_cell),
                settings_file=settings_file,
            )
        except AnalysisError as error:
            _fail(f"error: {error}")
        _report(analysis)

    return application


def _axis_values(given: list[str] | None) -> dict[str, Value] | None:
    """Read the options ``--reference-cell AXIS=VALUE``; ``None`` without option."""
    if not given:
        return None
    values: dict[str, Value] = {}
    for item in given:
        axis, equals, text = item.partition("=")
        axis = axis.strip()
        if not equals or not axis:
            raise typer.BadParameter(
                f"write AXIS=VALUE, got {item!r}", param_hint="--reference-cell"
            )
        if axis in values:
            raise typer.BadParameter(f"{axis!r} is given twice", param_hint="--reference-cell")
        values[axis] = parse_value(text.strip())
    return values


def _report(analysis: ExperimentAnalysis) -> None:
    """Print where the analysis is and the paired differences of the primary metric."""
    result = analysis.result
    typer.echo(f"analysis: {analysis.path}")
    if analysis.settings_file is not None:
        typer.echo(f"settings from {analysis.settings_file} (a copy is in the analysis)")
    if analysis.changed:
        typer.echo(
            "note: settings changed after the runs (not as declared in the experiment file): "
            + ", ".join(analysis.changed)
        )
    typer.echo(
        f"  baseline: {result.baseline}; warm-up excluded: {result.warmup_hours:g} h "
        "(metrics per time window only)"
    )
    primary = analysis.primary_metric
    rows = [row for row in result.paired if row.metric == primary and row.group == ""]
    if rows:
        typer.echo(f"  {primary}, condition - baseline, 95 % Student interval:")
    for row in rows:
        typer.echo(f"    {_cell(analysis, row.cell)}{row.condition}: {_difference(row)}")
    if result.reference_cell is not None:
        typer.echo(
            f"  reference cell: {_cell(analysis, result.reference_cell).strip('[] ')}; "
            "every cell compared with it in cell_differences.csv"
        )
    groups = analysis.settings.member_groups
    if groups:
        written = [
            name
            for name in ("member_cell_differences", "member_group_differences")
            if name in analysis.tables
        ]
        typer.echo(
            f"  groups of members: {', '.join(groups)}"
            + (f"; compared in {', '.join(f'{name}.csv' for name in written)}" if written else "")
        )
    for note in analysis.notes:
        typer.echo(f"note: {note}")
    typer.echo(
        f"  tables: {len(analysis.tables)}; figures: {len(analysis.figures)} "
        f"({analysis.settings.figure_format if analysis.figures else 'none'})"
    )


def _cell(analysis: ExperimentAnalysis, cell: int) -> str:
    design = analysis.result.design
    if not design.grid:
        return ""
    values = ", ".join(
        f"{path}={value}" for path, value in zip(design.grid, design.cells[cell], strict=True)
    )
    return f"[cell {cell}: {values}] "


def _difference(row: PairedRow) -> str:
    summary = row.difference
    if summary.mean is None:
        return f"no pair ({row.excluded} left out)"
    text = f"{summary.mean:+.4f}"
    if summary.low is not None and summary.high is not None:
        text += f" [{summary.low:+.4f}, {summary.high:+.4f}]"
    # With a mean there is at least one pair, hence a share of pairs above the baseline.
    text += f", {_plural(summary.count, 'pair')}, {summary.positive_share or 0.0:.0%} above "
    text += "the baseline"
    if row.excluded:
        text += f", {row.excluded} left out"
    return text


def _version_callback(value: bool) -> None:
    """Print the version and exit when ``--version`` is given."""
    if value:
        typer.echo(f"gasp-sim {__version__}")
        raise typer.Exit()


def _load(definition: ModelDefinition[Any], config: Path) -> LoadedConfig[Any]:
    """Load a configuration file, print its warnings, or stop with its errors."""
    try:
        loaded = definition.load(config)
    except (ConfigError, PluginError) as error:
        _fail(str(error))
    for warning in loaded.warnings:
        typer.echo(f"warning: {warning}", err=True)
    return loaded


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _fail(message: str) -> NoReturn:
    typer.echo(message, err=True)
    raise typer.Exit(code=1)


#: The ``gasp-sim`` application (entry point declared in ``pyproject.toml``).
app = make_app()
