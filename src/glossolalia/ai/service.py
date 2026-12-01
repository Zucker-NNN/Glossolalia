"""AI orchestration: cache → provider → parse/quality → history.

The UI calls exactly one method per generation; providers stay transport-only;
all prompts, retries, caching and error mapping live here.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from glossolalia.ai import generators, prompts
from glossolalia.services import language
from glossolalia.services.language import native_name, resolve_native_language
from glossolalia.ai.errors import AiError, AiErrorKind
from glossolalia.ai.providers.base import BaseProvider
from glossolalia.ai.providers.registry import build_config, create_provider
from glossolalia.ai.schemas import (
    ChatMessage,
    ChatRequest,
    ConnectionResult,
    GenerationKind,
    GenerationRecord,
    GenerationResult,
    ProviderConfig,
    QualityReport,
    WordInfo,
)
from glossolalia.ai.secrets import SecretStore
from glossolalia.ai.storage.ai_db import AiDatabase
from glossolalia.ai.word_collector import WordCollector
from glossolalia.config.settings import AppSettings
from glossolalia.data.paths import GlossolaliaPaths
from glossolalia.services.collection_service import CollectionService

log = logging.getLogger("glossolalia.ai.service")

DIFFICULTIES = ("A2", "B1", "B2", "C1")
SCENES = ("日常对话", "购物场景", "旅行场景", "工作场景", "学术交流", "自定义场景")
EXERCISE_TYPES = ("choice", "fill", "spelling")
MAX_WORDS = 12


@dataclass(frozen=True)
class AiStatus:
    provider: str
    model: str
    base_url: str
    key_configured: bool
    secret_backend: str
    secret_warning: str


class AiLearningService:
    def __init__(
        self,
        paths: GlossolaliaPaths,
        settings: AppSettings,
        secrets: SecretStore,
        collection: CollectionService,
        *,
        provider_factory: Callable[[ProviderConfig], BaseProvider] = create_provider,
    ) -> None:
        self._paths = paths
        self._settings = settings
        self._secrets = secrets
        self._collection = collection
        self._factory = provider_factory
        self._collector = WordCollector(collection)
        self._db = AiDatabase(paths.base / "data" / "glossolalia_ai.db")
        self._db.cache_prune()
        self._inflight: set[str] = set()
        self._lock = threading.RLock()

    # Configuration ------------------------------------------------------
    def configure(self, settings: AppSettings) -> None:
        self._settings = settings

    @property
    def settings(self) -> AppSettings:
        return self._settings

    @property
    def db(self) -> AiDatabase:
        return self._db

    def close(self) -> None:
        self._db.close()

    def status(self) -> AiStatus:
        provider = self._settings.ai_provider
        key = self._secrets.get(provider) if provider == "deepseek" else ""
        return AiStatus(
            provider=provider,
            model=self._settings.ai_model,
            base_url=self._settings.ai_base_url,
            key_configured=bool(key),
            secret_backend=self._secrets.backend,
            secret_warning=self._secrets.warning,
        )

    def provider_config(
        self, provider_name: str | None = None, model: str | None = None
    ) -> ProviderConfig:
        provider = provider_name or self._settings.ai_provider
        stored_provider = self._settings.ai_provider
        base_url = self._settings.ai_base_url if provider == stored_provider else ""
        model_name = (
            model
            if model is not None
            else (self._settings.ai_model if provider == stored_provider else "")
        )
        return build_config(
            provider,
            base_url=base_url,
            api_key=self._secrets.get(provider) if provider == "deepseek" else "",
            model=model_name or "",
            timeout=self._settings.ai_timeout,
            max_retries=self._settings.ai_max_retries,
            temperature=self._settings.ai_temperature,
            max_tokens=self._settings.ai_max_tokens,
        )

    def _provider(
        self, provider_name: str | None = None, model: str | None = None
    ) -> BaseProvider:
        return self._factory(self.provider_config(provider_name, model))

    # Connection ---------------------------------------------------------
    def test_connection(self, provider_name: str | None = None) -> ConnectionResult:
        try:
            provider = self._provider(provider_name)
        except AiError as error:
            return ConnectionResult(
                False, provider_name or self._settings.ai_provider, error.user_message
            )
        return provider.test_connection()

    def list_models(self, provider_name: str | None = None) -> list[str]:
        return self._provider(provider_name).list_models()

    # Words --------------------------------------------------------------
    def collect_words(self, **kwargs: Any) -> list[WordInfo]:
        return self._collector.collect(**kwargs)

    # Generation ---------------------------------------------------------
    def cache_key(
        self,
        kind: GenerationKind,
        words: list[WordInfo],
        params: dict[str, Any],
        provider: str,
        model: str,
    ) -> str:
        payload = {
            "v": prompts.PROMPT_VERSION,
            "kind": kind.value,
            "provider": provider,
            "model": model,
            "words": sorted(word.word.casefold() for word in words),
            "params": _normalise_params(params),
        }
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def generate(
        self,
        kind: GenerationKind,
        words: list[WordInfo],
        params: dict[str, Any] | None = None,
        *,
        provider_name: str | None = None,
        model: str | None = None,
        on_delta: Callable[[str], None] | None = None,
        cancel_event: threading.Event | None = None,
        force_refresh: bool = False,
        use_cache: bool = True,
    ) -> GenerationResult:
        params = dict(params or {})
        words = [word for word in words if word.word.strip()][:MAX_WORDS]
        # 语言进入 params：既传给提示词，也进入缓存键
        params.setdefault(
            "target_language", language.resolve_target_language(self._settings, words)
        )
        params.setdefault(
            "native_language", language.resolve_native_language(self._settings)
        )
        if not words:
            raise AiError(AiErrorKind.CONFIG, "没有可用的目标单词")
        config = self.provider_config(provider_name, model)
        if not config.model and config.name == "ollama":
            # Pick the first locally installed model instead of guessing.
            try:
                models = self._provider(provider_name, model).list_models()
            except AiError:
                models = []
            if not models:
                raise AiError(
                    AiErrorKind.MODEL_NOT_FOUND,
                    "Ollama 中没有可用模型，请先执行 ollama pull <model>",
                )
            config.model = models[0]
        key = self.cache_key(kind, words, params, config.name, config.model)

        if use_cache and not force_refresh:
            cached = self._db.cache_get(key)
            if cached is not None:
                report = QualityReport(**cached.get("quality", {}))
                generation_id = self._db.add_generation(
                    provider=config.name,
                    model=config.model,
                    kind=kind.value,
                    words=[word.word for word in words],
                    note_ids=[word.note_id for word in words],
                    params=params,
                    content=cached["content"],
                    raw="",
                    quality=report.to_dict(),
                    status="cached",
                    cached=True,
                )
                log.info("cache hit kind=%s words=%s", kind.value, len(words))
                return GenerationResult(
                    generation_id=generation_id,
                    kind=kind,
                    provider=config.name,
                    model=config.model,
                    words=[word.word for word in words],
                    content=cached["content"],
                    quality=report,
                    cached=True,
                    created_at=str(cached.get("created_at", "")),
                )

        with self._lock:
            if key in self._inflight:
                raise AiError(AiErrorKind.DUPLICATE, "相同内容正在生成，请稍候")
            self._inflight.add(key)
        started = time.monotonic()
        try:
            raw, content, report = self._run_provider(
                kind, words, params, config, key, on_delta, cancel_event
            )
            duration = int((time.monotonic() - started) * 1000)
            status = "success" if not report.errors else "quality_error"
            generation_id = self._db.add_generation(
                provider=config.name,
                model=config.model,
                kind=kind.value,
                words=[word.word for word in words],
                note_ids=[word.note_id for word in words],
                params=params,
                content=content,
                raw=raw,
                quality=report.to_dict(),
                status=status,
                duration_ms=duration,
            )
            if (
                use_cache
                and not report.errors
                and not report.missing_fields
                and not report.missing_words
            ):
                self._db.cache_put(
                    key=key,
                    kind=kind.value,
                    provider=config.name,
                    model=config.model,
                    words=[word.word for word in words],
                    params=params,
                    content=content,
                    quality=report.to_dict(),
                    ttl_hours=self._settings.ai_cache_ttl_hours,
                )
            return GenerationResult(
                generation_id=generation_id,
                kind=kind,
                provider=config.name,
                model=config.model,
                words=[word.word for word in words],
                content=content,
                quality=report,
                duration_ms=duration,
                raw=raw,
            )
        except AiError as error:
            duration = int((time.monotonic() - started) * 1000)
            status = "cancelled" if error.kind == AiErrorKind.CANCELLED else "error"
            self._db.add_generation(
                provider=config.name,
                model=config.model,
                kind=kind.value,
                words=[word.word for word in words],
                note_ids=[word.note_id for word in words],
                params=params,
                content={},
                raw="",
                quality={},
                status=status,
                error=error.user_message,
                duration_ms=duration,
            )
            raise
        finally:
            with self._lock:
                self._inflight.discard(key)

    def _run_provider(
        self,
        kind: GenerationKind,
        words: list[WordInfo],
        params: dict[str, Any],
        config: ProviderConfig,
        key: str,
        on_delta: Callable[[str], None] | None,
        cancel_event: threading.Event | None,
    ) -> tuple[str, dict[str, Any], QualityReport]:
        provider = self._factory(config)
        problems = provider.validate_config()
        if problems:
            raise AiError(AiErrorKind.CONFIG, "；".join(problems))
        messages = generators.build_messages(kind, words, params)
        request = ChatRequest(
            messages=messages,
            model=config.model,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
            json_mode=True,
        )
        attempts = 1 + max(0, self._settings.ai_max_retries)
        last_error: AiError | None = None
        for attempt in range(attempts):
            if cancel_event is not None and cancel_event.is_set():
                raise AiError(AiErrorKind.CANCELLED, "用户取消")
            try:
                if on_delta is not None:
                    raw = provider.generate_stream(request, on_delta, cancel_event)
                else:
                    raw = provider.generate(request, cancel_event)
                parsed = generators.parse(kind, raw, words)
                return raw, parsed.content, parsed.quality
            except AiError as error:
                last_error = error
                if error.kind == AiErrorKind.CANCELLED:
                    raise
                if error.retryable and attempt + 1 < attempts:
                    log.warning(
                        "retrying kind=%s attempt=%s/%s reason=%s",
                        kind.value,
                        attempt + 1,
                        attempts,
                        error.kind.value,
                    )
                    time.sleep(0.6 * (attempt + 1))
                    continue
                raise
        raise last_error or AiError(AiErrorKind.UNKNOWN, "生成失败")

    def summarize_learning(
        self, stats_text: str, provider_name: str | None = None
    ) -> str:
        """Generate a Chinese learning report from real statistics text.

        This intentionally does not touch the collection or scheduling; the
        result is stored in AI history with kind "report".
        """
        config = self.provider_config(provider_name)
        provider = self._factory(config)
        problems = provider.validate_config()
        if problems:
            raise AiError(AiErrorKind.CONFIG, "；".join(problems))
        if not config.model and config.name == "ollama":
            models = provider.list_models()
            if not models:
                raise AiError(AiErrorKind.MODEL_NOT_FOUND, "Ollama 中没有可用模型")
            config.model = models[0]
        prompt = prompts.render(
            "report",
            STATS=stats_text,
            NATIVE_LANG=native_name(resolve_native_language(self._settings)),
        )
        request = ChatRequest(
            messages=[
                ChatMessage(
                    role="system",
                    content="You write concise Chinese learning reports. Output plain text only.",
                ),
                ChatMessage(role="user", content=prompt),
            ],
            model=config.model,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
        )
        started = time.monotonic()
        try:
            content = provider.generate(request)
        except AiError as error:
            self._db.add_generation(
                provider=config.name,
                model=config.model,
                kind="report",
                words=[],
                note_ids=[],
                params={},
                content={},
                raw="",
                quality={},
                status="error",
                error=error.user_message,
                duration_ms=int((time.monotonic() - started) * 1000),
            )
            raise
        forbidden = any(
            marker in content
            for marker in (
                "调整 core",
                "调整core",
                "修改调度",
                "更改调度",
                "修改日程",
                "更改日程",
                "调整复习间隔",
            )
        )
        if forbidden:
            self._db.add_generation(
                provider=config.name,
                model=config.model,
                kind="report",
                words=[],
                note_ids=[],
                params={},
                content={"summary": content},
                raw=content,
                quality={"ok": False, "reason": "scheduling_advice"},
                status="quality_error",
                error="AI 总结包含修改调度的建议，已拦截",
                duration_ms=int((time.monotonic() - started) * 1000),
            )
            raise AiError(
                AiErrorKind.BAD_RESPONSE,
                "AI 总结包含修改复习调度的建议，已拦截；请重试或换用更大的模型",
            )
        self._db.add_generation(
            provider=config.name,
            model=config.model,
            kind="report",
            words=[],
            note_ids=[],
            params={},
            content={"summary": content},
            raw=content,
            quality={"ok": bool(content.strip())},
            status="success",
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        return content

    # History / cache ----------------------------------------------------
    def history(
        self, limit: int = 30, kind: str | None = None, offset: int = 0
    ) -> list[GenerationRecord]:
        return self._db.list_generations(limit=limit, kind=kind, offset=offset)

    def delete_history(self, generation_id: int) -> None:
        self._db.delete_generation(generation_id)

    def clear_history(self) -> None:
        self._db.clear_history()

    def cache_stats(self) -> dict[str, int]:
        return self._db.stats()

    def clear_cache(self) -> None:
        self._db.cache_clear()


def _normalise_params(params: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in params.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            out[str(key)] = value
        else:
            out[str(key)] = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return out
