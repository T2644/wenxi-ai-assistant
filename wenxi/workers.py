"""后台线程：问答、导入与模型服务检测，避免阻塞界面。"""
from __future__ import annotations

import logging
import threading
from typing import List, Sequence

from PySide6.QtCore import QThread, Signal

from .engine import AnswerMeta, DocumentAssistantEngine, ImportRequest, ImportSummary
from .llm import AssistantError, GenerationCancelled, OllamaClient

logger = logging.getLogger(__name__)


def friendly_error(exc: Exception) -> str:
    if isinstance(exc, AssistantError):
        return str(exc)
    text = str(exc).strip() or exc.__class__.__name__
    if "WinError 10061" in text or "Connection refused" in text or "积极拒绝" in text:
        return "无法连接本地模型服务，请先启动 Ollama 后重试。"
    if "timed out" in text.lower() or "timeout" in text.lower():
        return "操作超时，请检查网络或本地模型服务后重试。"
    return f"发生错误：{text}"


class QAWorker(QThread):
    status_changed = Signal(str)
    meta_ready = Signal(object)
    token = Signal(str)
    completed = Signal(str, object, bool)
    failed = Signal(str)

    def __init__(
        self,
        engine: DocumentAssistantEngine,
        question: str,
        history: Sequence[dict],
        allow_web: bool,
        attachment_ids: Sequence[str] = (),
    ):
        super().__init__()
        self.engine = engine
        self.question = question
        self.history = [dict(item) for item in history]
        self.allow_web = allow_web
        self.attachment_ids = list(attachment_ids)
        self._cancel = threading.Event()
        self._parts: List[str] = []
        self._meta: AnswerMeta | None = None

    def cancel(self) -> None:
        self._cancel.set()
        self.engine.cancel_generation()

    def _on_meta(self, meta: AnswerMeta) -> None:
        self._meta = meta
        self.meta_ready.emit(meta)

    def _on_token(self, delta: str) -> None:
        self._parts.append(delta)
        self.token.emit(delta)

    def run(self) -> None:
        try:
            answer = self.engine.answer_stream(
                self.question,
                history=self.history,
                allow_web=self.allow_web,
                on_token=self._on_token,
                on_meta=self._on_meta,
                on_status=self.status_changed.emit,
                cancel_event=self._cancel,
                attachment_ids=self.attachment_ids,
            )
            cancelled = self._cancel.is_set()
            self.completed.emit(answer, self._meta or AnswerMeta(), cancelled)
        except GenerationCancelled:
            self.completed.emit("".join(self._parts), self._meta or AnswerMeta(), True)
        except Exception as exc:
            if self._cancel.is_set():
                self.completed.emit("".join(self._parts), self._meta or AnswerMeta(), True)
            else:
                logger.exception("生成回答失败")
                self.failed.emit(friendly_error(exc))


class ImportWorker(QThread):
    progress = Signal(int, int, str)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, engine: DocumentAssistantEngine, requests: Sequence[ImportRequest]):
        super().__init__()
        self.engine = engine
        self.requests = list(requests)
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        try:
            summary = self.engine.import_requests(
                self.requests,
                on_progress=lambda index, total, name: self.progress.emit(index, total, name),
                cancel_event=self._cancel,
            )
        except Exception as exc:
            logger.exception("导入任务失败")
            self.failed.emit(friendly_error(exc))
        else:
            self.completed.emit(summary)


class OllamaCheckWorker(QThread):
    result = Signal(bool, object, str)

    def __init__(self, base_url: str, timeout: float = 4.0):
        super().__init__()
        self.client = OllamaClient(base_url, "unused")
        self.timeout = timeout

    def run(self) -> None:
        try:
            models = self.client.list_models(timeout=self.timeout)
        except Exception as exc:
            self.result.emit(False, [], friendly_error(exc))
        else:
            self.result.emit(True, models, "")
