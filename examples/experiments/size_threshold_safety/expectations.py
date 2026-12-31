"""Expected sizes of the plan of the study of size, threshold and safety.

This is NOT the simulator and it imports nothing from it. It evaluates the formulas of the
model specification (ODD 7.3 to 7.5 and 7.8) in expectation (a mean-field approximation):
no member speaks, the climate follows the expected participation. It gives the sizes
expected in the plan (``docs/explorations/size-threshold-safety-study-plan.md``), written
before any run of the study, so that anyone can compute them again::

    uv run python examples/experiments/size_threshold_safety/expectations.py

Approximations: at every cycle the speech of a member is its stationary probability given
the current climate; members speak independently of each other given their climates; the
initial impressions are all 0.5; traits are 0.5 unless stated (plan S draws them in the
study). The psychological safety of the teams comes from a generator of its own, unrelated
to the seeds of the study. Nothing is fitted to a result of the simulator.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

type Array = npt.NDArray[np.float64]

TEAMS = 2000
CYCLES = 160  # 10 days of 8 hours, one consultation every 30 minutes
RISKS = np.array([1.0, 1.0, 0.6, 0.3, 0.3, 0.1])  # social risk of the six message types
APPEARS = 1 - np.exp(-0.5 * 0.5)  # an intention of a type appears (0.5 per hour, 0.5 h)
DECISIONS = 4  # consultations at which an intention of 2 hours can be expressed
SIZES = (4, 8, 12)
THRESHOLDS = (0.25, 0.5, 0.75)


@dataclass(frozen=True)
class Frame:
    """Settings of the model that the expectations use; the defaults are frame P."""

    climate_weight: float = 2.0
    courage: float = 0.4
    inertia_hours: float = 16.0
    shared: bool = False


@dataclass(frozen=True)
class Expected:
    """Expected results of teams: speech of every member and exposure to the alert."""

    speech: Array
    exposure: float

    @property
    def team(self) -> Array:
        """Expected participation of every team."""
        return np.asarray(self.speech.mean(axis=1))


FRAMES = {
    "frame P": Frame(),
    "shared climate": Frame(shared=True),
    "inertia 4 h": Frame(inertia_hours=4),
    "climate weight 1": Frame(climate_weight=1),
    "climate weight 4": Frame(climate_weight=4),
    "courage 0.2": Frame(courage=0.2),
    "courage 0.8": Frame(courage=0.8),
}
#: Published results of the neutral team of plan A1 (report of the robustness study):
#: control, gain, exposure to the alert, effect of an anxious member on the others (P1).
PUBLISHED = {
    "frame P": (0.3358, 0.0631, 0.591, -0.0031),
    "shared climate": (0.3365, 0.0626, 0.590, -0.0029),
    "inertia 4 h": (0.3154, 0.0728, 0.614, -0.0044),
    "climate weight 1": (0.3606, 0.0278, 0.616, -0.0015),
    "climate weight 4": (0.2698, 0.1537, 0.535, -0.0065),
    "courage 0.2": (0.3358, 0.0341, 0.655, -0.0031),
    "courage 0.8": (0.3358, 0.1067, 0.497, -0.0031),
}
LAWS = {
    "same": (0.5, 0.5),
    "moderate": (0.25, 0.75),
    "article": (0.0, 1.0),
    "low mean": (0.05, 0.55),
    "high mean": (0.45, 0.95),
}


def speech(safety: Array, climate: Array, fear: Array, extraversion: Array, frame: Frame) -> Array:
    """Probability that each member writes at a consultation (stationary intentions)."""
    log_odds = (
        -1.27 + 2 * (safety - 0.5) + frame.climate_weight * (climate - 0.5) + (extraversion - 0.5)
    )
    express = 1 / (1 + np.exp(-(log_odds[..., None] - 2 * fear[..., None] * RISKS)))
    waits = (1 - APPEARS) * (1 - express)
    pending = APPEARS * sum(waits**age for age in range(DECISIONS))
    return np.asarray(1 - np.prod(1 - express * pending, axis=-1))


def fewer_than(needed: int, probabilities: Array) -> Array:
    """Probability that fewer than ``needed`` members of each team write."""
    teams, members = probabilities.shape
    count = np.zeros((teams, members + 1))
    count[:, 0] = 1
    for member in range(members):
        p = probabilities[:, [member]]
        writes = np.zeros_like(count)
        writes[:, 1:] = count[:, :-1] * p
        count = count * (1 - p) + writes
    return np.asarray(count[:, :needed].sum(axis=1))


def expect(
    safety: Array,
    frame: Frame,
    threshold: float | None = None,
    *,
    fear: Array | None = None,
    extraversion: Array | None = None,
    reward_sensitivity: Array | None = None,
    reward: float = 0.0,
) -> Expected:
    """Return the expected run of every team; without ``threshold``, the control condition."""
    neutral = np.full(safety.shape, 0.5)
    fear = neutral if fear is None else fear
    extraversion = neutral if extraversion is None else extraversion
    sensitivity = extraversion if reward_sensitivity is None else reward_sensitivity
    members = safety.shape[1]
    update = 1 - 2 ** (-0.5 / frame.inertia_hours)
    climate = neutral
    total = np.zeros(safety.shape)
    exposure = 0.0
    for _ in range(CYCLES):
        spoken = speech(safety, climate, fear, extraversion, frame)
        rewarded = np.zeros(safety.shape)
        if threshold is not None:
            # Agreeableness 0.5: the alert raises the climate by half of the weight.
            raised = np.minimum(1, climate + frame.courage * 0.5)
            alerted = speech(safety, raised, fear, extraversion, frame)
            needed = int(np.ceil(threshold * members))
            calm_to_sad = fewer_than(needed, spoken)
            sad_to_sad = fewer_than(needed, alerted)
            sad = (calm_to_sad / (1 - sad_to_sad + calm_to_sad))[:, None]
            exposure += float(sad.mean()) / CYCLES
            spoken = sad * alerted + (1 - sad) * spoken
            # One reward per episode; an author wrote at least once during the episode.
            ends = (1 - sad_to_sad)[:, None]
            author = 1 - (1 - alerted) ** (1 / np.maximum(ends, 1e-9))
            rewarded = sad * ends * author * reward * sensitivity
        total += spoken / CYCLES
        everyone = spoken.sum(axis=1, keepdims=True)
        observed = everyone / members if frame.shared else (everyone - spoken) / (members - 1)
        climate = climate + update * (observed - climate)
        climate = climate + rewarded * (1 - climate)
    return Expected(total, exposure)


def gini(values: Array) -> float:
    """Mean over the teams of the Gini coefficient of their members."""
    gaps = np.abs(values[:, :, None] - values[:, None, :]).mean(axis=(1, 2))
    return float((gaps / (2 * values.mean(axis=1))).mean())


def slope(x: Array, y: Array) -> float:
    """Slope of the least-squares line of ``y`` on ``x``."""
    return float(np.polyfit(x, y, 1)[0])


def with_anxious(safety: Array) -> Array:
    """Fear of isolation of teams whose member 0 is anxious (neuroticism 0.9)."""
    fear = np.full(safety.shape, 0.5)
    fear[:, 0] = 0.9
    return fear


def compare_with_published(draws: Array) -> None:
    """Teams of 8: expected values beside the results already published."""
    print("Teams of 8, threshold 0.5: expected / published")
    print(f"{'frame':18}{'control':>16}{'gain':>20}{'exposure':>16}{'P1':>20}")
    safety = draws[:, :8]
    for name, frame in FRAMES.items():
        control = expect(safety, frame)
        gasp = expect(safety, frame, 0.5)
        anxious = expect(safety, frame, fear=with_anxious(safety))
        found = (
            control.team.mean(),
            (gasp.team - control.team).mean(),
            gasp.exposure,
            (anxious.speech - control.speech)[:, 2:].mean(),
        )
        known = PUBLISHED[name]
        print(
            f"{name:18}{found[0]:8.3f} /{known[0]:6.3f}{found[1]:+11.4f} /{known[1]:+7.4f}"
            f"{found[2]:8.3f} /{known[2]:6.3f}{found[3]:+11.4f} /{known[3]:+7.4f}"
        )


def plan_t(draws: Array) -> None:
    """Dilution, gain by size and threshold, targeting."""
    print("\nPlan T (neutral teams; anxious: member 0)")
    for name, frame in FRAMES.items():
        control = {size: expect(draws[:, :size], frame) for size in SIZES}
        shared = {
            size: (
                expect(draws[:, :size], frame, fear=with_anxious(draws[:, :size])).speech
                - control[size].speech
            )[:, 1:4].mean()
            for size in SIZES
        }
        print(f"{name}: members 1 to 3 beside an anxious member, sizes 4, 8, 12:", end=" ")
        print(", ".join(f"{value:+.4f}" for value in shared.values()), end="; ")
        print(f"level 12 - 4: {control[12].team.mean() - control[4].team.mean():+.4f}")
        for threshold in THRESHOLDS:
            gains = {
                size: expect(draws[:, :size], frame, threshold).team - control[size].team
                for size in SIZES
            }
            mean = {size: float(gain.mean()) for size, gain in gains.items()}
            change = mean[12] - mean[4]
            tilt = slope(draws[:, :8].mean(axis=1), gains[8])
            print(
                f"  threshold {threshold}: gains "
                + ", ".join(f"{value:+.3f}" for value in mean.values())
                + f"; 12 - 4: {change:+.4f} ({change / mean[8]:+.0%} of the gain at 8)"
                + f"; slope at 8: {tilt:+.3f} ({0.2 * tilt / mean[8]:+.0%} of the gain per 0.2)"
            )


def plan_s(draws: Array) -> None:
    """Gain by distribution of the psychological safety."""
    print("\nPlan S: gain by distribution of safety")
    for name, frame in FRAMES.items():
        gains = {}
        for law, (low, high) in LAWS.items():
            safety = low + (high - low) * draws[:, :8]
            team = expect(safety, frame, 0.5).team - expect(safety, frame).team
            gains[law] = float(team.mean())
        mean = gains["high mean"] - gains["low mean"]
        spread = gains["article"] - gains["same"]
        print(f"{name}: " + ", ".join(f"{law} {gain:+.3f}" for law, gain in gains.items()))
        print(
            f"  high - low: {mean:+.4f} ({mean / gains['moderate']:+.0%} of moderate); "
            f"article - same: {spread:+.4f} ({spread / gains['same']:+.0%} of same)"
        )


def plan_r(draws: Array) -> None:
    """Gain of introverts and of their colleagues, by weight of the reinforcement."""
    print("\nPlan R (frame P): gains over the control condition")
    safety = draws[:, :8]
    cells = {
        "introverted": (0.2, None),
        "neutral": (0.5, None),
        "extraverted": (0.8, None),
        "extraverted, equal reward sensitivity": (0.8, 0.5),
    }
    for name, (value, same) in cells.items():
        extraversion = np.full(safety.shape, 0.2)
        extraversion[:, 4:] = value
        sensitivity = None if same is None else np.full(safety.shape, same)
        control = expect(safety, Frame(), extraversion=extraversion).speech
        print(f"{name} colleagues")
        for weight in (0.0, 0.05, 0.2):
            found = expect(
                safety,
                Frame(),
                0.5,
                extraversion=extraversion,
                reward_sensitivity=sensitivity,
                reward=weight,
            ).speech
            gain = found - control
            introverts, colleagues = gain[:, :4].mean(), gain[:, 4:].mean()
            print(
                f"  weight {weight:.2f}: introverts {introverts:+.3f}, colleagues "
                f"{colleagues:+.3f}, gap {colleagues - introverts:+.3f}; Gini "
                f"{gini(found) - gini(control):+.3f}"
            )


def main() -> None:
    """Print the expectations of the plan."""
    draws = np.random.default_rng(0).random((TEAMS, 12))
    neutral = np.array([0.5])
    benchmark = speech(neutral, neutral, neutral, neutral, Frame())[0]
    print(f"Average member, neutral climate: {benchmark:.4f} (benchmark of ADR-0022: 0.3783)\n")
    compare_with_published(draws)
    plan_t(draws)
    plan_s(draws)
    plan_r(draws)


if __name__ == "__main__":
    main()
