"""Definition of a model for the experiment layer (ADR-0016).

To run a model from a configuration file, the experiment layer needs to know, for that
model:

- its configuration schema (a subclass of :class:`~gasp_sim.config.schema.RunSettings`);
- how to build its registry of components, and which entry-point group advertises its
  installed plugins;
- how to build a simulation from a loaded configuration;
- the observation tables and summaries to record (ADR-0015);
- which values of the run summaries to show when a run ends (the *headline*);
- the metrics compared between the conditions of an experiment (ADR-0024);
- further checks of a loaded configuration that only the model can make, reported as
  warnings.

A :class:`ModelDefinition` gathers these. The model itself does not import the recording
layer, so its definition lives outside it, in the experiment layer.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gasp_sim.analysis.metrics import Metric, PeriodMean, RunValue
from gasp_sim.config.loader import ConfigIssue, LoadedConfig, load_config, parse_config
from gasp_sim.config.schema import RunSettings
from gasp_sim.core.simulation import Simulation
from gasp_sim.recording.tables import ObservationTable, SummaryTable
from gasp_sim.registry import Registry

__all__ = ["ModelDefinition"]


@dataclass(frozen=True, slots=True)
class ModelDefinition[S: RunSettings]:
    """Everything needed to load, build, run and record a model.

    Parameters
    ----------
    name : str
        Name of the model, shown to users.
    schema : type
        Configuration schema of the model.
    registry : callable
        Called without arguments; returns a new registry holding the built-in components
        and presets of the model.
    build : callable
        Called with a loaded configuration; returns the simulation of the model, which has
        not run yet.
    plugin_group : str or None
        Entry-point group in which installed packages advertise plugins of the model; they
        are loaded automatically. ``None`` if the model has none.
    tables : tuple of ObservationTable
        Observation tables to record (level ``full``).
    summaries : tuple of SummaryTable
        Summary tables to record (both levels).
    headline : tuple of (str, str)
        Values shown at the end of a run, as pairs (summary table, column). Each table must
        be a summary of the whole run that gives one row.
    checks : callable or None
        Called with a loaded configuration; returns further warnings, for example on
        settings that are valid one by one but make little sense together. It raises
        :class:`~gasp_sim.config.loader.ConfigError` for settings that are valid one by one
        but cannot work together.
    metrics : tuple of Metric
        Metrics compared between the conditions of an experiment (ADR-0024). Without
        metrics, every headline value is one.
    primary_metric : str or None
        Metric of the curves and distributions drawn first; by default the first metric.
    cell_metrics : tuple of str
        Metrics compared across the cells of a grid (table ``cells`` and the figures across
        cells, ADR-0025); each gives one value per run. By default the primary metric.

    Raises
    ------
    ValueError
        If a headline value does not name a column of a summary of the whole run, or a
        metric is invalid: its name is not unique or not made of lowercase letters, digits
        and ``_``, it reads a summary the model does not have, or the primary metric is
        not one of the metrics, or a metric across cells is not a metric with one value
        per run.
    """

    name: str
    schema: type[S]
    registry: Callable[[], Registry]
    build: Callable[[LoadedConfig[S]], Simulation]
    plugin_group: str | None = None
    tables: tuple[ObservationTable, ...] = ()
    summaries: tuple[SummaryTable, ...] = ()
    headline: tuple[tuple[str, str], ...] = ()
    checks: Callable[[LoadedConfig[S]], Sequence[ConfigIssue]] | None = None
    metrics: tuple[Metric, ...] = ()
    primary_metric: str | None = None
    cell_metrics: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Check the headline values and the metrics against the summaries."""
        columns = {
            summary.name: {column.name for column in summary.columns}
            for summary in self.summaries
            if summary.per == "run"
        }
        for table, column in self.headline:
            if column not in columns.get(table, set()):
                raise ValueError(
                    f"Headline value {table}.{column} of model {self.name!r} is not a column "
                    "of a summary of the whole run."
                )
        self._check_metrics()

    def _check_metrics(self) -> None:
        per = {summary.name: summary.per for summary in self.summaries}
        names: set[str] = set()
        for metric in self.metrics:
            where = f"Metric {metric.name!r} of model {self.name!r}"
            if re.fullmatch(r"[a-z][a-z0-9_]*", metric.name) is None:
                raise ValueError(f"{where}: a name is made of lowercase letters, digits and _.")
            if metric.name in names:
                raise ValueError(f"{where} is declared twice.")
            names.add(metric.name)
            for summary in metric.summaries:
                if summary not in per:
                    raise ValueError(f"{where} reads summary {summary!r}, which is not recorded.")
            if isinstance(metric, PeriodMean) and (
                per[metric.windows] != "window" or per[metric.run] != "run"
            ):
                raise ValueError(
                    f"{where}: {metric.windows!r} must be a summary per window and "
                    f"{metric.run!r} a summary of the whole run."
                )
        if self.primary_metric is not None and self.primary_metric not in names:
            raise ValueError(
                f"Primary metric {self.primary_metric!r} of model {self.name!r} is not one of "
                "its metrics."
            )
        grouped = {metric.name for metric in self.metrics if getattr(metric, "group", None)}
        for name in self.cell_metrics:
            if name not in names or name in grouped:
                raise ValueError(
                    f"Metric across cells {name!r} of model {self.name!r} is not one of its "
                    "metrics with one value per run."
                )

    def analysis_metrics(self) -> tuple[Metric, ...]:
        """Return the metrics of the analysis: those declared, or else the headline values."""
        if self.metrics:
            return self.metrics
        return tuple(
            RunValue(column, f"Column {column} of summary {table}.", table, column)
            for table, column in self.headline
        )

    def primary(self) -> str | None:
        """Return the name of the primary metric, or ``None`` without metric."""
        if self.primary_metric is not None:
            return self.primary_metric
        metrics = self.analysis_metrics()
        return metrics[0].name if metrics else None

    def across_cells(self) -> tuple[str, ...]:
        """Return the metrics compared across cells: those declared, or the primary one."""
        if self.cell_metrics:
            return self.cell_metrics
        primary = self.primary()
        return () if primary is None else (primary,)

    def new_registry(self) -> Registry:
        """Return a registry with the built-in components and the installed plugins.

        Raises
        ------
        gasp_sim.registry.PluginError
            If an installed plugin cannot be loaded.
        """
        registry = self.registry()
        if self.plugin_group is not None:
            registry.load_entry_points(self.plugin_group)
        return registry

    def load(
        self, path: str | Path, *, overrides: Sequence[Mapping[str, Any]] = ()
    ) -> LoadedConfig[S]:
        """Load and validate a configuration file of the model.

        ``overrides`` are settings merged over those of the file, in order, as if they had
        been written in it (:func:`~gasp_sim.config.loader.load_config`).

        Raises
        ------
        gasp_sim.config.loader.ConfigError
            If the file cannot be read or the configuration is invalid.
        gasp_sim.registry.PluginError
            If an installed plugin cannot be loaded.
        """
        return self._checked(
            load_config(path, self.schema, self.new_registry(), overrides=overrides)
        )

    def parse(
        self,
        text: str,
        *,
        origin: str = "<text>",
        base_dir: Path | None = None,
        overrides: Sequence[Mapping[str, Any]] = (),
    ) -> LoadedConfig[S]:
        """Validate a configuration of the model given as YAML text.

        Parameters are those of :func:`~gasp_sim.config.loader.parse_config`; the checks
        of the model are added, as by :meth:`load`.
        """
        return self._checked(
            parse_config(
                text,
                self.schema,
                self.new_registry(),
                origin=origin,
                base_dir=base_dir,
                overrides=overrides,
            )
        )

    def _checked(self, loaded: LoadedConfig[S]) -> LoadedConfig[S]:
        if self.checks is None:
            return loaded
        found = tuple(self.checks(loaded))
        return dataclasses.replace(loaded, warnings=(*loaded.warnings, *found))
