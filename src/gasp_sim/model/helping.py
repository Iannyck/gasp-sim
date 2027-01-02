"""Help between members: who can answer, what it changes and costs (``help_model``, ODD 7.7).

A blocked member may ask for help in the team channel; colleagues who read the request may
answer (:mod:`gasp_sim.model.requests`). This module says who is able to answer, what the
answer changes for the one who asked, and the time it takes from the one who answers. The
article has no work: everything here is a modelling assumption of this project (ADR-0032).

With the only built-in component, ``more_competent``:

- any colleague **more competent** than the member who asks can answer;
- the answer ends the blockage when it is read, and brings the gap between the difficulty
  of the task and the competence of the member closer to that of the helper: it falls by
  ``gap_reduction`` times the difference between the two competences. The gap then counts
  for the risk of failure only, not for the work that remains;
- answering takes ``helping_hours`` of work from the helper.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Protocol, runtime_checkable

from pydantic import Field

from gasp_sim.config.base import ComponentParameters, Hours
from gasp_sim.registry import Component, ExtensionPoint, Registry

__all__ = [
    "HELP_MODEL",
    "HelpModel",
    "MoreCompetentHelp",
    "MoreCompetentParameters",
    "register_help_models",
]


@runtime_checkable
class HelpModel(Protocol):
    """Who can answer a request for help, and what the answer changes (``help_model``)."""

    def can_answer(self, *, helper: float, asker: float) -> bool:
        """Whether a member of competence ``helper`` can help one of competence ``asker``."""

    def gap_after_help(self, gap: float, *, helper: float, asker: float) -> float:
        """Return the gap of the task (difficulty minus competence) once the answer is read."""

    def helping_hours(self) -> float:
        """Return the working hours an answer takes from the helper."""


#: Extension point of the models of help.
HELP_MODEL: ExtensionPoint[HelpModel] = ExtensionPoint(
    "help_model",
    HelpModel,
    summary="Who can answer a request for help, what it changes and what it costs.",
)


class MoreCompetentParameters(ComponentParameters):
    """Any colleague more competent than the member who asks can answer."""

    gap_reduction: float = Field(
        default=0.5,
        ge=0,
        le=1,
        description=(
            "How much an answer reduces the gap of the task, as a share of the difference "
            "between the competences of the helper and of the member who asked (0: the "
            "answer only ends the blockage). It lowers the risk that the task fails."
        ),
    )
    helping_hours: Annotated[Hours, Field(ge=0)] = Field(
        default=0.25,
        description="Working hours an answer takes from the helper (0: free).",
    )


@dataclass(frozen=True, slots=True)
class MoreCompetentHelp:
    """Help from any more competent colleague (module docstring)."""

    gap_reduction: float = 0.5
    hours: float = 0.25

    def can_answer(self, *, helper: float, asker: float) -> bool:
        """Return whether the helper is strictly more competent."""
        return helper > asker

    def gap_after_help(self, gap: float, *, helper: float, asker: float) -> float:
        """Return ``gap - gap_reduction * (helper - asker)``."""
        return gap - self.gap_reduction * max(0.0, helper - asker)

    def helping_hours(self) -> float:
        """Return the hours taken from the helper."""
        return self.hours


def _more_competent(parameters: MoreCompetentParameters) -> MoreCompetentHelp:
    return MoreCompetentHelp(parameters.gap_reduction, parameters.helping_hours)


def register_help_models(registry: Registry) -> None:
    """Add the extension point ``help_model`` and its built-in component to ``registry``."""
    registry.add_extension_point(HELP_MODEL)
    registry.register(
        HELP_MODEL, Component("more_competent", MoreCompetentParameters, _more_competent)
    )
