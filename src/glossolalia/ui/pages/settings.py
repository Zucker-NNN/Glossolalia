"""Settings page: appearance, goals, data operations and AI configuration."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
)

from glossolalia.ai.providers.registry import build_config, create_provider
from glossolalia.config.i18n import tr
from glossolalia.services.language import LANGUAGE_NAMES, NATIVE_NAMES
from glossolalia.ui.ai.worker import AiCallTask
from glossolalia.ui.pages.base import BasePage


class SettingsPage(BasePage):
    title_key = "settings.title"
    subtitle_key = "settings.subtitle"

    theme_changed = pyqtSignal(str)
    language_changed = pyqtSignal(str)
    data_changed = pyqtSignal()

    def __init__(self, context, navigate=None, parent=None) -> None:
        super().__init__(context, navigate, parent)
        self._call_task: AiCallTask | None = None
        self._build()

    # UI ---------------------------------------------------------------
    def _build(self) -> None:
        self.content.addWidget(self._appearance_group())
        self.content.addWidget(self._audio_group())
        self.content.addWidget(self._learning_group())
        self.content.addWidget(self._data_group())
        self.content.addWidget(self._ai_group())
        self.content.addWidget(self._about_group())
        self.content.addStretch(1)
        # 表单控件不铺满整行：桌面端一行 400px 左右最好读
        for kinds in (QLineEdit, QComboBox, QSpinBox):
            for widget in self.findChildren(kinds):
                widget.setMaximumWidth(460)
        self._refresh_backups()

    def _configure_form(self, form: QFormLayout) -> None:
        """Make forms responsive and labels wrap instead of clipping."""
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setLabelAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(12)

    def _appearance_group(self) -> QGroupBox:
        group = QGroupBox(tr("settings.appearance"))
        form = QFormLayout(group)
        self._configure_form(form)
        self.theme_combo = QComboBox()
        self.theme_combo.addItem(tr("theme.light"), "light")
        self.theme_combo.addItem(tr("theme.dark"), "dark")
        index = self.theme_combo.findData(self.context.settings.theme)
        self.theme_combo.setCurrentIndex(max(0, index))
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        form.addRow(tr("settings.theme"), self.theme_combo)

        self.language_combo = QComboBox()
        self.language_combo.addItem("简体中文", "zh")
        self.language_combo.addItem("English", "en")
        index = self.language_combo.findData(self.context.settings.language)
        self.language_combo.setCurrentIndex(max(0, index))
        self.language_combo.currentIndexChanged.connect(self._on_language_changed)
        form.addRow(tr("settings.language"), self.language_combo)

        self.content_language_combo = QComboBox()
        self.content_language_combo.addItem(tr("settings.lang.auto"), "auto")
        for code, name in LANGUAGE_NAMES.items():
            self.content_language_combo.addItem(name, code)
        index = self.content_language_combo.findData(
            self.context.settings.content_language
        )
        self.content_language_combo.setCurrentIndex(max(0, index))
        self.content_language_combo.currentIndexChanged.connect(
            self._on_content_language_changed
        )
        form.addRow(tr("settings.content_language"), self.content_language_combo)

        self.explanation_combo = QComboBox()
        for code, name in NATIVE_NAMES.items():
            self.explanation_combo.addItem(name, code)
        index = self.explanation_combo.findData(
            self.context.settings.explanation_language
        )
        self.explanation_combo.setCurrentIndex(max(0, index))
        self.explanation_combo.currentIndexChanged.connect(
            self._on_explanation_language_changed
        )
        form.addRow(tr("settings.explanation_language"), self.explanation_combo)
        return group

    def _audio_group(self) -> QGroupBox:
        group = QGroupBox(tr("settings.audio"))
        form = QFormLayout(group)
        self._configure_form(form)

        self.autoplay_learn = QCheckBox(tr("settings.audio_autoplay_learn"))
        self.autoplay_learn.setChecked(self.context.settings.audio_autoplay_learn)
        self.autoplay_learn.toggled.connect(
            lambda checked: self._set_audio_option("audio_autoplay_learn", checked)
        )
        form.addRow(self.autoplay_learn)

        self.autoplay_review = QCheckBox(tr("settings.audio_autoplay_review"))
        self.autoplay_review.setChecked(self.context.settings.audio_autoplay_review)
        self.autoplay_review.toggled.connect(
            lambda checked: self._set_audio_option("audio_autoplay_review", checked)
        )
        form.addRow(self.autoplay_review)

        self.tts_fallback = QCheckBox(tr("settings.audio_tts"))
        self.tts_fallback.setChecked(self.context.settings.audio_tts_fallback)
        self.tts_fallback.toggled.connect(
            lambda checked: self._set_audio_option("audio_tts_fallback", checked)
        )
        form.addRow(self.tts_fallback)
        return group

    def _set_audio_option(self, field: str, value: bool) -> None:
        self.context.update_settings(replace(self.context.settings, **{field: value}))

    def _on_content_language_changed(self) -> None:
        code = str(self.content_language_combo.currentData())
        self.context.update_settings(
            replace(self.context.settings, content_language=code)
        )

    def _on_explanation_language_changed(self) -> None:
        code = str(self.explanation_combo.currentData())
        self.context.update_settings(
            replace(self.context.settings, explanation_language=code)
        )

    def _learning_group(self) -> QGroupBox:
        group = QGroupBox(tr("settings.goals"))
        form = QFormLayout(group)
        self._configure_form(form)
        self.goal_spins: dict[str, QSpinBox] = {}
        settings = self.context.settings
        for key, label, minimum, maximum, value in (
            (
                "daily_new_goal",
                tr("settings.new_goal"),
                0,
                1000,
                settings.daily_new_goal,
            ),
            (
                "daily_review_goal",
                tr("settings.review_goal"),
                0,
                5000,
                settings.daily_review_goal,
            ),
            (
                "daily_minutes_goal",
                tr("settings.minutes_goal"),
                0,
                1440,
                settings.daily_minutes_goal,
            ),
            ("weekly_goal", tr("settings.weekly_goal"), 0, 10000, settings.weekly_goal),
        ):
            spin = QSpinBox()
            spin.setRange(minimum, maximum)
            spin.setValue(value)
            spin.setMinimumHeight(38)
            spin.setMinimumWidth(150)
            spin.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            spin.valueChanged.connect(self._on_goals_changed)
            self.goal_spins[key] = spin
            form.addRow(label, spin)
        return group

    def _data_group(self) -> QGroupBox:
        group = QGroupBox(tr("settings.data"))
        layout = QVBoxLayout(group)
        layout.setSpacing(10)

        path_row = QHBoxLayout()
        path_label = QLabel(str(self.context.paths.base))
        path_label.setObjectName("Muted")
        path_label.setWordWrap(True)
        path_label.setToolTip(str(self.context.paths.base))
        path_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        open_button = QPushButton(tr("settings.open_folder"))
        open_button.clicked.connect(self._open_data_folder)
        path_row.addWidget(
            QLabel(
                "数据目录" if self.context.settings.language == "zh" else "Data folder"
            )
        )
        path_row.addWidget(path_label, 1)
        path_row.addWidget(open_button)
        layout.addLayout(path_row)

        self.backup_list = QListWidget()
        self.backup_list.setMinimumHeight(70)
        layout.addWidget(self.backup_list)
        backup_buttons = QHBoxLayout()
        self.btn_backup = QPushButton(tr("settings.backup_now"))
        self.btn_backup.clicked.connect(self._backup_now)
        self.btn_verify = QPushButton(tr("settings.backup_verify"))
        self.btn_verify.clicked.connect(self._verify_backup)
        self.btn_restore = QPushButton(tr("settings.backup_restore"))
        self.btn_restore.clicked.connect(self._restore_backup)
        self.btn_delete_backup = QPushButton(tr("settings.backup_delete"))
        self.btn_delete_backup.setProperty("role", "danger")
        self.btn_delete_backup.clicked.connect(self._delete_backup)
        self.btn_import_legacy = QPushButton(tr("settings.import_legacy"))
        self.btn_import_legacy.clicked.connect(self._import_legacy)
        for button in (
            self.btn_backup,
            self.btn_verify,
            self.btn_restore,
            self.btn_delete_backup,
            self.btn_import_legacy,
        ):
            backup_buttons.addWidget(button)
        backup_buttons.addStretch(1)
        layout.addLayout(backup_buttons)
        warning = QLabel(tr("settings.backup_warning"))
        warning.setObjectName("Muted")
        warning.setWordWrap(True)
        layout.addWidget(warning)
        return group

    def _ai_group(self) -> QGroupBox:
        group = QGroupBox(tr("settings.ai"))
        layout = QVBoxLayout(group)
        layout.setSpacing(10)
        form = QFormLayout()
        self._configure_form(form)

        self.provider_combo = QComboBox()
        self.provider_combo.addItem("Ollama（本地）", "ollama")
        self.provider_combo.addItem("DeepSeek（云端）", "deepseek")
        index = self.provider_combo.findData(self.context.settings.ai_provider)
        self.provider_combo.setCurrentIndex(max(0, index))
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        form.addRow(tr("settings.provider"), self.provider_combo)

        self.base_url_edit = QLineEdit(self.context.settings.ai_base_url)
        form.addRow(tr("settings.base_url"), self.base_url_edit)

        model_row = QHBoxLayout()
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        if self.context.settings.ai_model:
            self.model_combo.addItem(self.context.settings.ai_model)
        self.btn_models = QPushButton("获取模型")
        self.btn_models.clicked.connect(self._refresh_models)
        model_row.addWidget(self.model_combo, 1)
        model_row.addWidget(self.btn_models)
        form.addRow(tr("settings.model"), model_row)

        self.api_key_edit = QLineEdit(self.context.secrets.get("deepseek"))
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("sk-...")
        form.addRow(tr("settings.api_key"), self.api_key_edit)

        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(5, 600)
        self.timeout_spin.setValue(int(self.context.settings.ai_timeout))
        self.timeout_spin.setSuffix(" 秒")
        self.timeout_spin.setMinimumHeight(38)
        self.timeout_spin.setMinimumWidth(150)
        self.timeout_spin.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        form.addRow("请求超时", self.timeout_spin)

        self.cache_ttl_spin = QSpinBox()
        self.cache_ttl_spin.setRange(1, 720)
        self.cache_ttl_spin.setValue(int(self.context.settings.ai_cache_ttl_hours))
        self.cache_ttl_spin.setSuffix(" 小时")
        self.cache_ttl_spin.setMinimumHeight(38)
        self.cache_ttl_spin.setMinimumWidth(150)
        self.cache_ttl_spin.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        form.addRow("缓存有效期", self.cache_ttl_spin)
        layout.addLayout(form)

        self.secret_label = QLabel(self.context.secrets.warning)
        self.secret_label.setObjectName("Muted")
        self.secret_label.setWordWrap(True)
        layout.addWidget(self.secret_label)

        buttons = QHBoxLayout()
        self.btn_test_ai = QPushButton("测试连接")
        self.btn_test_ai.clicked.connect(self._test_ai_connection)
        save_button = QPushButton(tr("common.save"))
        save_button.setProperty("role", "primary")
        save_button.clicked.connect(self._save_ai)
        clear_cache = QPushButton("清空 AI 缓存")
        clear_cache.clicked.connect(self._clear_ai_cache)
        clear_history = QPushButton("清空 AI 历史")
        clear_history.clicked.connect(self._clear_ai_history)
        for button in (self.btn_test_ai, save_button, clear_cache, clear_history):
            buttons.addWidget(button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        return group

    def _about_group(self) -> QGroupBox:
        group = QGroupBox(tr("settings.about"))
        layout = QVBoxLayout(group)
        layout.setSpacing(4)
        lines = [
            f"{self.context.app_name} {self.context.app_version}",
            "AGPL-3.0-or-later",
            "本地优先的词汇学习应用。"
            if self.context.settings.language == "zh"
            else "Local-first vocabulary learning.",
            "本地数据目录：\n" + str(self.context.paths.base)
            if self.context.settings.language == "zh"
            else "Data folder:\n" + str(self.context.paths.base),
        ]
        for line in lines:
            label = QLabel(line)
            label.setObjectName("Muted")
            label.setWordWrap(True)
            layout.addWidget(label)
        return group

    # Handlers ---------------------------------------------------------
    def _on_theme_changed(self) -> None:
        theme = self.theme_combo.currentData()
        self.context.set_theme(theme)
        self.theme_changed.emit(theme)

    def _on_language_changed(self) -> None:
        language = self.language_combo.currentData()
        self.context.update_settings(replace(self.context.settings, language=language))
        self.language_changed.emit(language)

    def _on_provider_changed(self) -> None:
        provider = self.provider_combo.currentData()
        if provider == "ollama":
            self.base_url_edit.setText("http://127.0.0.1:11434")
            if self.model_combo.currentText().startswith("deepseek"):
                self.model_combo.setCurrentText("")
        else:
            self.base_url_edit.setText("https://api.deepseek.com/v1")
            if not self.model_combo.currentText():
                self.model_combo.setCurrentText("deepseek-chat")

    def _form_config(self):
        return build_config(
            self.provider_combo.currentData(),
            base_url=self.base_url_edit.text().strip(),
            api_key=self.api_key_edit.text().strip(),
            model=self.model_combo.currentText().strip(),
            timeout=float(self.timeout_spin.value()),
            max_retries=int(self.context.settings.ai_max_retries),
            temperature=float(self.context.settings.ai_temperature),
        )

    def _refresh_models(self) -> None:
        if self._call_task is not None and self._call_task.isRunning():
            return
        self.btn_models.setEnabled(False)
        provider = create_provider(self._form_config())
        self._call_task = AiCallTask(provider.list_models, parent=self)
        self._call_task.succeeded.connect(self._on_models_loaded)
        self._call_task.failed.connect(self._on_models_failed)
        self._call_task.finished.connect(lambda: self.btn_models.setEnabled(True))
        self._call_task.start()

    def _on_models_loaded(self, models: list[str]) -> None:
        current = self.model_combo.currentText()
        self.model_combo.clear()
        for model in models:
            self.model_combo.addItem(model)
        if current:
            self.model_combo.setCurrentText(current)
        QMessageBox.information(self, "模型列表", f"发现 {len(models)} 个模型")

    def _on_models_failed(self, error) -> None:
        QMessageBox.warning(self, "模型列表", error.user_message)

    def _test_ai_connection(self) -> None:
        if self._call_task is not None and self._call_task.isRunning():
            return
        self.btn_test_ai.setEnabled(False)
        provider = create_provider(self._form_config())
        self._call_task = AiCallTask(provider.test_connection, parent=self)
        self._call_task.succeeded.connect(self._on_ai_test_done)
        self._call_task.failed.connect(
            lambda error: QMessageBox.warning(self, "AI 连接", error.user_message)
        )
        self._call_task.finished.connect(lambda: self.btn_test_ai.setEnabled(True))
        self._call_task.start()

    def _on_ai_test_done(self, result) -> None:
        if result.ok:
            QMessageBox.information(self, "AI 连接", result.detail)
        else:
            QMessageBox.warning(self, "AI 连接", result.detail)

    def _save_ai(self) -> None:
        settings = replace(
            self.context.settings,
            ai_provider=self.provider_combo.currentData(),
            ai_base_url=self.base_url_edit.text().strip(),
            ai_model=self.model_combo.currentText().strip(),
            ai_timeout=float(self.timeout_spin.value()),
            ai_cache_ttl_hours=int(self.cache_ttl_spin.value()),
        )
        self.context.update_settings(settings, api_key=self.api_key_edit.text())
        self.secret_label.setText(self.context.secrets.warning)
        QMessageBox.information(self, "AI 设置", "已保存")

    def _clear_ai_cache(self) -> None:
        self.context.ai.clear_cache()
        QMessageBox.information(self, "AI 缓存", "已清空缓存")

    def _clear_ai_history(self) -> None:
        answer = QMessageBox.question(
            self,
            "清空 AI 历史",
            "确定清空全部 AI 生成历史吗？该操作不可撤销。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.context.ai.clear_history()
            QMessageBox.information(self, "AI 历史", "已清空")

    def _open_data_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.context.paths.base)))

    def _on_goals_changed(self) -> None:
        settings = self.context.settings
        for key, spin in self.goal_spins.items():
            setattr(settings, key, spin.value())
        self.context.update_settings(settings)

    def _refresh_backups(self) -> None:
        self.backup_list.clear()
        try:
            backups = self.context.backup.list_backups()
        except Exception as error:  # noqa: BLE001
            QMessageBox.warning(self, tr("settings.backup_group"), str(error))
            return
        if not backups:
            self.backup_list.addItem(tr("settings.backup_empty"))
            return
        for info in backups:
            label = f"{info.path.name} · {info.created_at} · {info.format_version and 'v' + str(info.format_version)}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, str(info.path))
            self.backup_list.addItem(item)

    def _selected_backup(self):
        item = self.backup_list.currentItem()
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return Path(value) if value else None

    def _backup_now(self) -> None:
        try:
            target = self.context.backup.backup_now()
        except Exception as error:  # noqa: BLE001
            QMessageBox.critical(self, tr("settings.backup_group"), str(error))
            return
        self._refresh_backups()
        QMessageBox.information(
            self,
            tr("settings.backup_group"),
            tr("settings.backup_done", path=str(target)),
        )

    def _verify_backup(self) -> None:
        path = self._selected_backup()
        if path is None:
            QMessageBox.information(
                self, tr("settings.backup_verify"), tr("settings.backup_empty")
            )
            return
        try:
            info = self.context.backup.verify(path)
        except Exception as error:  # noqa: BLE001
            QMessageBox.critical(self, tr("settings.backup_verify"), str(error))
            return
        detail = tr("settings.backup_ok")
        if info.warnings:
            detail += "\n" + "\n".join(info.warnings)
        QMessageBox.information(self, tr("settings.backup_verify"), detail)

    def _delete_backup(self) -> None:
        path = self._selected_backup()
        if path is None:
            return
        answer = QMessageBox.question(
            self,
            tr("settings.backup_delete"),
            f"确定删除备份 {path.name} 吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.context.backup.delete_backup(path)
        except Exception as error:  # noqa: BLE001
            QMessageBox.critical(self, tr("settings.backup_delete"), str(error))
            return
        self._refresh_backups()

    def _restore_backup(self) -> None:
        path = self._selected_backup()
        if path is None:
            QMessageBox.information(
                self, tr("settings.backup_restore"), tr("settings.backup_empty")
            )
            return
        try:
            self.context.backup.verify(path)
        except Exception as error:  # noqa: BLE001
            QMessageBox.critical(self, tr("settings.backup_restore"), str(error))
            return
        confirm = QMessageBox.question(
            self,
            tr("settings.backup_restore"),
            tr("settings.backup_warning"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        self.context.prepare_restore()
        try:
            result = self.context.backup.restore(path)
        except Exception as error:  # noqa: BLE001
            self.context.reload_after_restore()
            QMessageBox.critical(self, tr("settings.backup_restore"), str(error))
            return
        self.context.reload_after_restore()
        self.data_changed.emit()
        self._refresh_backups()
        self.theme_changed.emit(self.context.settings.theme)
        message = tr("settings.restore_done")
        if result.warnings:
            message += "\n" + "\n".join(result.warnings)
        QMessageBox.information(self, tr("settings.backup_restore"), message)

    def _import_legacy(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("settings.import_legacy"),
            str(Path.home()),
            "学习数据 (collection.anki2);;All files (*)",
        )
        if not path:
            return
        source = Path(path)
        media = source.parent / "collection.media"
        confirm = QMessageBox.question(
            self,
            tr("settings.import_legacy"),
            "将从所选旧版集合导入并覆盖 Glossolalia 当前数据（会先自动备份）。原文件不会被修改。是否继续？"
            if self.context.settings.language == "zh"
            else "This imports the selected legacy collection and replaces current Glossolalia data (a safety backup is created). The original file is not modified. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return
        try:
            self.context.transfer.import_legacy_collection(
                source, media if media.is_dir() else None
            )
            self.context.reload_collection()
        except Exception as error:  # noqa: BLE001
            QMessageBox.critical(self, tr("settings.import_legacy"), str(error))
            return
        self.data_changed.emit()
        QMessageBox.information(
            self, tr("settings.import_legacy"), tr("settings.import_legacy_done")
        )
