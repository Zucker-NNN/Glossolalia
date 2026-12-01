"""Import/export boundaries.

* ``.apkg`` import/export uses the core's supported package APIs.
* Importing an existing core collection is a *manual, confirmed* file copy:
  Glossolalia never auto-detects or auto-migrates the original core data folder.
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

from anki.collection import (
    Collection,
    DeckIdLimit,
    ExportAnkiPackageOptions,
    ImportAnkiPackageOptions,
    ImportAnkiPackageRequest,
)
from anki.decks import DeckId
from glossolalia.data.paths import GlossolaliaPaths
from glossolalia.services.backup_service import BackupService
from glossolalia.services.collection_service import CollectionService

log = logging.getLogger("glossolalia.services.transfer")


class TransferService:
    def __init__(
        self,
        collection: CollectionService,
        paths: GlossolaliaPaths,
        backup: BackupService,
    ) -> None:
        self._collection = collection
        self._paths = paths
        self._backup = backup

    @property
    def col(self) -> Collection:
        return self._collection.col

    # .apkg -------------------------------------------------------------
    def export_apkg(self, path: str | Path, deck_id: int | None = None) -> int:
        target = Path(path)
        options = ExportAnkiPackageOptions(
            with_scheduling=True,
            with_deck_configs=True,
            with_media=True,
            legacy=False,
        )
        limit = DeckIdLimit(deck_id=DeckId(deck_id)) if deck_id else None
        count = self.col.export_anki_package(
            out_path=str(target), options=options, limit=limit
        )
        log.info("exported %s cards to %s", count, target)
        return int(count)

    def import_apkg(self, path: str | Path) -> tuple[int, int]:
        request = ImportAnkiPackageRequest(
            package_path=str(Path(path)),
            options=ImportAnkiPackageOptions(
                merge_notetypes=True,
                with_scheduling=True,
                with_deck_configs=True,
            ),
        )
        log_entries = self.col.import_anki_package(request)
        new = len(log_entries.log.new)
        updated = len(log_entries.log.updated)
        log.info("imported .apkg %s: %s new, %s updated", path, new, updated)
        return new, updated

    # Full core collection import --------------------------------------
    def import_legacy_collection(
        self, collection_file: str | Path, media_dir: str | Path | None = None
    ) -> None:
        source = Path(collection_file).expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError(source)
        if source == self._paths.collection_path.resolve():
            raise ValueError("source is already the Glossolalia collection")
        media_source = Path(media_dir).expanduser().resolve() if media_dir else None
        if media_source is not None and not media_source.is_dir():
            raise FileNotFoundError(media_source)

        # Always keep a safety copy of the current Glossolalia data first.
        self._backup.backup_now(label="pre-anki-import")
        self._collection.close()
        try:
            self._paths.collection_path.parent.mkdir(parents=True, exist_ok=True)
            # Use SQLite's backup API instead of a plain file copy: the source
            # may be an core collection with pending WAL pages.
            self._backup.copy_sqlite(source, self._paths.collection_path)
            if media_source is not None:
                if self._paths.media_dir.exists():
                    shutil.rmtree(self._paths.media_dir)
                shutil.copytree(media_source, self._paths.media_dir)
        finally:
            self._collection.open()
        log.info("imported core collection from %s", source)

    # Helpers -----------------------------------------------------------
    def detect_legacy_profiles(self) -> list[Path]:
        """Read-only guess of the original core data folder (never modified)."""
        import os

        if os.name == "nt":
            root = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        else:
            root = Path(
                os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")
            )
        base = root / "Anki2"
        if not base.is_dir():
            return []
        return sorted({p.parent for p in base.glob("*/collection.anki2")})
