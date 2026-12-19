"""应用设置读写。"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

DEFAULT_SETTINGS: dict[str, Any] = {
    "provider": "ollama",
    "ollama_url": "http://127.0.0.1:11434",
    "model": "qwen2.5:3b",
    "api_base_url": "https://api.deepseek.com",
    "api_model": "deepseek-chat",
    "api_key": "",
    "web_enabled": True,
    "tavily_api_key": "",
    "last_import_dir": "",
    "agent_prompt_id": "knowledge_first",
}


class SettingsStore:
    """把设置保存在用户数据目录，读写均为原子操作。"""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.data: dict[str, Any] = {}
        self.load()

    def load(self) -> None:
        loaded: dict[str, Any] = {}
        if self.path.exists():
            try:
                with self.path.open("r", encoding="utf-8") as fh:
                    value = json.load(fh)
                if isinstance(value, dict):
                    loaded = value
            except (OSError, ValueError):
                loaded = {}
        merged = dict(DEFAULT_SETTINGS)
        merged.update({k: v for k, v in loaded.items() if k in DEFAULT_SETTINGS})
        # 命令行环境变量优先，便于用户不把密钥写进磁盘。
        if os.environ.get("TAVILY_API_KEY", "").strip():
            merged["tavily_api_key"] = os.environ["TAVILY_API_KEY"].strip()
        if os.environ.get("OLLAMA_HOST", "").strip():
            host = os.environ["OLLAMA_HOST"].strip()
            if not host.startswith(("http://", "https://")):
                host = "http://" + host
            merged["ollama_url"] = host.rstrip("/")
        merged["web_enabled"] = bool(merged.get("web_enabled", True))
        self.data = merged

    def save(self) -> None:
        with self._lock:
            temp = self.path.with_suffix(self.path.suffix + ".tmp")
            with temp.open("w", encoding="utf-8") as fh:
                json.dump(self.data, fh, ensure_ascii=False, indent=2)
            os.replace(temp, self.path)

    def update(self, **values: Any) -> None:
        with self._lock:
            for key, value in values.items():
                if key in DEFAULT_SETTINGS:
                    self.data[key] = value
            self.save()

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def effective_tavily_key(self) -> str:
        return os.environ.get("TAVILY_API_KEY", "").strip() or str(
            self.data.get("tavily_api_key", "")
        ).strip()
