"""把练习题导出为可打印的 PDF（QPdfWriter + QTextDocument，零新依赖）。

版式：A4/Letter，页边距 18mm；标题区含卡组、题数、日期、姓名与得分栏；
题目按题型分节；答案页可选（新起一页，方便折起来）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QMarginsF
from PyQt6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

from glossolalia.config.i18n import tr
from glossolalia.services.training_export import exercise_blocks
from glossolalia.training.models import ExerciseSet, ExerciseType
from glossolalia.ui.theme import SANS_STACK, SERIF_STACK


@dataclass(frozen=True)
class WorksheetOptions:
    paper: str = "A4"
    include_answers: bool = True
    include_hints: bool = False
    types: tuple[ExerciseType, ...] = ()
    title: str = ""


def _paper_size(name: str) -> QPageSize.PageSizeId:
    return (
        QPageSize.PageSizeId.Letter
        if name.upper() == "LETTER"
        else QPageSize.PageSizeId.A4
    )


def build_html(
    exercise_set: ExerciseSet,
    options: WorksheetOptions,
    *,
    deck_name: str = "",
    date_text: str = "",
) -> tuple[str, int]:
    """返回 (HTML, 实际题数)。"""
    blocks = exercise_blocks(exercise_set, options.types)
    count = sum(len(items) for _type, _title, items in blocks)
    title = options.title or tr("pdf.default_title")
    meta_bits = [date_text or datetime.now().strftime("%Y-%m-%d")]
    if deck_name:
        meta_bits.insert(0, f"{tr('pdf.deck')}：{deck_name}")
    meta_bits.append(tr("pdf.count", count=count))

    css = f"""
    body {{ font-family: {SANS_STACK}; color: #1F1E1B; font-size: 10.5pt; }}
    .title {{ font-family: {SERIF_STACK}; font-size: 20pt; margin-bottom: 4px; }}
    .meta {{ font-size: 9pt; color: #6F6A5E; margin-bottom: 2px; }}
    .fields {{ font-size: 10pt; margin: 10px 0 14px 0; }}
    .rule {{ border-bottom: 1px solid #999; margin: 6px 0 12px 0; }}
    h2 {{ font-family: {SERIF_STACK}; font-size: 12.5pt; margin: 14px 0 8px 0; }}
    .q {{ margin: 0 0 10px 0; }}
    .no {{ font-weight: bold; }}
    .opt {{ margin-left: 18px; }}
    .hint {{ color: #6F6A5E; font-size: 9pt; }}
    .passage {{ color: #4A4740; font-style: italic; margin: 4px 0 6px 0; }}
    .answers {{ page-break-before: always; }}
    .answer-line {{ font-size: 9.5pt; margin: 2px 0; }}
    .blank {{ color: #999; }}
    """

    body: list[str] = [
        f"<div class='title'>{_esc(title)}</div>",
        f"<div class='meta'>{_esc(' · '.join(meta_bits))}</div>",
        f"<div class='fields'>{tr('pdf.name')}：____________　　"
        f"{tr('pdf.score')}：__________ / {count}</div>",
        "<div class='rule'>&nbsp;</div>",
    ]

    number = 0
    for exercise_type, section_title, items in blocks:
        body.append(f"<h2>{_esc(section_title)}</h2>")
        if not items:
            continue
        for exercise in items:
            number += 1
            body.append(
                f"<div class='q'><span class='no'>{number}.</span> "
                f"{_esc(exercise.prompt)}</div>"
            )
            if exercise.passage:
                body.append(
                    f"<div class='passage'>{_esc(exercise.passage)}</div>"
                )
            if exercise.options:
                letters = "ABCDEFGH"
                option_bits = [
                    f"<span style='margin-right:18px;'>"
                    f"{letters[index] if index < len(letters) else '-'}. "
                    f"{_esc(option)}</span>"
                    for index, option in enumerate(exercise.options)
                ]
                body.append(f"<div class='opt'>{''.join(option_bits)}</div>")
            if exercise.pairs:
                pair_bits = [
                    f"{index + 1}) {_esc(word)}　—　"
                    f"{'ABCDEFGH'[index] if index < 8 else '-'}. "
                    f"{_esc(meaning)}"
                    for index, (word, meaning) in enumerate(exercise.pairs)
                ]
                body.append(
                    "<div class='opt'>" + "<br/>".join(pair_bits) + "</div>"
                )
            if exercise.type in (
                ExerciseType.FILL,
                ExerciseType.TRANSLATION,
                ExerciseType.DIALOGUE,
            ):
                body.append("<div class='opt blank'>＿＿＿＿＿＿＿＿＿＿＿＿</div>")
            if options.include_hints:
                hint = exercise.word
                body.append(f"<div class='hint'>（{_esc(hint)}）</div>")

    if options.include_answers:
        body.append("<div class='answers'><h2>" + tr("pdf.answer_key") + "</h2>")
        number = 0
        for _type, _title, items in blocks:
            for exercise in items:
                number += 1
                answer = " / ".join(exercise.answers) or "—"
                body.append(
                    f"<div class='answer-line'><span class='no'>{number}.</span> "
                    f"{_esc(answer)}</div>"
                )
        body.append("</div>")

    html = f"<style>{css}</style>" + "".join(body)
    return html, count


def export_pdf(
    path: Path | str,
    exercise_set: ExerciseSet,
    options: WorksheetOptions,
    *,
    deck_name: str = "",
) -> Path:
    target = Path(path)
    if target.suffix.lower() != ".pdf":
        target = target.with_suffix(".pdf")
    target.parent.mkdir(parents=True, exist_ok=True)

    html, _count = build_html(exercise_set, options, deck_name=deck_name)
    document = QTextDocument()
    document.setHtml(html)
    document.setPageSize(
        QPageSize(_paper_size(options.paper)).size(QPageSize.Unit.Point)
    )

    writer = QPdfWriter(str(target))
    writer.setPageSize(QPageSize(_paper_size(options.paper)))
    writer.setPageMargins(
        QMarginsF(18, 16, 18, 16), QPageLayout.Unit.Millimeter
    )
    writer.setResolution(150)
    writer.setTitle(options.title or tr("pdf.default_title"))
    document.print(writer)
    return target


def _esc(value: object) -> str:
    import html as html_lib

    return html_lib.escape(str(value or ""))
