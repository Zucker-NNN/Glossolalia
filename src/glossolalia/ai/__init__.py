"""Glossolalia AI engine.

Layering: UI → AiLearningService → generator/prompt → Provider (Ollama/DeepSeek).
Providers and storage never import PyQt; UI never builds HTTP requests.
"""

from glossolalia.ai.errors import AiError, AiErrorKind
from glossolalia.ai.schemas import GenerationKind

__all__ = ["AiError", "AiErrorKind", "GenerationKind"]
