"""Ollama provider (local HTTP API).

No model is ever downloaded by Glossolalia; a missing model is reported as an
actionable error instead.  The service address is user-configurable.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable

import requests

from glossolalia.ai.errors import AiError, AiErrorKind
from glossolalia.ai.providers.base import BaseProvider, map_http_error
from glossolalia.ai.schemas import ChatRequest, ConnectionResult, ProviderConfig

log = logging.getLogger("glossolalia.ai.ollama")


class OllamaProvider(BaseProvider):
    name = "ollama"

    def __init__(self, config: ProviderConfig) -> None:
        super().__init__(config)
        self.base_url = config.base_url.rstrip("/")

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    # Models -------------------------------------------------------------
    def list_models(self) -> list[str]:
        self.require_valid_config()
        try:
            response = requests.get(self._url("/api/tags"), timeout=self._timeout())
        except requests.ConnectionError as error:
            raise AiError(
                AiErrorKind.SERVICE_UNAVAILABLE,
                f"无法连接 Ollama（{self.base_url}），请确认 ollama serve 已启动",
                retryable=True,
            ) from error
        except requests.Timeout as error:
            raise AiError(
                AiErrorKind.TIMEOUT, "Ollama 响应超时", retryable=True
            ) from error
        except requests.RequestException as error:  # pragma: no cover - defensive
            raise AiError(AiErrorKind.NETWORK, str(error)) from error
        if response.status_code != 200:
            raise map_http_error(response.status_code, response.text, provider="ollama")
        try:
            payload = response.json()
            return sorted(model["name"] for model in payload.get("models", []))
        except (ValueError, KeyError, TypeError) as error:
            raise AiError(
                AiErrorKind.BAD_RESPONSE, "Ollama 模型列表格式异常"
            ) from error

    def test_connection(self) -> ConnectionResult:
        try:
            models = self.list_models()
        except AiError as error:
            return ConnectionResult(False, "ollama", error.user_message)
        detail = f"已连接 {self.base_url}，发现 {len(models)} 个模型"
        return ConnectionResult(True, "ollama", detail, models)

    # Generation ---------------------------------------------------------
    def _payload(self, request: ChatRequest, stream: bool) -> dict:
        payload: dict = {
            "model": request.model,
            "messages": [
                {"role": m.role, "content": m.content} for m in request.messages
            ],
            "stream": stream,
            "options": {"temperature": request.temperature},
        }
        if request.max_tokens > 0:
            payload["options"]["num_predict"] = request.max_tokens
        if request.json_mode:
            payload["format"] = "json"
        return payload

    def generate(
        self, request: ChatRequest, cancel_event: threading.Event | None = None
    ) -> str:
        self.require_valid_config()
        self.check_cancelled(cancel_event)
        started = time.monotonic()
        try:
            response = requests.post(
                self._url("/api/chat"),
                json=self._payload(request, stream=False),
                timeout=self._timeout(),
            )
        except requests.ConnectionError as error:
            raise AiError(
                AiErrorKind.SERVICE_UNAVAILABLE,
                f"无法连接 Ollama（{self.base_url}）",
                retryable=True,
            ) from error
        except requests.Timeout as error:
            raise AiError(
                AiErrorKind.TIMEOUT, "Ollama 生成超时", retryable=True
            ) from error
        except requests.RequestException as error:  # pragma: no cover
            raise AiError(AiErrorKind.NETWORK, str(error)) from error
        if response.status_code != 200:
            raise map_http_error(response.status_code, response.text, provider="ollama")
        try:
            payload = response.json()
        except ValueError as error:
            raise AiError(
                AiErrorKind.BAD_RESPONSE, "Ollama 返回非 JSON 响应"
            ) from error
        if "error" in payload:
            raise self._error_from_body(str(payload["error"]))
        content = (payload.get("message") or {}).get("content") or ""
        log.info(
            "ollama generate model=%s duration=%.2fs chars=%s",
            request.model,
            time.monotonic() - started,
            len(content),
        )
        return content

    def generate_stream(
        self,
        request: ChatRequest,
        on_delta: Callable[[str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> str:
        self.require_valid_config()
        self.check_cancelled(cancel_event)
        started = time.monotonic()
        try:
            response = requests.post(
                self._url("/api/chat"),
                json=self._payload(request, stream=True),
                timeout=self._timeout(),
                stream=True,
            )
        except requests.ConnectionError as error:
            raise AiError(
                AiErrorKind.SERVICE_UNAVAILABLE,
                f"无法连接 Ollama（{self.base_url}）",
                retryable=True,
            ) from error
        except requests.Timeout as error:
            raise AiError(
                AiErrorKind.TIMEOUT, "Ollama 连接超时", retryable=True
            ) from error
        except requests.RequestException as error:  # pragma: no cover
            raise AiError(AiErrorKind.NETWORK, str(error)) from error
        if response.status_code != 200:
            raise map_http_error(response.status_code, response.text, provider="ollama")
        chunks: list[str] = []
        try:
            for line in response.iter_lines(decode_unicode=True):
                self.check_cancelled(cancel_event)
                if not line:
                    continue
                try:
                    payload = json.loads(line)
                except ValueError as error:
                    raise AiError(
                        AiErrorKind.BAD_RESPONSE, "Ollama 流式响应格式异常"
                    ) from error
                if "error" in payload:
                    raise self._error_from_body(str(payload["error"]))
                delta = (payload.get("message") or {}).get("content") or ""
                if delta:
                    chunks.append(delta)
                    if on_delta:
                        on_delta(delta)
                if payload.get("done"):
                    break
        finally:
            response.close()
        content = "".join(chunks)
        log.info(
            "ollama stream model=%s duration=%.2fs chars=%s",
            request.model,
            time.monotonic() - started,
            len(content),
        )
        return content

    @staticmethod
    def _error_from_body(message: str) -> AiError:
        lowered = message.lower()
        if "not found" in lowered or "pull" in lowered:
            return AiError(AiErrorKind.MODEL_NOT_FOUND, message)
        return AiError(AiErrorKind.BAD_RESPONSE, message)
