"""导出练习卷的选项对话框。"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
)

from glossolalia.config.i18n import tr
from glossolalia.services.training_export import available_types
from glossolalia.training.models import ExerciseSet, ExerciseType
from glossolalia.ui.pdf_export import WorksheetOptions


class WorksheetOptionsDialog(QDialog):
    def __init__(self, exercise_set: ExerciseSet, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("pdf.options"))
        self.setMinimumWidth(420)
        self._types = available_types(exercise_set)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)
        self.paper_combo = QComboBox()
        self.paper_combo.addItem("A4", "A4")
        self.paper_combo.addItem("Letter", "Letter")
        form.addRow(tr("pdf.paper"), self.paper_combo)
        layout.addLayout(form)

        type_label = QLabel(tr("pdf.types"))
        type_label.setObjectName("Overline")
        layout.addWidget(type_label)
        self.type_checks: dict[ExerciseType, QCheckBox] = {}
        for exercise_type in self._types:
            check = QCheckBox(tr(f"training.type.{exercise_type.value}"))
            check.setChecked(True)
            self.type_checks[exercise_type] = check
            layout.addWidget(check)

        self.answers_check = QCheckBox(tr("pdf.include_answers"))
        self.answers_check.setChecked(True)
        layout.addWidget(self.answers_check)
        self.hints_check = QCheckBox(tr("pdf.include_hints"))
        layout.addWidget(self.hints_check)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("pdf.export"))
        buttons.button(QDialogButtonBox.StandardButton.Ok).setProperty(
            "role", "primary"
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def options(self) -> WorksheetOptions:
        selected = tuple(
            exercise_type
            for exercise_type, check in self.type_checks.items()
            if check.isChecked()
        )
        return WorksheetOptions(
            paper=str(self.paper_combo.currentData()),
            include_answers=self.answers_check.isChecked(),
            include_hints=self.hints_check.isChecked(),
            types=selected or tuple(self._types),
        )
