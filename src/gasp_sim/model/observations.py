"""Observations published by the GASP model on the notification bus (ADR-0015).

Each observation is a frozen dataclass with a ``tick`` field; every other field carries a
description, and a unit when it has one. The model does not know how they are recorded:
the tables and summaries are declared in :mod:`gasp_sim.experiment.gasp`.

Agents, messages and windows are numbered from 0, as everywhere in the engine. Fields added
in a later step come last, so that the columns of earlier outputs keep their place.
"""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = [
    "AgentDescribed",
    "ClimateUpdated",
    "Consulted",
    "IntentionEnded",
    "MessagePosted",
    "MessageTypeDescribed",
    "ProxyEvaluated",
    "TaskEnded",
]


@dataclass(frozen=True, slots=True)
class AgentDescribed:
    """A member of the team, described at the first tick of the run."""

    tick: int
    agent: int = field(metadata={"description": "Member of the team, from 0."})
    psychological_safety: float = field(
        metadata={"description": "Psychological safety of the member.", "unit": "1"}
    )
    initial_impression: float | None = field(
        metadata={
            "description": (
                "Impression of the climate before the first consultation (perception "
                "'individual_memory'); empty when members perceive the climate of the team."
            ),
            "unit": "1",
        }
    )
    extraversion: float | None = field(
        metadata={
            "description": (
                "Extraversion of the member (Big Five), from 0 to 1; empty without personality "
                "profile ('fixed')."
            ),
            "unit": "1",
        }
    )
    agreeableness: float | None = field(
        metadata={
            "description": (
                "Agreeableness of the member (Big Five), from 0 to 1; empty without "
                "personality profile ('fixed')."
            ),
            "unit": "1",
        }
    )
    speak_propensity: float = field(
        metadata={
            "description": "Propensity of the member to speak up (0.5: neutral).",
            "unit": "1",
        }
    )
    proxy_sensitivity: float = field(
        metadata={
            "description": "Sensitivity of the member to the alert of the proxy (courage).",
            "unit": "1",
        }
    )
    reward_sensitivity: float = field(
        metadata={
            "description": (
                "Sensitivity of the member to the reward of the proxy (reinforcement)."
            ),
            "unit": "1",
        }
    )
    neuroticism: float | None = field(
        metadata={
            "description": (
                "Neuroticism of the member (Big Five), from 0 to 1; empty without personality "
                "profile ('fixed')."
            ),
            "unit": "1",
        }
    )
    fear_of_isolation: float = field(
        metadata={
            "description": (
                "Fear of the member of being isolated for what they say (0.5: average); it "
                "weighs the social risk of a message."
            ),
            "unit": "1",
        }
    )
    conscientiousness: float | None = field(
        metadata={
            "description": (
                "Conscientiousness of the member (Big Five), from 0 to 1; empty without "
                "personality profile ('fixed')."
            ),
            "unit": "1",
        }
    )
    work_diligence: float = field(
        metadata={
            "description": (
                "Diligence of the member at work (0.5: average); it lowers the risk that a "
                "task fails, and has no effect without tasks."
            ),
            "unit": "1",
        }
    )
    competence: float | None = field(
        metadata={
            "description": "Competence of the member at work, from 0 to 1; empty without tasks.",
            "unit": "1",
        }
    )


