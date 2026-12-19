"""本地 Ollama 对话与 Tavily 联网搜索的轻量客户端。"""
from __future__ import annotations

import json
import logging
import threading
import urllib.error
import urllib.request
from typing import Dict, Iterator, List, Optional, Sequence

from .textutils import extract_html, normalize_text

logger = logging.getLogger(__name__)


class AssistantError(Exception):
    """可直接展示给用户的助手错误。"""


class OllamaError(AssistantError):
    pass


class TavilyError(AssistantError):
    pass


class GenerationCancelled(AssistantError):
    """用户主动停止了本次生成。"""


def _normalize_ollama_url(url: str) -> str:
    value = (url or "").strip().rstrip("/")
    if not value:
        value = "http://127.0.0.1:11434"
    if not value.startswith(("http://", "https://")):
        value = "http://" + value
    return value


class _OllamaBase:
    def __init__(self, base_url: str, model: str):
        self.base_url = _normalize_ollama_url(base_url)
        self.model = (model or "qwen2.5:3b").strip() or "qwen2.5:3b"
        # 本地服务强制直连，避免被系统或环境变量中的代理影响。
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self._active_lock = threading.Lock()
        self._active_response = None

    # ------------------------------------------------------------------ basics
    def _open(self, path: str, payload: Optional[dict] = None, timeout: float = 5.0):
        url = self.base_url + path
        headers = {"Accept": "application/json", "User-Agent": "WenXiAssistant/1.0"}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
        return self._opener.open(request, timeout=timeout)

    @staticmethod
    def _http_error_detail(exc: urllib.error.HTTPError) -> str:
        try:
            raw = exc.read().decode("utf-8", errors="replace")
        except Exception:
            raw = ""
        if raw:
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict) and parsed.get("error"):
                    return str(parsed["error"])
            except ValueError:
                pass
            return raw.strip()[:300]
        return str(exc.reason)

    def _connection_error(self, exc: Exception) -> OllamaError:
        return OllamaError(
            "无法连接本地模型服务（{}）。\n"
            "请确认 Ollama 已启动、模型“{}”已下载，然后点击右上角状态重新检测。".format(
                self.base_url, self.model
            )
        )

    def list_models(self, timeout: float = 4.0) -> List[str]:
        try:
            with self._open("/api/tags", timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            raise OllamaError(f"Ollama 返回错误：{self._http_error_detail(exc)}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise self._connection_error(exc) from exc
        except ValueError as exc:
            raise OllamaError("Ollama 返回了无法解析的数据。") from exc
        models = []
        for item in data.get("models", []) if isinstance(data, dict) else []:
            name = item.get("name") or item.get("model")
            if name:
                models.append(str(name))
        return sorted(set(models))

    def cancel_active(self) -> None:
        with self._active_lock:
            response = self._active_response
        if response is not None:
            try:
                response.close()
            except Exception:
                pass


class OpenAICompatibleClient:
    """Streaming client for DeepSeek and other OpenAI-compatible chat APIs."""

    def __init__(self, base_url: str, model: str, api_key: str):
        self.base_url = (base_url or "https://api.deepseek.com").strip().rstrip("/")
        self.model = (model or "deepseek-chat").strip()
        self.api_key = (api_key or "").strip()
        self._active_lock = threading.Lock()
        self._active_response = None

    def cancel_active(self) -> None:
        with self._active_lock:
            response = self._active_response
        if response is not None:
            try:
                response.close()
            except Exception:
                pass

    def stream_chat(
        self,
        messages: Sequence[dict],
        cancel_event: Optional[threading.Event] = None,
        temperature: float = 0.2,
    ) -> Iterator[str]:
        if not self.api_key:
            raise AssistantError("请先在设置中填写所选云端模型的 API Key。")
        payload = json.dumps({
            "model": self.model,
            "messages": list(messages),
            "stream": True,
            "temperature": temperature,
        }).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            response = urllib.request.urlopen(request, timeout=240.0)
        except urllib.error.HTTPError as exc:
            detail = OllamaClient._http_error_detail(exc)
            raise AssistantError(f"云端模型请求失败（HTTP {exc.code}）：{detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise AssistantError(f"无法连接云端模型：{getattr(exc, 'reason', exc)}") from exc
        with self._active_lock:
            self._active_response = response
        try:
            for raw_line in response:
                if cancel_event is not None and cancel_event.is_set():
                    raise GenerationCancelled()
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    event = json.loads(data)
                    content = event["choices"][0].get("delta", {}).get("content")
                except (ValueError, KeyError, IndexError, TypeError):
                    continue
                if content:
                    yield str(content)
        finally:
            with self._active_lock:
                if self._active_response is response:
                    self._active_response = None
            response.close()

class OllamaClient(_OllamaBase):
    # ------------------------------------------------------------------ streaming
    def stream_chat(
        self,
        messages: Sequence[dict],
        cancel_event: Optional[threading.Event] = None,
        temperature: float = 0.2,
    ) -> Iterator[str]:
        payload = {
            "model": self.model,
            "messages": list(messages),
            "stream": True,
            "options": {
                "temperature": temperature,
                "num_ctx": 6144,
                "num_predict": 1024,
                "top_p": 0.9,
            },
        }
        if cancel_event is not None and cancel_event.is_set():
            raise GenerationCancelled()
        try:
            response = self._open("/api/chat", payload, timeout=240.0)
        except urllib.error.HTTPError as exc:
            detail = self._http_error_detail(exc)
            if exc.code == 404:
                raise OllamaError(
                    f"未找到模型“{self.model}”。请先运行：ollama pull {self.model}"
                ) from exc
            raise OllamaError(f"本地模型返回错误（HTTP {exc.code}）：{detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise self._connection_error(exc) from exc

        with self._active_lock:
            self._active_response = response
        try:
            if cancel_event is not None and cancel_event.is_set():
                raise GenerationCancelled()
            for raw_line in response:
                if cancel_event is not None and cancel_event.is_set():
                    raise GenerationCancelled()
                line = raw_line.strip()
                if not line:
                    continue
                if isinstance(line, bytes):
                    line = line.decode("utf-8", errors="replace")
                try:
                    event = json.loads(line)
                except ValueError:
                    logger.debug("忽略无法解析的 Ollama 流数据：%r", line[:120])
                    continue
                if not isinstance(event, dict):
                    continue
                if event.get("error"):
                    raise OllamaError(f"本地模型返回错误：{event['error']}")
                message = event.get("message") or {}
                content = message.get("content") or ""
                if content:
                    yield str(content)
                if event.get("done"):
                    break
        except (GenerationCancelled, OllamaError):
            raise
        except Exception as exc:
            if cancel_event is not None and cancel_event.is_set():
                raise GenerationCancelled() from exc
            raise OllamaError(f"读取本地模型输出失败：{exc}") from exc
        finally:
            with self._active_lock:
                if self._active_response is response:
                    self._active_response = None
            try:
                response.close()
            except Exception:
                pass


class TavilyClient:
    ENDPOINT = "https://api.tavily.com/search"

    def __init__(self, api_key: str):
        self.api_key = (api_key or "").strip()

    def search(self, query: str, max_results: int = 2, timeout: float = 20.0) -> List[dict]:
        if not self.api_key:
            raise TavilyError("未配置 Tavily API Key，无法进行联网搜索。")
        payload = {
            "api_key": self.api_key,
            "query": query,
            "search_depth": "basic",
            "max_results": max(1, int(max_results)),
            "include_answer": False,
            "include_raw_content": False,
        }
        request = urllib.request.Request(
            self.ENDPOINT,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                "User-Agent": "WenXiAssistant/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            messages = {
                400: "联网搜索请求无效。",
                401: "Tavily API Key 无效，请在设置中检查。",
                403: "Tavily API Key 没有访问权限，请在设置中检查。",
                429: "联网搜索请求过于频繁，请稍后再试。",
                432: "Tavily 搜索额度已用完，请稍后再试。",
                433: "Tavily 搜索额度已用完，请稍后再试。",
            }
            detail = messages.get(exc.code)
            if not detail:
                try:
                    detail = self._read_http_error(exc)
                except Exception:
                    detail = f"联网搜索失败（HTTP {exc.code}）。"
            raise TavilyError(detail) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise TavilyError(f"联网搜索暂时不可用：{getattr(exc, 'reason', exc)}") from exc
        except ValueError as exc:
            raise TavilyError("联网搜索返回了无法解析的数据。") from exc

        raw_results = data.get("results", []) if isinstance(data, dict) else []
        results: List[dict] = []
        for item in raw_results:
            if not isinstance(item, dict):
                continue
            title = normalize_text(str(item.get("title") or ""))
            url = str(item.get("url") or "")
            content = str(item.get("content") or "")
            if content and ("<" in content and ">" in content):
                content, _ = extract_html(content)
            content = normalize_text(content)
            if not url or not content:
                continue
            results.append(
                {"title": title or url, "url": url, "content": content, "score": item.get("score")}
            )
        if not results:
            raise TavilyError("联网搜索没有返回可用结果。")
        return results

    @staticmethod
    def _read_http_error(exc: urllib.error.HTTPError) -> str:
        try:
            raw = exc.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            detail = data.get("detail") or data.get("error") or data.get("message")
            if detail:
                return f"联网搜索失败（HTTP {exc.code}）：{detail}"
        except Exception:
            pass
        return f"联网搜索失败（HTTP {exc.code}）。"
