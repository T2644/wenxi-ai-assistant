"""Date-organized local conversation archives."""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional


class ChatStore:
    def __init__(self, data_dir: Path):
        self.root = Path(data_dir) / "chats"
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, messages: list[dict], chat_id: Optional[str] = None) -> dict:
        now = datetime.now().astimezone()
        chat_id = chat_id or uuid.uuid4().hex
        clean = [
            {"role": str(item.get("role", "")), "content": str(item.get("content", ""))}
            for item in messages
            if item.get("role") in {"user", "assistant"} and str(item.get("content", "")).strip()
        ]
        title = next((item["content"].strip().splitlines()[0] for item in clean if item["role"] == "user"), "新对话")
        record = {
            "id": chat_id,
            "title": title[:100],
            "updated_at": now.isoformat(timespec="seconds"),
            "messages": clean,
        }
        existing = next(self.root.rglob(f"{chat_id}.json"), None)
        folder = existing.parent if existing is not None else self.root / now.strftime("%Y-%m-%d")
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{chat_id}.json"
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(path)
        return record

    def list(self) -> list[dict]:
        records = []
        for path in self.root.glob("*/*.json"):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(record, dict) and isinstance(record.get("messages"), list):
                    record["path"] = str(path)
                    records.append(record)
            except (OSError, ValueError):
                continue
        return sorted(records, key=lambda item: str(item.get("updated_at", "")), reverse=True)

    def load(self, path: str) -> Optional[dict]:
        target = Path(path).resolve()
        if self.root.resolve() not in target.parents or target.suffix.lower() != ".json":
            return None
        try:
            record = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(record, dict) or not isinstance(record.get("messages"), list):
            return None
        return record