@dataclass(frozen=True, slots=True)
class Consulted:
    """A member consulted the team channel and decided whether to speak."""

    tick: int
    agent: int = field(metadata={"description": "Member who consulted the channel, from 0."})
    messages_read: int = field(
        metadata={"description": "Messages read at this consultation.", "unit": "message"}
    )
    read_minutes: int = field(
        metadata={
            "description": "Working minutes covered by the messages read, up to this tick.",
            "unit": "minute",
        }
    )
    observed_participation: float | None = field(
        metadata={
            "description": (
                "Other members who wrote among the messages read, divided by the number of "
                "other members; empty if nothing could be read (start of the run)."
            ),
            "unit": "1",
        }
    )
    perceived_climate: float = field(
        metadata={
            "description": (
                "Climate perceived at this consultation, after the reinforcement by the reward "
                "of the proxy, if any."
            ),
            "unit": "1",
        }
    )
    alert_seen: bool | None = field(
        metadata={
            "description": (
                "Whether the proxy gave its alert at this consultation (dog waiting); empty "
                "without proxy."
            )
        }
    )
    reward_seen: bool | None = field(
        metadata={
            "description": (
                "Whether the proxy gave its reward at this consultation (dog celebrating); "
                "empty without proxy."
            )
        }
    )
    reward_role: str | None = field(
        metadata={
            "description": (
                "'author' or 'bystander' at the consultation where the reward of an episode is "
                "applied to the member (author: wrote since the start of the episode); empty "
                "otherwise."
            )
        }
    )
    decision_climate: float = field(
        metadata={
            "description": (
                "Climate with which the member decided: the perceived climate, raised by "
                "courage when the alert is seen."
            ),
            "unit": "1",
        }
    )
    probability: float = field(
        metadata={
            "description": (
                "Probability of speaking at this consultation: the probability of expressing "
                "a message of social risk 0 (the one of every type in the article's speech "
                "model). A riskier type has a lower probability."
            ),
            "unit": "1",
        }
    )
    spoke: bool = field(metadata={"description": "Whether the member wrote at least one message."})
    pending_intentions: int = field(
        metadata={
            "description": "Intentions pending when the member decided.",
            "unit": "intention",
        }
    )
    messages_sent: int = field(
        metadata={"description": "Messages written at this consultation.", "unit": "message"}
    )
    gate_passed: bool | None = field(
        metadata={
            "description": (
                "Whether the member decided to speak, with the policy 'gate_then_choose' (true "
                "with no pending intention: nothing to say); empty with the other policies."
            )
        }
    )
    decision_fear: float = field(
        metadata={
            "description": (
                "Fear of isolation with which the member decided: their fear, lowered by the "
                "courage 'fear' when the alert is seen."
            ),
            "unit": "1",
        }
    )


@dataclass(frozen=True, slots=True)
class MessagePosted:
    """A message was written in the team channel; visible to others from the next tick."""

    tick: int
    message: int = field(metadata={"description": "Number of the message, from 0."})
    sender: int = field(metadata={"description": "Member who wrote it, from 0."})
    message_type: str = field(
        metadata={"description": "Type of message ('generic' in the article's speech model)."}
    )
    intention: int = field(
        metadata={"description": "Number of the intention expressed by the message, from 0."}
    )
    intention_age_hours: float = field(
        metadata={
            "description": (
                "Age of the intention when it was expressed: working hours since the "
                "consultation at which it appeared."
            ),
            "unit": "hour",
        }
    )
    reply_to: int | None = field(
        default=None,
        metadata={
            "description": (
                "Number of the message it answers, for an answer to a request for help; empty "
                "otherwise."
            )
        },
    )


@dataclass(frozen=True, slots=True)
class MessageTypeDescribed:
    """A message type of the run, described at the first tick."""

    tick: int
    message_type: str = field(metadata={"description": "Code of the type."})
    domain: str = field(
        metadata={
            "description": (
                "Domain of the type, for analyses: 'task', 'socio_emotional' or 'unspecified'."
            )
        }
    )
    source: str = field(
        metadata={"description": "Source of its intentions, by name ('always', 'rate'...)."}
    )
    lifetime: str = field(
        metadata={
            "description": "Lifetime of its intentions, by name ('consultation', 'hours'...)."
        }
    )
    social_risk: float = field(
        metadata={
            "description": "Social risk of its messages, from 0 (none) to 1.",
            "unit": "1",
        }
    )


@dataclass(frozen=True, slots=True)
class IntentionEnded:
    """An intention ended (expressed, expired, replaced, resolved), or was pending at the end.

    The tick is the consultation at which it ended; for an intention still pending, the end
    of the run (the first tick that was not executed).
    """

    tick: int
    intention: int = field(metadata={"description": "Number of the intention, from 0."})
    agent: int = field(metadata={"description": "Member who had it, from 0."})
    message_type: str = field(metadata={"description": "Type of message it would give."})
    domain: str = field(metadata={"description": "Domain of the type."})
    created_tick: int = field(
        metadata={
            "description": "Tick of the consultation at which it appeared.",
            "unit": "tick",
        }
    )
    status: str = field(
        metadata={
            "description": (
                "'expressed', 'expired' (lifetime over), 'replaced' (by a newer intention of "
                "the same type), 'resolved' (no point any more: the member is no longer "
                "blocked, the request has been answered, or the dog is no longer sad) or 'pending' "
                "(still pending at the end of the run)."
            )
        }
    )
    age_hours: float = field(
        metadata={
            "description": "Working hours from its appearance to its end.",
            "unit": "hour",
        }
    )
    missed_occasions: int = field(
        metadata={
            "description": (
                "Decisions at which it was pending and not expressed (occasions let pass)."
            ),
            "unit": "decision",
        }
    )
    message: int | None = field(
        metadata={"description": "Number of the message that expressed it; empty otherwise."}
    )
    alert_decisions: int | None = field(
        metadata={
            "description": (
                "Decisions at which it was pending while the member saw the alert of the "
                "proxy, including the one at which it was expressed; empty without proxy. "
                "Descriptive only: the alert comes when the climate is already low, so "
                "comparing with and without alert does not measure its effect; compare with "
                "the paired control condition."
            ),
            "unit": "decision",
        }
    )
    expressed_with_alert: bool | None = field(
        metadata={
            "description": (
                "Whether it was expressed at a consultation where the member saw the alert; "
                "empty if it was not expressed, or without proxy. Descriptive only (see "
                "'alert_decisions')."
            )
        }
    )


