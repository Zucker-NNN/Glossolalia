"""DeepSeek provider (OpenAI-compatible API).

The API key is read from the secret store at call time and is never logged.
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

log = logging.getLogger("glossolalia.ai.deepseek")
DEFAULT_BASE_URL = "https://api.deepseek.com/v1"


class DeepSeekProvider(BaseProvider):
    name = "deepseek"

    def __init__(self, config: ProviderConfig) -> None:
        super().__init__(config)
        self.base_url = (config.base_url or DEFAULT_BASE_URL).rstrip("/")

    def _url(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def _headers(self) -> dict[str, str]:
        if not self.config.api_key:
            raise AiError(AiErrorKind.CONFIG, "缺少 DeepSeek API Key")
        return {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }

    # Models -------------------------------------------------------------
    def list_models(self) -> list[str]:
        self.require_valid_config()
        try:
            response = requests.get(
                self._url("/models"), headers=self._headers(), timeout=self._timeout()
            )
        except requests.ConnectionError as error:
            raise AiError(
                AiErrorKind.NETWORK, "无法连接 DeepSeek API", retryable=True
            ) from error
        except requests.Timeout as error:
            raise AiError(
                AiErrorKind.TIMEOUT, "DeepSeek 响应超时", retryable=True
            ) from error
        except requests.RequestException as error:  # pragma: no cover
            raise AiError(AiErrorKind.NETWORK, str(error)) from error
        if response.status_code != 200:
            raise map_http_error(
                response.status_code, response.text, provider="deepseek"
            )
        try:
            payload = response.json()
            return sorted(model["id"] for model in payload.get("data", []))
        except (ValueError, KeyError, TypeError) as error:
            raise AiError(
                AiErrorKind.BAD_RESPONSE, "DeepSeek 模型列表格式异常"
            ) from error

    def test_connection(self) -> ConnectionResult:
        if not self.config.api_key:
            return ConnectionResult(False, "deepseek", "未配置 API Key")
        try:
            models = self.list_models()
        except AiError as error:
            return ConnectionResult(False, "deepseek", error.user_message)
        detail = f"已连接 {self.base_url}，发现 {len(models)} 个模型"
        return ConnectionResult(True, "deepseek", detail, models)

    # Generation ---------------------------------------------------------
    def _payload(self, request: ChatRequest, stream: bool) -> dict:
        payload: dict = {
            "model": request.model,
            "messages": [
                {"role": m.role, "content": m.content} for m in request.messages
            ],
            "stream": stream,
            "temperature": request.temperature,
        }
        if request.max_tokens > 0:
            payload["max_tokens"] = request.max_tokens
        if request.json_mode:
            payload["response_format"] = {"type": "json_object"}
        return payload

    def _post(self, request: ChatRequest, stream: bool) -> requests.Response:
        self.require_valid_config()
        try:
            response = requests.post(
                self._url("/chat/completions"),
                headers=self._headers(),
                json=self._payload(request, stream),
                timeout=self._timeout(),
                stream=stream,
            )
        except requests.ConnectionError as error:
            raise AiError(
                AiErrorKind.NETWORK, "无法连接 DeepSeek API", retryable=True
            ) from error
        except requests.Timeout as error:
            raise AiError(
                AiErrorKind.TIMEOUT, "DeepSeek 请求超时", retryable=True
            ) from error
        except requests.RequestException as error:  # pragma: no cover
            raise AiError(AiErrorKind.NETWORK, str(error)) from error
        if response.status_code != 200:
            raise map_http_error(
                response.status_code, response.text, provider="deepseek"
            )
        return response

    def generate(
        self, request: ChatRequest, cancel_event: threading.Event | None = None
    ) -> str:
        self.check_cancelled(cancel_event)
        started = time.monotonic()
        response = self._post(request, stream=False)
        self.check_cancelled(cancel_event)
        try:
            payload = response.json()
            content = payload["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise AiError(AiErrorKind.BAD_RESPONSE, "DeepSeek 返回格式异常") from error
        log.info(
            "deepseek generate model=%s duration=%.2fs chars=%s",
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
        self.check_cancelled(cancel_event)
        started = time.monotonic()
        response = self._post(request, stream=True)
        chunks: list[str] = []
        try:
            for raw_line in response.iter_lines(decode_unicode=True):
                self.check_cancelled(cancel_event)
                if not raw_line:
                    continue
                line = raw_line.strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    payload = json.loads(data)
                except ValueError as error:
                    raise AiError(
                        AiErrorKind.BAD_RESPONSE, "DeepSeek 流式响应格式异常"
                    ) from error
                if "error" in payload:
                    message = str(payload["error"])
                    raise AiError(AiErrorKind.UNKNOWN, message)
                choices = payload.get("choices") or []
                if not choices:
                    continue
                delta = (choices[0].get("delta") or {}).get("content") or ""
                if delta:
                    chunks.append(delta)
                    if on_delta:
                        on_delta(delta)
        finally:
            response.close()
        content = "".join(chunks)
        log.info(
            "deepseek stream model=%s duration=%.2fs chars=%s",
            request.model,
            time.monotonic() - started,
            len(content),
        )
        return content
