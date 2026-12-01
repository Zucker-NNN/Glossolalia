"""Explainable mastery estimate derived from the core's scheduling state.

The estimate NEVER changes scheduling.  It is a presentation-only score built
from interval, repetitions, lapses and ease factor.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

STAGE_NEW = "new"
STAGE_LEARNING = "learning"
STAGE_REVIEW = "review"
STAGE_FAMILIAR = "familiar"
STAGE_MASTERED = "mastered"


@dataclass(frozen=True)
class MasteryInfo:
    stage: str
    score: int
    due: bool
    interval_days: int
    reps: int
    lapses: int
    reasons: list[str] = field(default_factory=list)


def mastery_for_card(
    *,
    card_type: int,
    queue: int,
    interval: int = 0,
    reps: int = 0,
    lapses: int = 0,
    ease_factor: int = 2500,
    due: int = 0,
    today: int = 0,
) -> MasteryInfo:
    interval = max(0, int(interval))
    reps = max(0, int(reps))
    lapses = max(0, int(lapses))
    ease_factor = max(1300, int(ease_factor))
    is_due = int(card_type) == 2 and int(due) <= int(today)

    if int(card_type) == 0 and reps == 0:
        return MasteryInfo(STAGE_NEW, 5, False, interval, reps, lapses, ["new_card"])
    if int(card_type) in (1, 3) or int(queue) in (1, 3):
        score = min(35, 15 + min(20, reps * 4))
        return MasteryInfo(
            STAGE_LEARNING, score, False, interval, reps, lapses, ["learning_card"]
        )

    if interval >= 21 and lapses <= 2:
        stage = STAGE_MASTERED
    elif interval >= 7:
        stage = STAGE_FAMILIAR
    else:
        stage = STAGE_REVIEW

    interval_score = min(1.0, math.log1p(interval) / math.log1p(180)) * 60
    reps_score = min(1.0, reps / 12) * 20
    ease_score = max(0.0, min(1.0, (ease_factor - 1300) / 1200)) * 20
    lapse_penalty = min(30, lapses * 6)
    score = int(round(interval_score + reps_score + ease_score - lapse_penalty))
    score = max(0, min(100, score))
    reasons = [stage]
    if lapses:
        reasons.append(f"lapses={lapses}")
    if is_due:
        reasons.append("due")
    return MasteryInfo(stage, score, is_due, interval, reps, lapses, reasons)