@dataclass(frozen=True, slots=True)
class ClimateUpdated:
    """The climate of the team was updated (at every tick with consultations)."""

    tick: int
    participation: float = field(
        metadata={
            "description": (
                "Members who wrote during the participation window ending with this tick, "
                "divided by the size of the team."
            ),
            "unit": "1",
        }
    )
    climate: float = field(
        metadata={"description": "Climate of the team after the update.", "unit": "1"}
    )


@dataclass(frozen=True, slots=True)
class ProxyEvaluated:
    """The proxy was evaluated (at every evaluation tick; never without proxy)."""

    tick: int
    state: str = field(
        metadata={
            "description": (
                "State of the proxy after the evaluation; for GASP 'napping', 'waiting' (sad) "
                "or 'celebrating' (happy)."
            )
        }
    )
    alert: bool = field(metadata={"description": "Whether the proxy gives its alert."})
    reward: bool = field(metadata={"description": "Whether the proxy gives its reward."})
    episode: int | None = field(
        metadata={
            "description": (
                "Number of the current episode, from 0 (an episode starts with each alert "
                "after a time without alert); empty before the first one."
            )
        }
    )
    active: bool = field(
        metadata={
            "description": (
                "Whether the proxy could react (false before it has observed a full window, "
                "or before 'start_after_hours')."
            )
        }
    )


@dataclass(frozen=True, slots=True)
class TaskEnded:
    """A task of a member, when it is completed or fails, or at the end of the run."""

    tick: int
    agent: int = field(metadata={"description": "Member who worked on the task."})
    task: int = field(
        metadata={
            "description": (
                "Number of the task in its list, from 0: the list of the team, or the "
                "member's own with the assignment 'individual'."
            )
        }
    )
    difficulty: float = field(metadata={"description": "Difficulty of the task.", "unit": "1"})
    gap: float = field(
        metadata={
            "description": (
                "Difficulty of the task minus competence of the member (positive: too hard "
                "for them)."
            ),
            "unit": "1",
        }
    )
    started_tick: int = field(
        metadata={"description": "Tick at which the member took the task, from 0.", "unit": "tick"}
    )
    status: str = field(
        metadata={
            "description": (
                "'completed', 'failed', or 'ongoing' (the member was still working on it at "
                "the end of the run)."
            )
        }
    )
    needed_hours: float = field(
        metadata={"description": "Hours of work the task needs, without blocking.", "unit": "hour"}
    )
    worked_hours: float = field(
        metadata={"description": "Hours of work done on the task.", "unit": "hour"}
    )
    blocked_tick: int | None = field(
        metadata={
            "description": "Tick at which the member became blocked; empty if they did not.",
            "unit": "tick",
        }
    )
    blocked_hours: float = field(
        metadata={"description": "Hours during which the member was blocked.", "unit": "hour"}
    )
    asked_tick: int | None = field(
        metadata={
            "description": (
                "Tick at which the blocked member asked for help; empty if they did not."
            ),
            "unit": "tick",
        }
    )
    hours_to_request: float | None = field(
        metadata={
            "description": (
                "Working hours from the blockage to the request for help; empty if the member "
                "did not ask."
            ),
            "unit": "hour",
        }
    )
    helped_tick: int | None = field(
        metadata={
            "description": (
                "Tick at which the blocked member read an answer that ended the blockage; empty "
                "otherwise (never blocked, or way out found alone)."
            ),
            "unit": "tick",
        }
    )
    helper: int | None = field(
        metadata={"description": "Member whose answer ended the blockage; empty otherwise."}
    )
    gap_after_help: float | None = field(
        metadata={
            "description": (
                "Gap that counts for the risk of failure once the answer is read; empty "
                "without help."
            ),
            "unit": "1",
        }
    )
    helping_hours: float = field(
        metadata={
            "description": (
                "Hours the member spent answering colleagues while this task was under way; "
                "the task did not progress meanwhile."
            ),
            "unit": "hour",
        }
    )
    distracted_hours: float = field(
        metadata={
            "description": (
                "Hours lost to the proxy while this task was under way (distraction); the task "
                "did not progress meanwhile."
            ),
            "unit": "hour",
        }
    )
