"""Provider factory and shared configuration adapter."""

from __future__ import annotations

from glossolalia.ai.errors import AiError, AiErrorKind
from glossolalia.ai.providers.base import BaseProvider
from glossolalia.ai.providers.deepseek import DEFAULT_BASE_URL, DeepSeekProvider
from glossolalia.ai.providers.ollama import OllamaProvider
from glossolalia.ai.schemas import ProviderConfig

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_DEEPSEEK_MODEL = "deepseek-chat"


def build_config(
    provider: str,
    *,
    base_url: str,
    api_key: str,
    model: str,
    timeout: float,
    max_retries: int,
    temperature: float,
    max_tokens: int = 0,
) -> ProviderConfig:
    if provider == "ollama":
        base_url = base_url or DEFAULT_OLLAMA_URL
    elif provider == "deepseek":
        base_url = base_url or DEFAULT_BASE_URL
        model = model or DEFAULT_DEEPSEEK_MODEL
    return ProviderConfig(
        name=provider,
        base_url=base_url,
        api_key=api_key,
        model=model,
        timeout=timeout,
        max_retries=max_retries,
        temperature=temperature,
        max_tokens=max_tokens,
    )


def create_provider(config: ProviderConfig) -> BaseProvider:
    if config.name == "ollama":
        return OllamaProvider(config)
    if config.name == "deepseek":
        return DeepSeekProvider(config)
    raise AiError(AiErrorKind.CONFIG, f"未知的服务商: {config.name}")
