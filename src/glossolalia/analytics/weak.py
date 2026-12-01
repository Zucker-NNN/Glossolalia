"""Explainable weak-word scoring.

Inputs are read-only: card scheduling state, revlog errors, AI practice
results and an explicit user tag.  Nothing here writes to core.
"""

from __future__ import annotations

from dataclasses import dataclass, field

WEAK_TAG = "glossolalia::weak"


@dataclass(frozen=True)
class WeakWord:
    word: str
    note_id: int
    card_id: int
    deck_name: str
    score: int
    reasons: list[str] = field(default_factory=list)
    lapses: int = 0
    reps: int = 0
    again_recent: int = 0
    overdue_days: int = 0
    practice_attempts: int = 0
    practice_wrong: int = 0
    marked: bool = False


def score_weak_word(
    *,
    word: str,
    note_id: int,
    card_id: int,
    deck_name: str,
    reps: int,
    lapses: int,
    again_recent: int,
    overdue_days: int,
    practice_attempts: int = 0,
    practice_wrong: int = 0,
    marked: bool = False,
) -> WeakWord | None:
    reps = max(0, int(reps))
    lapses = max(0, int(lapses))
    again_recent = max(0, int(again_recent))
    overdue_days = max(0, int(overdue_days))
    practice_attempts = max(0, int(practice_attempts))
    practice_wrong = min(max(0, int(practice_wrong)), practice_attempts)
    if reps == 0 and practice_attempts == 0 and not marked:
        return None

    lapse_rate = lapses / max(1, reps)
    practice_rate = (practice_wrong / practice_attempts) if practice_attempts else 0.0
    score = (
        lapse_rate * 40
        + min(1.0, again_recent / 4) * 20
        + min(1.0, overdue_days / 14) * 15
        + practice_rate * 15
        + (10 if marked else 0)
    )
    score_int = int(round(max(0, min(100, score))))

    reasons: list[str] = []
    if marked:
        reasons.append("marked")
    if lapses >= 3:
        reasons.append(f"lapses:{lapses}")
    if again_recent >= 2:
        reasons.append(f"again_30d:{again_recent}")
    if overdue_days >= 7:
        reasons.append(f"overdue:{overdue_days}")
    if practice_attempts and practice_rate >= 0.5:
        reasons.append(f"practice:{practice_wrong}/{practice_attempts}")
    if not reasons:
        if reps < 3:
            reasons.append("low_reps")
        else:
            reasons.append("schedule")

    if score_int < 20 and not marked:
        return None
    return WeakWord(
        word=word,
        note_id=note_id,
        card_id=card_id,
        deck_name=deck_name,
        score=score_int,
        reasons=reasons,
        lapses=lapses,
        reps=reps,
        again_recent=again_recent,
        overdue_days=overdue_days,
        practice_attempts=practice_attempts,
        practice_wrong=practice_wrong,
        marked=marked,
    )
