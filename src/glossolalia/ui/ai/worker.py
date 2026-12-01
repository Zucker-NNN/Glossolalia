"""Background Qt tasks so AI traffic never blocks the UI thread."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QThread, pyqtSignal

from glossolalia.ai.errors import AiError, AiErrorKind
from glossolalia.ai.schemas import GenerationKind, GenerationResult, WordInfo
from glossolalia.ai.service import AiLearningService


class AiGenerationTask(QThread):
    chunk = pyqtSignal(str)
    succeeded = pyqtSignal(object)
    failed = pyqtSignal(object)

    def __init__(
        self,
        service: AiLearningService,
        kind: GenerationKind,
        words: list[WordInfo],
        params: dict[str, Any],
        *,
        force_refresh: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._kind = kind
        self._words = words
        self._params = params
        self._force_refresh = force_refresh
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:  # noqa: D401 - QThread API
        try:
            result: GenerationResult = self._service.generate(
                self._kind,
                self._words,
                self._params,
                on_delta=self.chunk.emit,
                cancel_event=self.cancel_event,
                force_refresh=self._force_refresh,
            )
            self.succeeded.emit(result)
        except AiError as error:
            self.failed.emit(error)
        except Exception as error:  # pragma: no cover - defensive
            self.failed.emit(AiError(AiErrorKind.UNKNOWN, str(error)))


class AiCallTask(QThread):
    """Run a short callable (connect / list models) off the UI thread."""

    succeeded = pyqtSignal(object)
    failed = pyqtSignal(object)

    def __init__(self, func: Callable[[], Any], parent=None) -> None:
        super().__init__(parent)
        self._func = func

    def run(self) -> None:
        try:
            self.succeeded.emit(self._func())
        except AiError as error:
            self.failed.emit(error)
        except Exception as error:  # pragma: no cover - defensive
            self.failed.emit(AiError(AiErrorKind.UNKNOWN, str(error)))
