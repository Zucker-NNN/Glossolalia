"""Daily learning metrics with an explicit, documented counting model.

Definitions:

* **answers**  – revlog rows (one per button press). Reschedules excluded.
* **cards**    – distinct card ids answered that day.
* **words**    – distinct note ids answered that day (a word = a note).
* **new_words** – distinct notes whose *first ever* answer falls in that day.
* **review_words** – words answered that day minus new_words.
* **correct**  – answers with ease > 1 (Again = wrong).
* **seconds**  – sum(revlog.time) / 1000 (answer time only).
* **accuracy** – correct / answers; None when answers == 0.

Day boundaries follow the core's collection day cut-off (``col.sched.day_cutoff``)
and assume a fixed 24h day length for *historical* buckets.  If the user
changes timezone or rollover hour, historical buckets keep the current
cut-off alignment; this limitation is documented and surfaced in the UI as
"按当前日切口径统计".
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

REVLOG_RESCHED = 4
SECONDS_PER_DAY = 86_400
MS_PER_DAY = SECONDS_PER_DAY * 1000


@dataclass(frozen=True)
class DayStat:
    day: int  # core day number (col.sched.today - n)
    date: date
    new_words: int = 0
    review_words: int = 0
    words: int = 0
    cards: int = 0
    answers: int = 0
    correct: int = 0
    seconds: int = 0

    @property
    def accuracy(self) -> float | None:
        return (self.correct / self.answers) if self.answers else None

    @property
    def minutes(self) -> float:
        return round(self.seconds / 60, 1)


@dataclass
class DailySeries:
    today: int
    days: list[DayStat] = field(default_factory=list)

    def totals(self) -> dict[str, int]:
        return {
            "new_words": sum(d.new_words for d in self.days),
            "review_words": sum(d.review_words for d in self.days),
            "words": sum(d.words for d in self.days),
            "cards": sum(d.cards for d in self.days),
            "answers": sum(d.answers for d in self.days),
            "correct": sum(d.correct for d in self.days),
            "seconds": sum(d.seconds for d in self.days),
        }

    def accuracy(self) -> float | None:
        totals = self.totals()
        return (totals["correct"] / totals["answers"]) if totals["answers"] else None


def day_for_timestamp(ts_ms: int, today: int, cutoff_secs: int) -> int:
    """Map a revlog timestamp to the core's day number under the current cut-off."""
    cutoff_ms = cutoff_secs * 1000
    offset = (cutoff_ms - ts_ms - 1) // MS_PER_DAY
    return today - int(offset)


def bucket_rows(
    rows: Sequence[tuple[int, int | None, int | None, int, int, int]],
    *,
    today: int,
    cutoff_secs: int,
    days: int,
    note_first_ms: dict[int, int] | None = None,
    base_date: date | None = None,
) -> DailySeries:
    """Group ``(ts_ms, cid, nid, ease, type, time_ms)`` rows into daily stats.

    ``nid`` may be ``None`` for cards deleted from the collection; such rows
    still count towards answers/accuracy but not towards word counts.
    ``note_first_ms`` maps note id -> first ever revlog timestamp (for new
    words).  When missing, the first timestamp inside the window is used.
    """
    base = base_date or date.today()
    days = max(1, min(730, days))
    start_day = today - days + 1
    buckets: dict[int, dict[str, Any]] = {}
    for day in range(start_day, today + 1):
        buckets[day] = {
            "words": set(),
            "cards": set(),
            "new_words": set(),
            "answers": 0,
            "correct": 0,
            "seconds_ms": 0,
        }
    first_seen = dict(note_first_ms or {})
    for ts, cid, nid, ease, kind, time_ms in rows:
        if kind == REVLOG_RESCHED:
            continue
        day = day_for_timestamp(ts, today, cutoff_secs)
        bucket = buckets.get(day)
        if bucket is None:
            continue
        bucket["answers"] = int(bucket["answers"]) + 1
        if ease > 1:
            bucket["correct"] = int(bucket["correct"]) + 1
        bucket["seconds_ms"] = int(bucket["seconds_ms"]) + max(0, int(time_ms))
        if cid is not None:
            cast_cards = bucket["cards"]
            assert isinstance(cast_cards, set)
            cast_cards.add(cid)
        if nid is not None:
            cast_words = bucket["words"]
            assert isinstance(cast_words, set)
            cast_words.add(nid)
            seen = first_seen.get(nid)
            if seen is None:
                first_seen[nid] = ts
                seen = ts
            if day_for_timestamp(seen, today, cutoff_secs) == day:
                cast_new = bucket["new_words"]
                assert isinstance(cast_new, set)
                cast_new.add(nid)

    stats: list[DayStat] = []
    for index, day in enumerate(range(start_day, today + 1)):
        bucket = buckets[day]
        words = bucket["words"]
        new_words = bucket["new_words"]
        cards = bucket["cards"]
        assert (
            isinstance(words, set)
            and isinstance(new_words, set)
            and isinstance(cards, set)
        )
        stats.append(
            DayStat(
                day=day,
                date=base - timedelta(days=today - day),
                new_words=len(new_words),
                review_words=max(0, len(words) - len(new_words)),
                words=len(words),
                cards=len(cards),
                answers=int(bucket["answers"]),
                correct=int(bucket["correct"]),
                seconds=int(bucket["seconds_ms"]) // 1000,
            )
        )
    return DailySeries(today=today, days=stats)


def streak_days(series: DailySeries) -> int:
    """Consecutive studied days ending today (or yesterday if today is empty)."""
    studied = [day.answers > 0 for day in series.days]
    if not studied:
        return 0
    index = len(studied) - 1
    if not studied[index]:
        index -= 1
    streak = 0
    while index >= 0 and studied[index]:
        streak += 1
        index -= 1
    return streak


def aggregate_weeks(series: DailySeries, weeks: int = 12) -> list[dict[str, Any]]:
    grouped: dict[date, dict[str, Any]] = {}
    for day in series.days:
        monday = day.date - timedelta(days=day.date.weekday())
        item = grouped.setdefault(
            monday,
            {
                "week_start": monday,
                "new_words": 0,
                "review_words": 0,
                "answers": 0,
                "correct": 0,
                "seconds": 0,
            },
        )
        item["new_words"] += day.new_words
        item["review_words"] += day.review_words
        item["answers"] += day.answers
        item["correct"] += day.correct
        item["seconds"] += day.seconds
    ordered = [grouped[key] for key in sorted(grouped)]
    return ordered[-weeks:]


def aggregate_months(series: DailySeries, months: int = 12) -> list[dict[str, Any]]:
    grouped: dict[tuple[int, int], dict[str, Any]] = {}
    for day in series.days:
        key = (day.date.year, day.date.month)
        item = grouped.setdefault(
            key,
            {
                "year": day.date.year,
                "month": day.date.month,
                "new_words": 0,
                "review_words": 0,
                "answers": 0,
                "correct": 0,
                "seconds": 0,
            },
        )
        item["new_words"] = int(item["new_words"]) + day.new_words
        item["review_words"] = int(item["review_words"]) + day.review_words
        item["answers"] = int(item["answers"]) + day.answers
        item["correct"] = int(item["correct"]) + day.correct
        item["seconds"] = int(item["seconds"]) + day.seconds
    ordered = [grouped[key] for key in sorted(grouped)]
    return ordered[-months:]
