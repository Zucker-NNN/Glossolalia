"""练习卷导出用的分组与文案（与 UI 解耦，方便单测）。"""

from __future__ import annotations

from glossolalia.config.i18n import tr
from glossolalia.training.models import Exercise, ExerciseSet, ExerciseType

#: 页面上每个题型的节标题
SECTION_KEYS = {
    ExerciseType.CHOICE: "pdf.instruction.choice",
    ExerciseType.FILL: "pdf.instruction.fill",
    ExerciseType.TRANSLATION: "pdf.instruction.translation",
    ExerciseType.MATCHING: "pdf.instruction.matching",
    ExerciseType.CONTEXT: "pdf.instruction.context",
    ExerciseType.DIALOGUE: "pdf.instruction.dialogue",
}

#: 导出时的题型顺序（先易后难）
ORDER = (
    ExerciseType.CHOICE,
    ExerciseType.MATCHING,
    ExerciseType.FILL,
    ExerciseType.TRANSLATION,
    ExerciseType.CONTEXT,
    ExerciseType.DIALOGUE,
)


def group_exercises(
    exercise_set: ExerciseSet, types: tuple[ExerciseType, ...] = ()
) -> dict[ExerciseType, list[Exercise]]:
    wanted = set(types) if types else set(ORDER)
    grouped: dict[ExerciseType, list[Exercise]] = {key: [] for key in ORDER}
    for exercise in exercise_set.exercises:
        if exercise.type in wanted:
            grouped.setdefault(exercise.type, []).append(exercise)
    return grouped


def exercise_blocks(
    exercise_set: ExerciseSet, types: tuple[ExerciseType, ...] = ()
) -> list[tuple[ExerciseType, str, list[Exercise]]]:
    grouped = group_exercises(exercise_set, types)
    blocks: list[tuple[ExerciseType, str, list[Exercise]]] = []
    for exercise_type in ORDER:
        items = grouped.get(exercise_type) or []
        if not items:
            continue
        blocks.append((exercise_type, tr(SECTION_KEYS[exercise_type]), items))
    return blocks


def available_types(exercise_set: ExerciseSet) -> list[ExerciseType]:
    present = {exercise.type for exercise in exercise_set.exercises}
    return [key for key in ORDER if key in present]
