"""Application context: one object wiring paths, settings and services.

The UI receives this object (or individual services) instead of importing
core internals, which keeps pages independent of a running collection.
"""

from __future__ import annotations

import logging
from dataclasses import replace

from glossolalia import APP_NAME, APP_VERSION
from glossolalia.ai.secrets import SecretStore
from glossolalia.ai.service import AiLearningService
from glossolalia.app.logging import setup_logging
from glossolalia.config.i18n import set_language
from glossolalia.config.settings import AppSettings, SettingsStore
from glossolalia.data.paths import GlossolaliaPaths
from glossolalia.services.analytics_service import AnalyticsService
from glossolalia.services.audio_service import AudioService
from glossolalia.services.backup_service import BackupService
from glossolalia.services.collection_service import CollectionService
from glossolalia.services.review_service import ReviewService
from glossolalia.services.transfer_service import TransferService
from glossolalia.services.vocabulary_service import VocabularyService
from glossolalia.training.service import TrainingService

log = logging.getLogger("glossolalia.app")


class AppContext:
    def __init__(self, base: str | None = None) -> None:
        self.paths = GlossolaliaPaths.resolve(base).ensure()
        self.logger = setup_logging(self.paths.logs_dir)
        self.settings_store = SettingsStore(
            self.paths.config_path, self.paths.secrets_path
        )
        self.settings = self.settings_store.load()
        self.persist_settings = True
        set_language(self.settings.language)

        self.collection = CollectionService(self.paths)
        self.collection.open()
        self.audio = AudioService(self.paths.media_dir)

        self.vocabulary = VocabularyService(self.collection)
        self.review = ReviewService(self.collection)
        self.analytics = AnalyticsService(
            self.collection, settings_provider=lambda: self.settings
        )
        self.backup = BackupService(self.collection, self.paths)
        self.transfer = TransferService(self.collection, self.paths, self.backup)
        self.secrets = SecretStore(self.settings_store)
        self.ai = AiLearningService(
            self.paths, self.settings, self.secrets, self.collection
        )
        self.training = TrainingService(
            self.paths.data_dir / "glossolalia_ai.db",
            self.collection,
            self.analytics,
            ai=self.ai,
            vocabulary=self.vocabulary,
        )

        log.info(
            "%s %s started at %s",
            APP_NAME,
            APP_VERSION,
            self.paths.base,
        )

    # Settings ----------------------------------------------------------
    def update_settings(
        self, settings: AppSettings, api_key: str | None = None
    ) -> None:
        self.settings = settings.sanitized()
        self.settings_store.save(self.settings)
        if api_key is not None:
            self.secrets.set("deepseek", api_key)
        set_language(self.settings.language)
        self.ai.configure(self.settings)

    def set_theme(self, theme: str) -> None:
        self.update_settings(replace(self.settings, theme=theme))

    # Data reload -------------------------------------------------------
    def reload_collection(self) -> None:
        """Reopen the collection after import/restore."""
        self.collection.reopen()
        # Services hold the CollectionService, which now points at the new
        # collection, so no rebuild is needed.
        log.info("collection reloaded")

    def prepare_restore(self) -> None:
        """Close AI/training databases before a restore swaps files."""
        self.training.close()
        self.ai.close()

    def reload_after_restore(self) -> None:
        """Reload settings and reopen AI/training services after restore."""
        self.settings_store.load()
        self.settings = self.settings_store.settings
        set_language(self.settings.language)
        self.ai = AiLearningService(
            self.paths, self.settings, self.secrets, self.collection
        )
        self.training = TrainingService(
            self.paths.data_dir / "glossolalia_ai.db",
            self.collection,
            self.analytics,
            ai=self.ai,
            vocabulary=self.vocabulary,
        )

    def close(self) -> None:
        self.training.close()
        self.ai.close()
        self.collection.close()

    # Info --------------------------------------------------------------
    @property
    def app_name(self) -> str:
        return APP_NAME

    @property
    def app_version(self) -> str:
        return APP_VERSION
