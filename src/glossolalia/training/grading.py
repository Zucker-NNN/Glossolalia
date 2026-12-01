"""Deterministic grading rules for training exercises.

Rules are intentionally explicit (documented in EXERCISE_SYSTEM.md):

1. Normalise: lower-case, strip surrounding punctuation/quotes, collapse
   whitespace, remove leading articles? (no - that would hide errors).
2. Choice/context/matching/dialogue: exact normalised match against one of
   the accepted answers (or option letter for choice).
3. Fill/translation: exact match OR any alternative separated by ``|`` / ``/``.
4. Typo tolerance: for fill/translation only, if the normalised answer is at
   least 5 characters, one edit (Levenshtein distance <= 1) is accepted.
5. Matching: score is the fraction of correctly matched pairs; the exercise
   counts as correct only when every pair matches.
"""

from __future__ import annotations

import re
import string
import unicodedata

from glossolalia.training.models import Attempt, Exercise, ExerciseType

_PUNCT = string.punctuation + "“”‘’—–…"
_TRIM = re.compile(rf"^[{re.escape(_PUNCT)}\s]+|[{re.escape(_PUNCT)}\s]+$")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text or ""))
    text = text.casefold().strip()
    text = _TRIM.sub("", text)
    text = re.sub(r"\s+", " ", text)
    return text


def alternatives(answers: list[str]) -> list[str]:
    result: list[str] = []
    for answer in answers:
        for part in re.split(r"[|/]", str(answer)):
            value = normalize(part)
            if value and value not in result:
                result.append(value)
    return result


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a or not b:
        return max(len(a), len(b))
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        for j, cb in enumerate(b, start=1):
            insert = current[j - 1] + 1
            delete = previous[j] + 1
            replace = previous[j - 1] + (ca != cb)
            current.append(min(insert, delete, replace))
        previous = current
    return previous[-1]


def _match_text(answer: str, accepted: list[str], *, fuzzy: bool) -> bool:
    value = normalize(answer)
    if not value:
        return False
    if value in accepted:
        return True
    if fuzzy:
        for candidate in accepted:
            if len(candidate) >= 5 and levenshtein(value, candidate) <= 1:
                return True
    return False


def grade(exercise: Exercise, user_answer: str | list[str]) -> Attempt:
    answers = alternatives(exercise.answers)

    if exercise.type == ExerciseType.MATCHING:
        pairs = exercise.pairs
        chosen = user_answer if isinstance(user_answer, list) else [str(user_answer)]
        correct_count = 0
        for index, pair in enumerate(pairs):
            expected = normalize(pair[1])
            got = normalize(chosen[index]) if index < len(chosen) else ""
            if got == expected:
                correct_count += 1
        fraction = (correct_count / len(pairs)) if pairs else 0.0
        return Attempt(
            exercise=exercise,
            user_answer=chosen,
            correct=correct_count == len(pairs) and bool(pairs),
            score=fraction,
            feedback=f"{correct_count}/{len(pairs)} 组匹配正确",
        )

    text = user_answer if isinstance(user_answer, str) else " ".join(user_answer)
    value = normalize(text)
    if exercise.type in (ExerciseType.CHOICE, ExerciseType.CONTEXT):
        if len(value) == 1 and "a" <= value <= "z":
            index = ord(value) - ord("a")
            if 0 <= index < len(exercise.options):
                text = exercise.options[index]
                value = normalize(text)
        if value in answers:
            return Attempt(exercise, text, True, 1.0, "回答正确")
        return Attempt(
            exercise,
            text,
            False,
            0.0,
            f"正确答案：{exercise.answers[0] if exercise.answers else ''}",
        )

    fuzzy = exercise.type in (ExerciseType.FILL, ExerciseType.TRANSLATION)
    if _match_text(text, answers, fuzzy=fuzzy):
        return Attempt(exercise, text, True, 1.0, "回答正确")
    return Attempt(
        exercise,
        text,
        False,
        0.0,
        f"正确答案：{exercise.answers[0] if exercise.answers else ''}",
    )
