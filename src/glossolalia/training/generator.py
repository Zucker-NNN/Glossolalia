"""Offline exercise generation (deterministic) and AI-result mapping."""

from __future__ import annotations

import random
import re
from typing import Any

from glossolalia.ai.schemas import WordInfo
from glossolalia.config.i18n import tr
from glossolalia.training.models import Exercise, ExerciseSet, ExerciseType

BLANK = "____"


def _meaning(word: WordInfo) -> str:
    return word.meaning.strip() or "（暂无释义）"


def _distractors(
    target: WordInfo,
    pool: list[WordInfo],
    count: int,
    rng: random.Random,
    *,
    by_meaning: bool,
) -> list[str]:
    candidates = []
    for item in pool:
        if item.word.casefold() == target.word.casefold():
            continue
        value = _meaning(item) if by_meaning else item.word
        if value and value not in candidates:
            candidates.append(value)
    rng.shuffle(candidates)
    return candidates[:count]


def _choice(target: WordInfo, pool: list[WordInfo], rng: random.Random) -> Exercise:
    options = [target.word] + _distractors(target, pool, 3, rng, by_meaning=False)
    rng.shuffle(options)
    return Exercise(
        type=ExerciseType.CHOICE,
        word=target.word,
        prompt=tr("training.prompt.choice", meaning=_meaning(target)),
        options=options,
        answers=[target.word],
        explanation=target.word + "：" + _meaning(target),
    )


def _fill(target: WordInfo, rng: random.Random) -> Exercise:
    sentence = target.examples[0] if target.examples else ""
    if sentence:
        pattern = re.compile(re.escape(target.word), re.IGNORECASE)
        prompt = pattern.sub(BLANK, sentence, count=1)
        if BLANK not in prompt:
            prompt = f"{BLANK}：{_meaning(target)}"
    else:
        prompt = f"{BLANK}：{_meaning(target)}"
    return Exercise(
        type=ExerciseType.FILL,
        word=target.word,
        prompt=prompt,
        answers=[target.word],
        explanation=tr("training.prompt.answer", word=target.word, meaning=_meaning(target)),
    )


def _translation(target: WordInfo) -> Exercise:
    return Exercise(
        type=ExerciseType.TRANSLATION,
        word=target.word,
        prompt=tr("training.prompt.translation", meaning=_meaning(target)),
        answers=[target.word],
        explanation=f"{target.word}：{_meaning(target)}",
    )


def _context(target: WordInfo, pool: list[WordInfo], rng: random.Random) -> Exercise:
    passage = (
        target.examples[0]
        if target.examples
        else f"The word {target.word} is used in this context."
    )
    options = [_meaning(target)] + _distractors(target, pool, 3, rng, by_meaning=True)
    rng.shuffle(options)
    return Exercise(
        type=ExerciseType.CONTEXT,
        word=target.word,
        prompt=f"在下面的句子中，'{target.word}' 最接近的意思是？",
        passage=passage,
        options=options,
        answers=[_meaning(target)],
        explanation=f"{target.word}：{_meaning(target)}",
    )


def _dialogue(target: WordInfo) -> Exercise:
    return Exercise(
        type=ExerciseType.DIALOGUE,
        word=target.word,
        prompt=f"A: I learned a new word today — {BLANK}.\nB: What does it mean?\nA: {_meaning(target)}",
        answers=[target.word],
        explanation=f"空格处应填：{target.word}",
    )


def _matching(targets: list[WordInfo], rng: random.Random) -> Exercise:
    chosen = targets[:4]
    pairs = [(item.word, _meaning(item)) for item in chosen]
    shuffled_meanings = [meaning for _, meaning in pairs]
    rng.shuffle(shuffled_meanings)
    return Exercise(
        type=ExerciseType.MATCHING,
        word=targets[0].word,
        prompt="将单词与正确释义匹配",
        pairs=pairs,
        answers=shuffled_meanings,
        explanation="匹配题按每一组计算得分",
    )


def generate_local(
    words: list[WordInfo],
    types: list[ExerciseType],
    count: int = 6,
    *,
    seed: int | None = None,
) -> ExerciseSet:
    usable = [word for word in words if word.word.strip()]
    if not usable:
        return ExerciseSet(exercises=[], source="local", warning="没有可用单词")
    rng = random.Random(seed if seed is not None else 20261105)
    requested = [kind for kind in types if kind in ExerciseType] or [
        ExerciseType.CHOICE,
        ExerciseType.FILL,
        ExerciseType.TRANSLATION,
    ]
    exercises: list[Exercise] = []
    pool = usable
    for index in range(max(1, min(24, count))):
        kind = requested[index % len(requested)]
        target = usable[index % len(usable)]
        if kind == ExerciseType.CHOICE:
            exercises.append(_choice(target, pool, rng))
        elif kind == ExerciseType.FILL:
            exercises.append(_fill(target, rng))
        elif kind == ExerciseType.TRANSLATION:
            exercises.append(_translation(target))
        elif kind == ExerciseType.CONTEXT:
            exercises.append(_context(target, pool, rng))
        elif kind == ExerciseType.DIALOGUE:
            exercises.append(_dialogue(target))
        elif kind == ExerciseType.MATCHING:
            if len(usable) >= 2:
                exercises.append(_matching(usable, rng))
            else:
                exercises.append(_translation(target))
    return ExerciseSet(
        exercises=exercises, source="local", words=[w.word for w in usable]
    )


def from_ai_content(
    content: dict[str, Any],
    words: list[WordInfo],
    requested: list[ExerciseType],
    *,
    provider: str,
    model: str,
) -> ExerciseSet:
    exercises: list[Exercise] = []
    word_map = {word.word.casefold(): word for word in words}
    for item in content.get("exercises") or []:
        if not isinstance(item, dict):
            continue
        raw_type = str(item.get("type", "")).strip().lower()
        try:
            kind = ExerciseType(raw_type)
        except ValueError:
            continue
        if kind not in requested:
            continue
        answer = item.get("answer", "")
        answers = (
            [str(part) for part in answer]
            if isinstance(answer, list)
            else [str(answer)]
        )
        word = str(item.get("word", "")).strip()
        target = word_map.get(word.casefold())
        exercises.append(
            Exercise(
                type=kind,
                word=word or (target.word if target else ""),
                prompt=str(item.get("question", "")),
                options=[str(option) for option in (item.get("options") or [])],
                answers=answers,
                explanation=str(item.get("explanation", "")),
                passage=str(item.get("passage", "")),
            )
        )
    warning = "" if exercises else "AI 返回的练习为空或格式不符，已改用本地生成"
    return ExerciseSet(
        exercises=exercises,
        source="ai",
        provider=provider,
        model=model,
        warning=warning,
        words=[word.word for word in words],
    )
