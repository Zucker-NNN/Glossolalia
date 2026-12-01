"""Unified AI provider interface.

Providers are transport-only: they know HTTP shapes for one vendor, never
prompts, never storage, never Qt.  All user-visible error mapping goes
through :class:`glossolalia.ai.errors.AiError`.
"""

from __future__ import annotations

import logging
import threading
from abc import ABC, abstractmethod
from collections.abc import Callable

from glossolalia.ai.errors import AiError, AiErrorKind
from glossolalia.ai.schemas import ChatRequest, ConnectionResult, ProviderConfig

log = logging.getLogger("glossolalia.ai.provider")


class BaseProvider(ABC):
    name: str = "base"

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config

    # Configuration ------------------------------------------------------
    def validate_config(self) -> list[str]:
        return self.config.validate()

    def require_valid_config(self) -> None:
        problems = self.validate_config()
        if problems:
            raise AiError(AiErrorKind.CONFIG, "；".join(problems))

    # Capabilities -------------------------------------------------------
    @abstractmethod
    def list_models(self) -> list[str]:
        """Return available model ids (may raise AiError)."""

    @abstractmethod
    def test_connection(self) -> ConnectionResult:
        """Lightweight health check; must not raise for expected failures."""

    @abstractmethod
    def generate(
        self, request: ChatRequest, cancel_event: threading.Event | None = None
    ) -> str:
        """Blocking completion returning the full text."""

    @abstractmethod
    def generate_stream(
        self,
        request: ChatRequest,
        on_delta: Callable[[str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> str:
        """Streaming completion; on_delta receives incremental text."""

    # Helpers ------------------------------------------------------------
    @staticmethod
    def check_cancelled(cancel_event: threading.Event | None) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise AiError(AiErrorKind.CANCELLED, "用户取消")

    def _timeout(self) -> tuple[float, float]:
        # (connect, read); keep connect snappy so a dead local service fails fast.
        connect = min(8.0, max(0.5, self.config.timeout / 4))
        return (connect, max(0.5, self.config.timeout))


# Shared HTTP status mapping for both vendors.
def map_http_error(status: int, body: str, *, provider: str) -> AiError:
    snippet = (body or "").strip().replace("\n", " ")[:200]
    lowered = snippet.lower()
    if status in (401, 403):
        return AiError(AiErrorKind.AUTH, f"{provider} HTTP {status}: {snippet}")
    if status == 402 or "insufficient balance" in lowered or "quota" in lowered:
        return AiError(AiErrorKind.QUOTA, f"{provider} HTTP {status}: {snippet}")
    if status == 429:
        return AiError(AiErrorKind.RATE_LIMIT, f"{provider} HTTP {status}: {snippet}")
    if status == 404 and ("model" in lowered or provider == "ollama"):
        return AiError(AiErrorKind.MODEL_NOT_FOUND, f"{provider} HTTP 404: {snippet}")
    if status == 400 and "model" in lowered:
        return AiError(AiErrorKind.MODEL_NOT_FOUND, f"{provider} HTTP 400: {snippet}")
    if status >= 500:
        return AiError(
            AiErrorKind.SERVICE_UNAVAILABLE,
            f"{provider} HTTP {status}: {snippet}",
            retryable=True,
        )
    return AiError(AiErrorKind.UNKNOWN, f"{provider} HTTP {status}: {snippet}")
