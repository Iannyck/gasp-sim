"""Statistics of the analysis: means with Student intervals, log-odds, Gini coefficient.

**Intervals (ADR-0024).** The interval of a mean is ``mean ± t * sd / sqrt(n)``, where ``t`` is
the quantile of Student's distribution with ``n - 1`` degrees of freedom: the dispersion
is estimated from the same runs, and Student's distribution accounts for that, which
matters with few seeds (with 10 seeds, the normal approximation gives an interval 13 %
too narrow). For paired differences it is the interval of the paired t test.

In a simulation, an interval only measures the uncertainty due to the random draws (Monte
Carlo): how precisely the mean is known under the assumptions of the model, not whether
the effect exists in real teams. With enough runs, any difference, however small, has an
interval that excludes 0; read the size of the difference first.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import fmean, stdev

__all__ = ["CONFIDENCE", "MeanSummary", "gini", "logit", "summarize", "t_quantile"]

#: Confidence level of every interval.
CONFIDENCE = 0.95


def t_quantile(degrees_of_freedom: int, confidence: float = CONFIDENCE) -> float:
    """Return the two-sided quantile of Student's distribution.

    For example ``t_quantile(99)`` is about 1.984 and ``t_quantile(9)`` about 2.262.

    Raises
    ------
    ValueError
        If there is no degree of freedom.
    """
    if degrees_of_freedom < 1:
        raise ValueError(
            f"Student's distribution needs at least 1 degree of freedom, got {degrees_of_freedom}."
        )
    # scipy is imported here, not at the top: it takes time to load, and only the
    # analysis needs it.
    from scipy.special import stdtrit

    return float(stdtrit(degrees_of_freedom, 0.5 + confidence / 2))


@dataclass(frozen=True, slots=True)
class MeanSummary:
    """Mean of a sample, with its standard deviation and its Student interval.

    Attributes
    ----------
    count : int
        Number of values.
    mean : float or None
        Their mean; ``None`` without value.
    sd : float or None
        Their standard deviation (``n - 1`` in the denominator); ``None`` with fewer than
        two values.
    low, high : float or None
        Bounds of the interval of the mean; ``None`` with fewer than two values.
    positive_share : float or None
        Share of the values above 0 (for differences: of the pairs where the condition is
        above the baseline); ``None`` without value.
    """

    count: int
    mean: float | None
    sd: float | None
    low: float | None
    high: float | None
    positive_share: float | None


def summarize(values: Sequence[float]) -> MeanSummary:
    """Return the mean of ``values``, its standard deviation and its interval."""
    count = len(values)
    if count == 0:
        return MeanSummary(0, None, None, None, None, None)
    mean = fmean(values)
    positive = sum(value > 0 for value in values) / count
    if count == 1:
        return MeanSummary(1, mean, None, None, None, positive)
    sd = stdev(values)
    half = t_quantile(count - 1) * sd / math.sqrt(count)
    return MeanSummary(count, mean, sd, mean - half, mean + half, positive)


def logit(value: float) -> float | None:
    """Return the log-odds ``ln(p / (1 - p))`` of a proportion; ``None`` at 0 and 1.

    At 0 and 1 the log-odds are infinite. No correction is applied (it would need an
    arbitrary constant): such values are left out of the comparisons on this scale, and
    counted.
    """
    if not 0.0 < value < 1.0:
        return None
    return math.log(value / (1.0 - value))


def gini(values: Sequence[float]) -> float | None:
    """Return the Gini coefficient of ``values``; ``None`` if their mean is not positive.

    The mean absolute difference between two values, divided by twice the mean: 0 when
    every value is the same, ``(n - 1) / n`` when one member holds everything. There is no
    correction for small groups (with 8 members the maximum is 0.875).
    """
    count = len(values)
    if count == 0:
        return None
    mean = fmean(values)
    if mean <= 0:
        return None
    total = sum(abs(first - second) for first in values for second in values)
    return total / (2 * count * count * mean)
