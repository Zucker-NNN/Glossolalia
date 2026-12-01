"""Learning analytics built on the core's revlog/cards (read-only).

Counting definitions live in :mod:`glossolalia.analytics.metrics`.  No method
writes to the collection; AI practice results never enter the core's
scheduling data.
"""

from __future__ import annotations

import html
import logging
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, cast

from anki.collection import Collection
from glossolalia.analytics import metrics
from glossolalia.analytics.mastery import mastery_for_card
from glossolalia.analytics.weak import WEAK_TAG, WeakWord, score_weak_word
from glossolalia.config.settings import AppSettings
from glossolalia.services.collection_service import CollectionService

log = logging.getLogger("glossolalia.services.analytics")

REVLOG_RESCHED = 4
_TAG_RE = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class TodayStats:
    studied: int
    seconds: int
    reviews: int
    new_words: int
    again: int

    @property
    def minutes(self) -> float:
        return round(self.seconds / 60, 1)


@dataclass(frozen=True)
class Activity:
    timestamp_ms: int
    word: str
    rating: int
    kind: str
    note_id: int = 0


@dataclass(frozen=True)
class DayPoint:
    day: date
    count: int


class AnalyticsService:
    def __init__(self, collection: CollectionService, settings_provider=None) -> None:
        self._collection = collection
        self._settings_provider = settings_provider or AppSettings

    @property
    def col(self) -> Collection:
        return self._collection.col

    # Core queries ------------------------------------------------------
    def _cutoff(self) -> int:
        try:
            cutoff = int(self.col.sched.day_cutoff)
        except Exception:  # pragma: no cover - defensive
            import time

            cutoff = int(time.time()) + 86400
        return cutoff or int(__import__("time").time()) + 86400

    def series(self, days: int = 30) -> metrics.DailySeries:
        days = max(1, min(730, days))
        today = int(self.col.sched.today)
        cutoff = self._cutoff()
        start_ms = (cutoff - days * metrics.SECONDS_PER_DAY) * 1000
        rows = self.col.db.all(
            """
            select r.id, r.cid, c.nid, r.ease, r.type, r.time
            from revlog r
            left join cards c on c.id = r.cid
            where r.id >= ?
            order by r.id
            """,
            start_ms,
        )
        note_first: dict[int, int] = {
            int(row[0]): int(row[1])
            for row in self.col.db.all(
                """
                select c.nid, min(r.id)
                from revlog r
                join cards c on c.id = r.cid
                where c.nid in (
                    select distinct c2.nid from revlog r2
                    join cards c2 on c2.id = r2.cid
                    where r2.id >= ?
                )
                group by c.nid
                """,
                start_ms,
            )
        }
        return metrics.bucket_rows(
            [tuple(row) for row in rows],
            today=today,
            cutoff_secs=cutoff,
            days=days,
            note_first_ms={int(k): int(v) for k, v in note_first.items()},
        )

    def today_stats(self) -> metrics.DayStat:
        return self.series(1).days[-1]

    def today(self) -> TodayStats:
        day = self.today_stats()
        return TodayStats(
            studied=day.words,
            seconds=day.seconds,
            reviews=day.review_words,
            new_words=day.new_words,
            again=max(0, day.answers - day.correct),
        )

    def pending_global(self) -> tuple[int, int, int]:
        """全部卡组的待办数（新卡 / 学习中 / 待复习），尊重每日上限。"""
        try:
            tree = self.col.sched.deck_due_tree()
        except Exception:  # pragma: no cover - defensive
            return (0, 0, 0)
        if tree is None:
            return (0, 0, 0)
        return (int(tree.new_count), int(tree.learn_count), int(tree.review_count))

    def pending(self) -> tuple[int, int, int]:
        queued = cast(Any, self.col.sched).get_queued_cards(fetch_limit=0)
        return (
            int(queued.new_count),
            int(queued.learning_count),
            int(queued.review_count),
        )

    def streak(self) -> int:
        return metrics.streak_days(self.series(365))

    # Trends ------------------------------------------------------------
    def weekly(self, weeks: int = 12) -> list[dict[str, Any]]:
        return metrics.aggregate_weeks(self.series(weeks * 7), weeks)

    def monthly(self, months: int = 12) -> list[dict[str, Any]]:
        return metrics.aggregate_months(self.series(months * 31), months)

    def week_totals(self) -> dict[str, int]:
        series = self.series(7)
        return {key: int(value) for key, value in series.totals().items()}

    def month_totals(self) -> dict[str, int]:
        series = self.series(31)
        return {key: int(value) for key, value in series.totals().items()}

    # Goals -------------------------------------------------------------
    def goals_progress(self) -> dict[str, dict[str, Any]]:
        goals = self._settings_provider()
        today = self.today_stats()
        week = self.week_totals()
        return {
            "new_words": {"done": today.new_words, "goal": goals.daily_new_goal},
            "review_words": {
                "done": today.review_words,
                "goal": goals.daily_review_goal,
            },
            "minutes": {
                "done": round(today.seconds / 60),
                "goal": goals.daily_minutes_goal,
            },
            "week_words": {"done": week["words"], "goal": goals.weekly_goal},
        }

    # Deck stats --------------------------------------------------------
    def deck_stats(self, days: int = 30) -> list[dict[str, Any]]:
        today = int(self.col.sched.today)
        cutoff = self._cutoff()
        start_ms = (cutoff - days * metrics.SECONDS_PER_DAY) * 1000
        counts = {
            int(did): row
            for did, row in (
                (r[0], r)
                for r in self.col.db.all(
                    """
                    select did, count(), sum(type = 0), sum(type in (1, 3)),
                           sum(type = 2), sum(type = 2 and due <= ?)
                    from cards group by did
                    """,
                    today,
                )
            )
        }
        accuracy: dict[int, tuple[int, int]] = {}
        for did, answers, correct in self.col.db.all(
            """
            select c.did, count(), sum(r.ease > 1)
            from revlog r join cards c on c.id = r.cid
            where r.id >= ? and r.type != ?
            group by c.did
            """,
            start_ms,
            REVLOG_RESCHED,
        ):
            accuracy[int(did)] = (int(answers or 0), int(correct or 0))
        names = {int(deck.id): deck.name for deck in self.col.decks.all_names_and_ids()}
        result: list[dict[str, object]] = []
        for did, name in sorted(names.items(), key=lambda item: item[1].lower()):
            row = counts.get(did)
            total = int(row[1]) if row else 0
            if total == 0:
                continue
            answers, correct = accuracy.get(did, (0, 0))
            result.append(
                {
                    "deck_id": did,
                    "name": name,
                    "cards": total,
                    "new": int(row[2] or 0),
                    "learning": int(row[3] or 0),
                    "review": int(row[4] or 0),
                    "due": int(row[5] or 0),
                    "answers": answers,
                    "accuracy": (correct / answers) if answers else None,
                }
            )
        return result

    # Mastery -----------------------------------------------------------
    def mastery_distribution(self) -> dict[str, int]:
        today = int(self.col.sched.today)
        distribution = {
            "new": 0,
            "learning": 0,
            "review": 0,
            "familiar": 0,
            "mastered": 0,
            "due": 0,
        }
        for ctype, queue, ivl, reps, lapses, factor, due in self.col.db.all(
            "select type, queue, ivl, reps, lapses, factor, due from cards"
        ):
            info = mastery_for_card(
                card_type=int(ctype),
                queue=int(queue),
                interval=int(ivl or 0),
                reps=int(reps or 0),
                lapses=int(lapses or 0),
                ease_factor=int(factor or 2500),
                due=int(due or 0),
                today=today,
            )
            distribution[info.stage] += 1
            if info.due:
                distribution["due"] += 1
        return distribution

    def mastery_scores(self, limit: int = 2000) -> list[dict[str, object]]:
        """Per-word mastery for the vocabulary page (bounded read)."""
        today = int(self.col.sched.today)
        rows = self.col.db.all(
            """
            select c.id, c.nid, c.type, c.queue, c.ivl, c.reps, c.lapses, c.factor, c.due, n.flds
            from cards c join notes n on n.id = c.nid
            order by c.ivl desc limit ?
            """,
            limit,
        )
        result: list[dict[str, object]] = []
        for cid, nid, ctype, queue, ivl, reps, lapses, factor, due, flds in rows:
            info = mastery_for_card(
                card_type=int(ctype),
                queue=int(queue),
                interval=int(ivl or 0),
                reps=int(reps or 0),
                lapses=int(lapses or 0),
                ease_factor=int(factor or 2500),
                due=int(due or 0),
                today=today,
            )
            word = html.unescape(_TAG_RE.sub(" ", str(flds).split("\x1f")[0])).strip()
            result.append(
                {
                    "card_id": int(cid),
                    "note_id": int(nid),
                    "word": word,
                    "stage": info.stage,
                    "score": info.score,
                    "due": info.due,
                    "interval": info.interval_days,
                }
            )
        return result

    # Weak words --------------------------------------------------------
    def weak_words(
        self,
        limit: int = 20,
        *,
        practice_stats: dict[str, tuple[int, int]] | None = None,
    ) -> list[WeakWord]:
        today = int(self.col.sched.today)
        cutoff = self._cutoff()
        start_ms = (cutoff - 30 * metrics.SECONDS_PER_DAY) * 1000
        again = {
            int(cid): int(count)
            for cid, count in self.col.db.all(
                "select cid, count() from revlog where ease = 1 and id >= ? group by cid",
                start_ms,
            )
        }
        practice = practice_stats or {}
        rows = self.col.db.all(
            """
            select c.id, c.nid, c.ivl, c.reps, c.lapses, c.factor, c.due, c.did,
                   c.type, n.flds, n.tags
            from cards c join notes n on n.id = c.nid
            where c.reps > 0 or c.type = 0 or n.tags like ?
            """,
            f"%{WEAK_TAG}%",
        )
        decks = {int(d.id): d.name for d in self.col.decks.all_names_and_ids()}
        words: list[WeakWord] = []
        for cid, nid, ivl, reps, lapses, factor, due, did, ctype, flds, tags in rows:
            word = html.unescape(_TAG_RE.sub(" ", str(flds).split("\x1f")[0])).strip()
            if not word:
                continue
            marked = WEAK_TAG in str(tags)
            attempts, wrong = practice.get(word.casefold(), (0, 0))
            overdue = max(0, today - int(due or 0)) if int(ctype) == 2 else 0
            candidate = score_weak_word(
                word=word,
                note_id=int(nid),
                card_id=int(cid),
                deck_name=decks.get(int(did), ""),
                reps=int(reps or 0),
                lapses=int(lapses or 0),
                again_recent=again.get(int(cid), 0),
                overdue_days=overdue,
                practice_attempts=attempts,
                practice_wrong=wrong,
                marked=marked,
            )
            if candidate is not None:
                words.append(candidate)
        words.sort(
            key=lambda item: (item.score, item.lapses, item.again_recent), reverse=True
        )
        return words[: max(1, limit)]

    # Recent activity ---------------------------------------------------
    def today_note_ids(self, limit: int = 200) -> list[int]:
        """今天（按内核日切）接触过的笔记 id，最近的在前。"""
        try:
            day_start_ms = (self._cutoff() - 86400) * 1000
            rows = self.col.db.all(
                """
                select c.nid, max(r.id) as last
                from revlog r
                join cards c on c.id = r.cid
                where r.id >= ?
                group by c.nid
                order by last desc
                limit ?
                """,
                day_start_ms,
                limit,
            )
        except Exception:  # pragma: no cover - defensive
            return []
        return [int(row[0]) for row in rows]

    def recent_activity(self, limit: int = 8) -> list[Activity]:
        rows = self.col.db.all(
            """
            select r.id, r.ease, r.type, n.id, n.flds
            from revlog r
            join cards c on c.id = r.cid
            join notes n on n.id = c.nid
            order by r.id desc limit ?
            """,
            limit,
        )
        activities: list[Activity] = []
        for ts, ease, kind, nid, flds in rows:
            word = html.unescape(_TAG_RE.sub(" ", str(flds).split("\x1f")[0])).strip()
            activities.append(
                Activity(
                    timestamp_ms=int(ts),
                    word=word or "—",
                    rating=int(ease),
                    kind={0: "learn", 1: "review", 2: "relearn"}.get(
                        int(kind), "other"
                    ),
                    note_id=int(nid),
                )
            )
        return activities

    # Legacy helpers ----------------------------------------------------
    def daily_series(self, days: int = 7) -> list[DayPoint]:
        return [
            DayPoint(day=item.date, count=item.answers)
            for item in self.series(days).days
        ]

    def totals(self) -> dict[str, int]:
        words = int(self.col.note_count())
        reviewed = int(
            self.col.db.scalar(
                "select count() from revlog where type != ?", REVLOG_RESCHED
            )
            or 0
        )
        return {"words": words, "reviews": reviewed}
