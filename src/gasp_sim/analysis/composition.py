"""The gain of each team related to its composition (ADR-0028).

The unit is the repetition: one team drawn, the same in every condition (same seed). For
every cell and every repetition:

- **descriptors of the team**, computed from the summary of the members of the baseline,
  once checked that every member has the same row in every condition (otherwise the team
  is left out and counted): for every column declared (``traits``), its mean, population
  standard deviation (the members are the whole team, not a sample), minimum, maximum,
  maximum minus mean and mean minus minimum;
- **responses**: for every metric declared, its level in the baseline and its gain in
  every other condition (condition minus baseline, the same values as the paired
  differences).

Then, in every cell, for every response:

- the **correlation** of each descriptor with the response, with a 95 % interval from
  Fisher's transformation;
- every declared **linear model**, fitted by ordinary least squares with an intercept and
  main effects only: coefficients in the unit of each descriptor and for one standard
  deviation of the descriptor between teams (sample standard deviation over the teams
  analysed), standard errors robust to heteroscedasticity (HC3), 95 % Student intervals
  with ``n - k - 1`` degrees of freedom, the variance inflation factor of each
  coefficient and the R² of the model. No p-value, no correction for multiple
  comparisons (ADR-0024).

A model that cannot be fitted (a descriptor constant over the teams, too few teams,
descriptors that depend linearly on each other) gives rows without values and a status
that says why. Descriptors related by more than |r| = 0.7 in the same model are fitted all
the same and named in a note: the threshold is a convention, and the inflation factors
show how much it matters.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from statistics import fmean
from typing import Literal

import numpy as np

from gasp_sim.analysis.core import AnalysisError, AnalysisResult, Design, RunInfo
from gasp_sim.analysis.groups import MemberData
from gasp_sim.analysis.metrics import Value
from gasp_sim.analysis.settings import DESCRIPTOR_STATISTICS, CompositionSettings
from gasp_sim.analysis.stats import CONFIDENCE, t_quantile

__all__ = [
    "RELATED",
    "CompositionResult",
    "CorrelationRow",
    "EffectRow",
    "Fit",
    "Team",
    "Teams",
    "compose",
    "correlation",
    "describe_teams",
    "descriptor_names",
    "fit",
]

#: Above this absolute correlation, two descriptors of the same model are named in a note.
RELATED = 0.7

type Comparison = Literal["level", "gain"]


def descriptor_names(traits: Sequence[str]) -> tuple[str, ...]:
    """Every descriptor of a team, in the order of the columns, then of the statistics."""
    return tuple(f"{trait}_{statistic}" for trait in traits for statistic in DESCRIPTOR_STATISTICS)


@dataclass(frozen=True, slots=True)
class Team:
    """One team: a cell and a repetition, with its descriptors and responses.

    Attributes
    ----------
    cell, repetition, seed : int
        Where the team is.
    same_traits : bool
        Whether every member has the same row in every condition; otherwise the team is
        left out of the correlations and models.
    descriptors : mapping
        Descriptors of the team, by name.
    levels : mapping
        Value of each response in the baseline (``None`` if missing).
    gains : mapping
        Gain of each response in each other condition, by ``(response, condition)``:
        condition minus baseline (``None`` if a run failed or has no value).
    """

    cell: int
    repetition: int
    seed: int
    same_traits: bool
    descriptors: Mapping[str, float]
    levels: Mapping[str, float | None]
    gains: Mapping[tuple[str, str], float | None]


@dataclass(frozen=True, slots=True)
class Teams:
    """The teams of an experiment, with the teams that could not be described.

    Attributes
    ----------
    teams : tuple of Team
        In the order of the cells, then of the repetitions.
    missing : int
        Repetitions whose run of the baseline failed: no descriptor.
    """

    teams: tuple[Team, ...]
    missing: int


@dataclass(frozen=True, slots=True)
class CorrelationRow:
    """Correlation of a descriptor with a response, in a cell.

    ``comparison`` is ``level`` (the response in the baseline, ``condition`` is the
    baseline and ``baseline`` is ``None``) or ``gain`` (condition minus baseline). ``r`` is
    Pearson's correlation over the teams kept; the interval comes from Fisher's
    transformation. ``status`` is ``ok`` or says why there is no value.
    """

    cell: int
    response: str
    comparison: Comparison
    condition: str
    baseline: str | None
    descriptor: str
    r: float | None
    low: float | None
    high: float | None
    teams: int
    status: str


@dataclass(frozen=True, slots=True)
class EffectRow:
    """One term of a linear model fitted in a cell.

    ``term`` is a descriptor or ``intercept``. ``coefficient`` is in the unit of the
    response per unit of the descriptor, with its HC3 standard error and 95 % interval
    (``low``, ``high``); ``per_sd`` (and ``per_sd_low``, ``per_sd_high``) is the same for
    one standard deviation of the descriptor between the teams (``None`` for the
    intercept); ``vif`` is the variance inflation factor of the descriptor; ``teams`` and
    ``excluded`` count the teams used and left out; ``status`` is ``ok`` or says why the
    model has no value.
    """

    cell: int
    model: str
    response: str
    comparison: Comparison
    condition: str
    baseline: str | None
    term: str
    coefficient: float | None
    standard_error: float | None
    low: float | None
    high: float | None
    per_sd: float | None
    per_sd_low: float | None
    per_sd_high: float | None
    vif: float | None
    teams: int
    excluded: int
    r_squared: float | None
    status: str


@dataclass(frozen=True, slots=True)
class CompositionResult:
    """Teams, correlations and models of an experiment, with what to note."""

    teams: Teams
    correlations: tuple[CorrelationRow, ...]
    effects: tuple[EffectRow, ...]
    notes: tuple[str, ...]


def describe_teams(
    design: Design,
    data: MemberData,
    result: AnalysisResult,
    traits: Sequence[str],
    responses: Sequence[str],
) -> Teams:
    """Describe every team of the experiment (ADR-0028).

    Raises
    ------
    AnalysisError
        If a column of ``traits`` is not a number for every member.
    """
    runs: dict[tuple[int, int], dict[str, RunInfo]] = {}
    for run in design.runs:
        runs.setdefault((run.cell, run.repetition), {})[run.condition] = run
    values: dict[tuple[str, str], float | None] = {
        (row.run.run_id, row.metric): row.value for row in result.run_values if row.group == ""
    }
    baseline = result.baseline
    teams: list[Team] = []
    missing = 0
    for (cell, repetition), found in sorted(runs.items()):
        reference = found.get(baseline)
        if reference is None or reference.run_id not in data.runs:
            missing += 1
            continue
        members = data.runs[reference.run_id][0]
        same = all(
            data.runs[run.run_id][0] == members
            for condition, run in found.items()
            if condition != baseline and run.run_id in data.runs
        )
        gains: dict[tuple[str, str], float | None] = {}
        for condition in design.conditions:
            if condition == baseline:
                continue
            other_run = found.get(condition)
            for response in responses:
                level = values.get((reference.run_id, response))
                other = None if other_run is None else values.get((other_run.run_id, response))
                gains[response, condition] = (
                    None if level is None or other is None else other - level
                )
        teams.append(
            Team(
                cell=cell,
                repetition=repetition,
                seed=reference.seed,
                same_traits=same,
                descriptors=_descriptors(members, traits, reference.run_id),
                levels={
                    response: values.get((reference.run_id, response)) for response in responses
                },
                gains=gains,
            )
        )
    return Teams(tuple(teams), missing)


def _descriptors(
    members: Mapping[Value, Mapping[str, Value]], traits: Sequence[str], run_id: str
) -> dict[str, float]:
    found: dict[str, float] = {}
    for trait in traits:
        numbers = []
        for member, row in members.items():
            value = row.get(trait)
            if isinstance(value, bool) or not isinstance(value, int | float) or math.isnan(value):
                raise AnalysisError(
                    f"composition: column {trait!r} of member {member} of run {run_id} is "
                    f"not a number (got {value!r})"
                )
            numbers.append(float(value))
        mean = fmean(numbers)
        found[f"{trait}_mean"] = mean
        found[f"{trait}_sd"] = math.sqrt(fmean((value - mean) ** 2 for value in numbers))
        found[f"{trait}_min"] = min(numbers)
        found[f"{trait}_max"] = max(numbers)
        found[f"{trait}_above_mean"] = max(numbers) - mean
        found[f"{trait}_below_mean"] = mean - min(numbers)
    return found


def compose(
    design: Design,
    data: MemberData,
    result: AnalysisResult,
    settings: CompositionSettings,
    responses: Sequence[str],
) -> CompositionResult:
    """Describe the teams, then compute the correlations and fit the models (ADR-0028)."""
    teams = describe_teams(design, data, result, settings.traits, responses)
    descriptors = descriptor_names(settings.traits)
    correlations: list[CorrelationRow] = []
    effects: list[EffectRow] = []
    notes: list[str] = []
    differ = sum(1 for team in teams.teams if not team.same_traits)
    if differ:
        notes.append(
            f"composition: {differ} team(s) left out because their members differ between "
            "conditions (not the same people)"
        )
    if teams.missing:
        notes.append(
            f"composition: {teams.missing} team(s) left out because the run of the "
            f"baseline ({result.baseline}) failed"
        )
    for cell in range(len(design.cells)):
        in_cell = [team for team in teams.teams if team.cell == cell]
        for response, comparison, condition, baseline, value in _responses(
            design, result.baseline, responses
        ):
            kept = [
                (team, found)
                for team in in_cell
                if team.same_traits and (found := value(team)) is not None
            ]
            outcome = np.array([found for _, found in kept], dtype=float)
            for descriptor in descriptors:
                column = np.array([team.descriptors[descriptor] for team, _ in kept], dtype=float)
                r, low, high, status = correlation(column, outcome)
                correlations.append(
                    CorrelationRow(
                        cell, response, comparison, condition, baseline, descriptor, r, low,
                        high, len(kept), status,
                    )
                )  # fmt: skip
            for model, terms in settings.models.items():
                matrix = np.array(
                    [[team.descriptors[term] for term in terms] for team, _ in kept], dtype=float
                ).reshape(len(kept), len(terms))
                fitted = fit(matrix, outcome, terms)
                excluded = len(in_cell) - len(kept)
                for term, estimate in fitted.terms():
                    effects.append(
                        EffectRow(
                            cell, model, response, comparison, condition, baseline, term,
                            *estimate, len(kept), excluded, fitted.r_squared, fitted.status,
                        )
                    )  # fmt: skip
                for first, second, r in fitted.related:
                    notes.append(
                        f"composition: model {model!r}, cell {cell}, {response} ({comparison}"
                        f"{'' if baseline is None else ' of ' + condition}): {first} and "
                        f"{second} are related (r = {r:+.2f}, above |r| = {RELATED}); see "
                        "their inflation factors"
                    )
    return CompositionResult(
        teams, tuple(correlations), tuple(effects), tuple(dict.fromkeys(notes))
    )


def _responses(
    design: Design, baseline: str, responses: Sequence[str]
) -> Iterator[tuple[str, Comparison, str, str | None, _Pick]]:
    for response in responses:
        yield response, "level", baseline, None, _Pick(response, None)
        for condition in design.conditions:
            if condition != baseline:
                yield response, "gain", condition, baseline, _Pick(response, condition)


@dataclass(frozen=True, slots=True)
class _Pick:
    """Read the level (``condition`` is ``None``) or a gain of a response from a team."""

    response: str
    condition: str | None

    def __call__(self, team: Team) -> float | None:
        if self.condition is None:
            return team.levels.get(self.response)
        return team.gains.get((self.response, self.condition))


def correlation(
    x: np.ndarray, y: np.ndarray
) -> tuple[float | None, float | None, float | None, str]:
    """Pearson's correlation with a 95 % interval from Fisher's transformation.

    Returns ``(r, low, high, status)``; ``status`` is ``ok`` or says why there is no value.
    """
    n = len(x)
    if n < 4:
        return None, None, None, "too few teams"
    if np.ptp(x) == 0:
        return None, None, None, "constant descriptor"
    if np.ptp(y) == 0:
        return None, None, None, "constant response"
    r = float(np.corrcoef(x, y)[0, 1])
    r = max(-1.0, min(1.0, r))
    if abs(r) == 1.0:
        return r, r, r, "ok"
    from scipy.special import ndtri

    half = float(ndtri(0.5 + CONFIDENCE / 2)) / math.sqrt(n - 3)
    z = math.atanh(r)
    return r, math.tanh(z - half), math.tanh(z + half), "ok"


#: Values of a term: coefficient, standard error, interval, the same per standard
#: deviation (coefficient and interval), inflation factor.
type _Estimate = tuple[
    float | None,
    float | None,
    float | None,
    float | None,
    float | None,
    float | None,
    float | None,
    float | None,
]


@dataclass(frozen=True, slots=True)
class Fit:
    """A linear model fitted by ordinary least squares, with HC3 standard errors.

    Attributes
    ----------
    names : tuple of str
        The descriptors, in the order of the columns.
    coefficients, standard_errors : tuple of float or None
        Intercept first, then the descriptors.
    sds : tuple of float or None
        Sample standard deviation of each descriptor over the teams.
    vifs : tuple of float or None
        Variance inflation factor of each descriptor.
    degrees_of_freedom : int
        ``n - k - 1``.
    r_squared : float or None
        Share of the variance of the response the model accounts for.
    status : str
        ``ok`` or why the model has no value.
    related : tuple
        Pairs of descriptors related by more than |r| = 0.7, with their correlation.
    """

    names: tuple[str, ...]
    coefficients: tuple[float | None, ...]
    standard_errors: tuple[float | None, ...]
    sds: tuple[float | None, ...]
    vifs: tuple[float | None, ...]
    degrees_of_freedom: int
    r_squared: float | None
    status: str
    related: tuple[tuple[str, str, float], ...] = ()

    def terms(self) -> Iterator[tuple[str, _Estimate]]:
        """Every term, intercept first, with its values."""
        quantile = t_quantile(self.degrees_of_freedom) if self.status == "ok" else None
        for index, name in enumerate(("intercept", *self.names)):
            coefficient = self.coefficients[index]
            error = self.standard_errors[index]
            low = high = None
            if coefficient is not None and error is not None and quantile is not None:
                low, high = coefficient - quantile * error, coefficient + quantile * error
            sd = None if index == 0 else self.sds[index - 1]
            per_sd, per_sd_low, per_sd_high = (
                None if value is None or sd is None else value * sd
                for value in (coefficient, low, high)
            )
            vif = None if index == 0 else self.vifs[index - 1]
            yield name, (coefficient, error, low, high, per_sd, per_sd_low, per_sd_high, vif)


def fit(x: np.ndarray, y: np.ndarray, names: Sequence[str]) -> Fit:
    """Fit ``y`` on the columns of ``x`` with an intercept: OLS, HC3, inflation factors.

    Parameters
    ----------
    x : ndarray
        One row per team, one column per descriptor.
    y : ndarray
        The response of each team.
    names : sequence of str
        Names of the columns of ``x``.
    """
    n, k = x.shape
    empty: tuple[None, ...] = (None,) * (k + 1)

    def failed(status: str) -> Fit:
        return Fit(tuple(names), empty, empty, (None,) * k, (None,) * k, 0, None, status)

    if n - k - 1 < 1:
        return failed("too few teams")
    constant = [name for name, column in zip(names, x.T, strict=True) if np.ptp(column) == 0]
    if constant:
        return failed(f"constant descriptor: {', '.join(constant)}")
    design = np.column_stack([np.ones(n), x])
    if np.linalg.matrix_rank(design) < k + 1:
        return failed("descriptors depend linearly on each other")
    inverse = np.linalg.inv(design.T @ design)
    beta = inverse @ design.T @ y
    residuals = y - design @ beta
    leverage = np.einsum("ij,jk,ik->i", design, inverse, design)
    if np.any(leverage >= 1 - 1e-12):
        return failed("a team has a leverage of 1 (HC3 undefined)")
    weights = (residuals / (1 - leverage)) ** 2
    covariance = inverse @ (design.T * weights) @ design @ inverse
    errors = np.sqrt(np.diag(covariance))
    total = float(np.sum((y - y.mean()) ** 2))
    r_squared = None if total == 0 else 1 - float(np.sum(residuals**2)) / total
    sds = tuple(float(np.std(column, ddof=1)) for column in x.T)
    related = tuple(
        (names[i], names[j], r)
        for i, j in combinations(range(k), 2)
        if abs(r := float(np.corrcoef(x[:, i], x[:, j])[0, 1])) > RELATED
    )
    return Fit(
        names=tuple(names),
        coefficients=tuple(float(value) for value in beta),
        standard_errors=tuple(float(value) for value in errors),
        sds=sds,
        vifs=tuple(_inflation(x, index) for index in range(k)),
        degrees_of_freedom=n - k - 1,
        r_squared=r_squared,
        status="ok",
        related=related,
    )


def _inflation(x: np.ndarray, index: int) -> float:
    """Variance inflation factor of a column: ``1 / (1 - R²)`` of it on the others."""
    others = np.delete(x, index, axis=1)
    if others.shape[1] == 0:
        return 1.0
    column = x[:, index]
    design = np.column_stack([np.ones(len(column)), others])
    beta, *_ = np.linalg.lstsq(design, column, rcond=None)
    residual = float(np.sum((column - design @ beta) ** 2))
    total = float(np.sum((column - column.mean()) ** 2))
    return math.inf if residual == 0 else total / residual
