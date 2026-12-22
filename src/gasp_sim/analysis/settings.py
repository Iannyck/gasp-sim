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
      cell_metrics: [participation, speech_gini_per_consultation]   # compared across cells
      member_groups:                        # groups of members, by number (ADR-0027)
        introverts: [0, 1, 2, 3]
        colleagues: [4, 5, 6, 7]
      member_contrasts: [[introverts, colleagues]]   # gain of a group minus another's

Every setting is optional. The command ``gasp-sim analyze`` can change them afterwards,
with its options or a file of settings (``--settings``); the outputs then say that the
settings differ from those declared.
"""

from __future__ import annotations

import re
from typing import Literal, Self

from pydantic import Field, field_validator, model_validator

from gasp_sim.config.base import ConfigSection

__all__ = ["FIGURE_FORMATS", "AnalysisSettings"]

#: Formats in which figures can be written.
FIGURE_FORMATS = ("png", "svg", "pdf")

_NAME = re.compile(r"[a-z][a-z0-9_]*")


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

    cell_metrics: tuple[str, ...] | None = Field(
        default=None,
        description=(
            "With a grid: the metrics compared across cells (cells.csv, "
            "cell_differences.csv and the figures across cells), each with one value per "
            "run, such as [participation, speech_gini_per_consultation]. By default, those "
            "chosen by the model."
        ),
    )
    member_groups: dict[str, tuple[int, ...]] | None = Field(
        default=None,
        description=(
            "Groups of members, by number (from 0), such as {unchanged: [2, 3, 4, 5, 6, 7]}. "
            "With a reference cell, every group is compared between every cell and the "
            "reference cell (member_cell_differences.csv). Needs a model that describes "
            "its members. None by default: no table."
        ),
    )
    member_contrasts: tuple[tuple[str, str], ...] = Field(
        default=(),
        description=(
            "Pairs of groups of member_groups compared in every cell: the gain of the first "
            "group minus the gain of the second (member_group_differences.csv), such as "
            "[[introverts, colleagues]]. None by default."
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

    @field_validator("cell_metrics")
    @classmethod
    def _cell_metrics_are_distinct(cls, value: tuple[str, ...] | None) -> tuple[str, ...] | None:
        if value is None:
            return value
        if not value:
            raise ValueError("name at least one metric, or leave the setting out")
        repeated = sorted({name for name in value if value.count(name) > 1})
        if repeated:
            raise ValueError(f"metrics given twice: {', '.join(repeated)}")
        return value

    @field_validator("member_groups")
    @classmethod
    def _groups_are_valid(
        cls, value: dict[str, tuple[int, ...]] | None
    ) -> dict[str, tuple[int, ...]] | None:
        if value is None:
            return value
        if not value:
            raise ValueError("name at least one group, or leave the setting out")
        for name, members in value.items():
            if _NAME.fullmatch(name) is None:
                raise ValueError(
                    f"group {name!r}: a name is made of lowercase letters, digits and _, "
                    "starting with a letter"
                )
            if not members:
                raise ValueError(f"group {name!r} has no member")
            negative = [member for member in members if member < 0]
            if negative:
                raise ValueError(f"group {name!r}: members are numbered from 0, got {negative[0]}")
            repeated = sorted({member for member in members if members.count(member) > 1})
            if repeated:
                raise ValueError(
                    f"group {name!r}: members given twice: {', '.join(map(str, repeated))}"
                )
        return value

    @model_validator(mode="after")
    def _contrasts_name_groups(self) -> Self:
        groups = self.member_groups or {}
        seen: set[frozenset[str]] = set()
        for first, second in self.member_contrasts:
            for name in (first, second):
                if name not in groups:
                    known = ", ".join(groups) or "none"
                    raise ValueError(
                        f"member_contrasts: {name!r} is not a group of member_groups "
                        f"(groups: {known})"
                    )
            if first == second:
                raise ValueError(f"member_contrasts: {first!r} is compared with itself")
            pair = frozenset((first, second))
            if pair in seen:
                raise ValueError(f"member_contrasts: {first!r} and {second!r} are compared twice")
            seen.add(pair)
        return self
