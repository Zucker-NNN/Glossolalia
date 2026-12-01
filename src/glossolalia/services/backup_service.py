"""Full Glossolalia backup / restore.

Format v2 is a single ``.glossbackup`` zip containing:

    manifest.json                 format/version/checksums
    collection.anki2              SQLite snapshot (online backup API)
    collection.media/...          media files
    config.json                   user settings (no secrets)
    glossolalia_ai.db                AI history/cache/training (if present)

API keys in ``secrets.json`` are **not** included by design.  Restores are
staged, verified, and the previous data is preserved under
``backups/pre-restore-<timestamp>/`` instead of being deleted.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from glossolalia import APP_VERSION, CORE_VERSION
from glossolalia.data.paths import GlossolaliaPaths
from glossolalia.services.collection_service import CollectionService

log = logging.getLogger("glossolalia.services.backup")

FORMAT = "glossolalia-backup"
FORMAT_VERSION = 2
SUPPORTED_VERSIONS = (1, 2)
BACKUP_SUFFIX = ".glossbackup"
MANIFEST = "manifest.json"


@dataclass
class BackupInfo:
    path: Path
    created_at: str
    format_version: int
    verified: bool
    size: int = 0
    files: int = 0
    core_version: str = ""
    app_version: str = ""
    warnings: list[str] = field(default_factory=list)


@dataclass
class RestoreResult:
    backup: BackupInfo
    pre_restore_backup: Path
    preserved_data: Path | None
    warnings: list[str] = field(default_factory=list)


class BackupError(Exception):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class BackupService:
    def __init__(self, collection: CollectionService, paths: GlossolaliaPaths) -> None:
        self._collection = collection
        self._paths = paths

    # Creation ----------------------------------------------------------
    def backup_now(self, label: str = "manual") -> Path:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = self._paths.backups_dir / f"glossolalia-{stamp}-{label}{BACKUP_SUFFIX}"
        staging = Path(
            tempfile.mkdtemp(prefix="glossolalia-backup-", dir=str(self._paths.cache_dir))
        )
        try:
            files: dict[str, dict[str, object]] = {}
            collection_copy = staging / "collection.anki2"
            self.copy_sqlite(self._paths.collection_path, collection_copy)
            files["collection.anki2"] = self._file_info(collection_copy)

            media_src = self._paths.media_dir
            if media_src.exists():
                media_dst = staging / "collection.media"
                shutil.copytree(media_src, media_dst)
                for media in media_dst.rglob("*"):
                    if media.is_file():
                        rel = media.relative_to(staging).as_posix()
                        files[rel] = self._file_info(media)

            if self._paths.config_path.exists():
                shutil.copy2(self._paths.config_path, staging / "config.json")
                files["config.json"] = self._file_info(staging / "config.json")

            ai_db = self._paths.data_dir / "glossolalia_ai.db"
            if ai_db.exists():
                self.copy_sqlite(ai_db, staging / "glossolalia_ai.db")
                files["glossolalia_ai.db"] = self._file_info(staging / "glossolalia_ai.db")

            manifest = {
                "format": FORMAT,
                "format_version": FORMAT_VERSION,
                "app_version": APP_VERSION,
                "core_version": CORE_VERSION,
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "label": label,
                "files": files,
                "excluded": ["secrets.json (API keys)"],
            }
            (staging / MANIFEST).write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )

            target.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(
                target, "w", compression=zipfile.ZIP_DEFLATED
            ) as archive:
                archive.write(staging / MANIFEST, MANIFEST)
                for rel in files:
                    archive.write(staging / rel, rel)
            log.info("backup created %s (%s files)", target, len(files))
            return target
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    @staticmethod
    def _file_info(path: Path) -> dict[str, object]:
        return {"sha256": _sha256(path), "size": path.stat().st_size}

    # Inspection --------------------------------------------------------
    def verify(self, path: Path) -> BackupInfo:
        path = Path(path)
        if path.is_dir():
            return self._verify_legacy(path)
        if not path.exists():
            raise BackupError(f"备份不存在: {path}")
        try:
            with zipfile.ZipFile(path) as archive:
                names = set(archive.namelist())
                if MANIFEST not in names:
                    raise BackupError("缺少 manifest.json")
                manifest = json.loads(archive.read(MANIFEST).decode("utf-8"))
                if manifest.get("format") != FORMAT:
                    raise BackupError("不是 Glossolalia 备份格式")
                version = int(manifest.get("format_version", 0))
                if version not in SUPPORTED_VERSIONS:
                    raise BackupError(f"不支持的备份版本: {version}")
                if version > FORMAT_VERSION:
                    raise BackupError("备份版本高于当前应用，请先升级 Glossolalia")
                files = manifest.get("files") or {}
                if "collection.anki2" not in files:
                    raise BackupError("备份缺少 collection.anki2")
                warnings: list[str] = []
                for rel, info in files.items():
                    if rel not in names:
                        raise BackupError(f"备份缺少文件: {rel}")
                    with archive.open(rel) as handle:
                        digest = hashlib.sha256()
                        size = 0
                        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                            digest.update(chunk)
                            size += len(chunk)
                    if digest.hexdigest() != info.get("sha256"):
                        raise BackupError(f"文件校验失败: {rel}")
                    if size != info.get("size"):
                        raise BackupError(f"文件大小不一致: {rel}")
                if manifest.get("core_version") != CORE_VERSION:
                    warnings.append(
                        f"备份来自不同引擎版本（{manifest.get('core_version')}），当前为 {CORE_VERSION}"
                    )
                if manifest.get("app_version") != APP_VERSION:
                    warnings.append(
                        f"备份来自 Glossolalia {manifest.get('app_version')}，当前为 {APP_VERSION}"
                    )
        except (zipfile.BadZipFile, ValueError, KeyError) as error:
            raise BackupError(f"备份文件损坏: {error}") from error
        return BackupInfo(
            path=path,
            created_at=str(manifest.get("created_at", "")),
            format_version=version,
            verified=True,
            size=path.stat().st_size,
            files=len(files),
            core_version=str(manifest.get("core_version", "")),
            app_version=str(manifest.get("app_version", "")),
            warnings=warnings,
        )

    def _verify_legacy(self, path: Path) -> BackupInfo:
        collection = path / "collection.anki2"
        if not collection.exists():
            raise BackupError("目录不是有效的 Glossolalia 备份（缺少 collection.anki2）")
        created = datetime.fromtimestamp(collection.stat().st_mtime).isoformat(
            timespec="seconds"
        )
        return BackupInfo(
            path=path,
            created_at=created,
            format_version=1,
            verified=True,
            files=sum(1 for item in path.rglob("*") if item.is_file()),
            warnings=["旧版目录备份：恢复时不包含 config/AI 数据库"],
        )

    def list_backups(self) -> list[BackupInfo]:
        items: list[BackupInfo] = []
        if not self._paths.backups_dir.exists():
            return items
        for entry in sorted(self._paths.backups_dir.iterdir(), reverse=True):
            try:
                if entry.suffix == BACKUP_SUFFIX:
                    items.append(self.verify(entry))
                elif entry.is_dir() and (entry / "collection.anki2").exists():
                    items.append(self._verify_legacy(entry))
            except BackupError as error:
                log.warning("skip invalid backup %s: %s", entry, error)
        return items

    # Restore -----------------------------------------------------------
    def restore(self, path: Path) -> RestoreResult:
        info = self.verify(path)
        if info.format_version > FORMAT_VERSION:
            raise BackupError("备份版本过高")
        pre_backup = self.backup_now(label="pre-restore")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        preserved = self._paths.backups_dir / f"pre-restore-{stamp}"
        staging = Path(
            tempfile.mkdtemp(prefix="glossolalia-restore-", dir=str(self._paths.cache_dir))
        )
        self._collection.close()
        moved = False
        try:
            if info.path.is_dir():
                self._extract_legacy(info.path, staging)
            else:
                self._extract_zip(info.path, staging)
            self._validate_staging(staging)
            preserved.mkdir(parents=True, exist_ok=True)
            moved = True
            if self._paths.data_dir.exists():
                shutil.move(str(self._paths.data_dir), str(preserved / "data"))
            for name in ("config.json",):
                current = self._paths.base / name
                if current.exists():
                    shutil.move(str(current), str(preserved / name))
            self._paths.data_dir.mkdir(parents=True, exist_ok=True)
            if (staging / "collection.anki2").exists():
                shutil.copy2(staging / "collection.anki2", self._paths.collection_path)
            if (staging / "collection.media").exists():
                shutil.copytree(
                    staging / "collection.media",
                    self._paths.media_dir,
                    dirs_exist_ok=True,
                )
            if (staging / "config.json").exists():
                shutil.copy2(staging / "config.json", self._paths.config_path)
            if (staging / "glossolalia_ai.db").exists():
                shutil.copy2(
                    staging / "glossolalia_ai.db", self._paths.data_dir / "glossolalia_ai.db"
                )
            self._collection.open()
            log.info("restored backup %s (preserved %s)", info.path, preserved)
            return RestoreResult(
                backup=info,
                pre_restore_backup=pre_backup,
                preserved_data=preserved,
                warnings=list(info.warnings),
            )
        except Exception:
            log.exception("restore failed; rolling back")
            try:
                self._collection.close()
                if moved and (preserved / "data").exists():
                    shutil.rmtree(self._paths.data_dir, ignore_errors=True)
                    shutil.move(str(preserved / "data"), str(self._paths.data_dir))
                self._collection.open()
            except Exception:  # pragma: no cover - best effort
                log.exception("rollback failed")
            raise
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def _extract_zip(self, path: Path, destination: Path) -> None:
        with zipfile.ZipFile(path) as archive:
            archive.extractall(destination)

    def _extract_legacy(self, path: Path, destination: Path) -> None:
        shutil.copy2(path / "collection.anki2", destination / "collection.anki2")
        media = path / "collection.media"
        if media.exists():
            shutil.copytree(media, destination / "collection.media")

    @staticmethod
    def _validate_staging(staging: Path) -> None:
        collection = staging / "collection.anki2"
        if not collection.exists():
            raise BackupError("备份中缺少集合文件")
        connection = sqlite3.connect(f"file:{collection}?mode=ro", uri=True)
        try:
            # core registers a custom case-insensitive collation; register an
            # equivalent locally so integrity_check can read the indexes.
            connection.create_collation(
                "unicase",
                lambda left, right: (
                    (left.casefold() > right.casefold())
                    - (left.casefold() < right.casefold())
                ),
            )
            if connection.execute("pragma integrity_check").fetchone()[0] != "ok":
                raise BackupError("备份中的集合完整性检查失败")
            tables = {
                row[0]
                for row in connection.execute(
                    "select name from sqlite_master where type='table'"
                ).fetchall()
            }
            if not {"col", "notes", "cards"}.issubset(tables):
                raise BackupError("备份中的集合不是有效的 core 集合")
        finally:
            connection.close()

    # Deletion ----------------------------------------------------------
    def delete_backup(self, path: Path) -> None:
        target = Path(path).resolve()
        if not target.is_relative_to(self._paths.backups_dir.resolve()):
            raise BackupError("只能删除备份目录内的文件")
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink(missing_ok=True)

    # Helpers -----------------------------------------------------------
    @staticmethod
    def copy_sqlite(source: Path, target: Path) -> None:
        if not source.exists():
            raise FileNotFoundError(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
        try:
            dst = sqlite3.connect(target)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
