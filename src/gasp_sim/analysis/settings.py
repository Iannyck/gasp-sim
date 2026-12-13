"""Settings of the analysis of an experiment (ADR-0024, ADR-0026).

They are written in the experiment file, under ``analysis:``, so that they are declared
before the runs and archived with the results::

    analysis:
      baseline: control       # the condition the others are compared with
      warmup_hours: 5         # excluded from the start of every run, in every condition
      figures: true
      figure_format: png      # or svg, pdf
      decline_start_hours: 4  # start period of the decline, after the warm-up
      reference_cell: {climate_weight: 0}   # with a grid: cell the others are compared with

Every setting is optional. The command ``gasp-sim analyze`` can change them afterwards;
the outputs then say that the settings differ from those declared.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator

from gasp_sim.config.base import ConfigSection

__all__ = ["FIGURE_FORMATS", "AnalysisSettings"]

#: Formats in which figures can be written.
FIGURE_FORMATS = ("png", "svg", "pdf")


class AnalysisSettings(ConfigSection):
    """How an experiment is analysed: reference condition, warm-up and figures."""

    baseline: str | None = Field(
        default=None,
        description=(
            "Condition the others are compared with, run by run with the same seed; by "
            "default the first condition of the experiment."
        ),
    )
    warmup_hours: float = Field(
        default=0.0,
        ge=0,
        description=(
            "Working hours excluded from the start of every run, the same for every "
            "condition (warm-up); it must end where a time window of the summaries starts. "
            "Only measures computed per time window can exclude it."
        ),
    )
    figures: bool = Field(default=True, description="Whether figures are drawn.")
    figure_format: Literal["png", "svg", "pdf"] = Field(
        default="png", description="Format of the figures: png, svg or pdf."
    )
    decline_start_hours: float | None = Field(
        default=None,
        gt=0,
        description=(
            "Length of the start period of the metrics of change between the start and the "
            "end of a run (the decline of participation), in working hours after the "
            "warm-up; it must end where a time window starts. By default, the first time "
            "window. The end period does not change."
        ),
    )
    reference_cell: dict[str, str | int | float | bool] | None = Field(
        default=None,
        description=(
            "With a grid: the cell the other cells are compared with, by the value (or the "
            "label) of every axis that varies, such as {climate_weight: 0}. The analysis "
            "then writes cell_differences.csv. None by default: no table."
        ),
    )

    @field_validator("reference_cell")
    @classmethod
    def _reference_cell_names_an_axis(
        cls, value: dict[str, str | int | float | bool] | None
    ) -> dict[str, str | int | float | bool] | None:
        if value is not None and not value:
            raise ValueError("give the value of every axis of the grid that varies")
        return value
