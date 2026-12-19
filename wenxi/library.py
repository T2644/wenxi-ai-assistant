"""SQLite 知识库：保存文档元数据、切块与本地副本。"""
from __future__ import annotations

import hashlib
import logging
import shutil
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Sequence

from .extractors import (
    ExtractionError,
    SUPPORTED_EXTENSIONS,
    extract_file,
    extract_paste,
    extract_url,
)

logger = logging.getLogger(__name__)


class LibraryError(Exception):
    """知识库存取错误。"""


@dataclass
class ImportOutcome:
    status: str  # added / skipped
    name: str
    format: str
    message: str = ""
    chunks: int = 0
    chars: int = 0
    doc_id: str = ""


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class Library:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.files_dir = self.data_dir / "files"
        self.files_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "library.db"
        self._lock = threading.RLock()
        self._init_db()

    # ---------------------------------------------------------------- database
    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connection() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    format TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT '',
                    stored_path TEXT NOT NULL DEFAULT '',
                    size INTEGER NOT NULL DEFAULT 0,
                    sha256 TEXT NOT NULL UNIQUE,
                    added_at TEXT NOT NULL,
                    pages INTEGER NOT NULL DEFAULT 0,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    char_count INTEGER NOT NULL DEFAULT 0,
                    deleted_at TEXT
                );
                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    idx INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    page INTEGER,
                    section TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(doc_id);
                """
            )
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(documents)")}
            if "deleted_at" not in columns:
                conn.execute("ALTER TABLE documents ADD COLUMN deleted_at TEXT")

    def _get_meta(self, key: str) -> Optional[str]:
        with self._connection() as conn:
            row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else None

    def _set_meta(self, key: str, value: str) -> None:
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    # ---------------------------------------------------------------- documents
    def count_documents(self) -> int:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM documents WHERE deleted_at IS NULL"
            ).fetchone()
            return int(row["n"])

    def count_chunks(self) -> int:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM chunks c JOIN documents d ON d.id = c.doc_id "
                "WHERE d.deleted_at IS NULL"
            ).fetchone()
            return int(row["n"])

    def list_documents(self) -> List[dict]:
        with self._connection() as conn:
            rows = conn.execute(
                """
                SELECT id, name, format, source_type, source, stored_path, size, sha256,
                       added_at, pages, chunk_count, char_count, deleted_at
                FROM documents
                WHERE deleted_at IS NULL
                ORDER BY added_at DESC, rowid DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def get_document(self, doc_id: str) -> Optional[dict]:
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        return dict(row) if row else None

    def all_chunks(self) -> List[dict]:
        with self._connection() as conn:
            rows = conn.execute(
                """
                SELECT c.id AS chunk_id, c.doc_id, c.idx, c.content, c.page, c.section,
                       d.name, d.format, d.source_type, d.source, d.stored_path, d.added_at
                FROM chunks c
                JOIN documents d ON d.id = c.doc_id
                WHERE d.deleted_at IS NULL
                ORDER BY d.added_at ASC, d.rowid ASC, c.idx ASC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def resolve_stored_path(self, stored_path: str) -> Optional[Path]:
        if not stored_path:
            return None
        candidate = (self.data_dir / stored_path).resolve()
        try:
            if self.files_dir.resolve() not in candidate.parents and candidate != self.files_dir.resolve():
                return None
        except OSError:
            return None
        return candidate

    def _unique_name(self, conn: sqlite3.Connection, name: str) -> str:
        name = (name or "未命名资料").strip() or "未命名资料"
        row = conn.execute(
            "SELECT 1 FROM documents WHERE name = ? AND deleted_at IS NULL LIMIT 1", (name,)
        ).fetchone()
        if row is None:
            return name
        path = Path(name)
        stem, suffix = path.stem, path.suffix
        number = 2
        while True:
            candidate = f"{stem} ({number}){suffix}"
            row = conn.execute(
                "SELECT 1 FROM documents WHERE name = ? AND deleted_at IS NULL LIMIT 1", (candidate,)
            ).fetchone()
            if row is None:
                return candidate
            number += 1

    def _find_by_sha(self, sha256: str) -> Optional[dict]:
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM documents WHERE sha256 = ?", (sha256,)).fetchone()
        return dict(row) if row else None

    def _insert_document(
        self,
        extraction,
        name: str,
        fmt: str,
        source_type: str,
        source: str,
        sha256: str,
        stored_bytes: Optional[bytes] = None,
        copy_from: Optional[Path] = None,
        size: int = 0,
    ) -> ImportOutcome:
        """把已解析完成的文档与切块写入数据库；负责生成唯一文件名。"""
        with self._lock:
            existing = self._find_by_sha(sha256)
            if existing:
                return ImportOutcome(
                    status="skipped",
                    name=existing["name"],
                    format=existing["format"],
                    doc_id=existing["id"],
                    message="知识库中已存在相同内容的资料",
                )
            doc_id = uuid.uuid4().hex
            suffix = ""
            if copy_from is not None:
                suffix = copy_from.suffix.lower()
            stored_rel = f"files/{doc_id}{suffix or '.txt'}"
            stored_abs = self.data_dir / stored_rel
            try:
                if copy_from is not None:
                    stored_abs.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        shutil.copy2(copy_from, stored_abs)
                    except OSError:
                        shutil.copyfile(copy_from, stored_abs)
                else:
                    stored_abs.parent.mkdir(parents=True, exist_ok=True)
                    stored_abs.write_bytes(stored_bytes or b"")
            except OSError as exc:
                raise LibraryError(f"保存资料副本失败：{exc}") from exc

            try:
                with self._connection() as conn:
                    final_name = self._unique_name(conn, name)
                    cur = conn.execute(
                        """
                        INSERT INTO documents(
                            id, name, format, source_type, source, stored_path, size,
                            sha256, added_at, pages, chunk_count, char_count
                        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            doc_id,
                            final_name,
                            fmt,
                            source_type,
                            source,
                            stored_rel,
                            int(size),
                            sha256,
                            _now_iso(),
                            int(extraction.pages or 0),
                            len(extraction.chunks),
                            int(extraction.char_count or 0),
                        ),
                    )
                    if cur is None:
                        raise sqlite3.DatabaseError("insert failed")
                    conn.executemany(
                        "INSERT INTO chunks(doc_id, idx, content, page, section) VALUES(?, ?, ?, ?, ?)",
                        [
                            (doc_id, i, c.text, c.page, c.section or "")
                            for i, c in enumerate(extraction.chunks)
                        ],
                    )
            except Exception:
                try:
                    stored_abs.unlink(missing_ok=True)
                except OSError:
                    pass
                raise
            return ImportOutcome(
                status="added",
                name=final_name,
                format=fmt,
                chunks=len(extraction.chunks),
                chars=int(extraction.char_count or 0),
                doc_id=doc_id,
            )

    # ---------------------------------------------------------------- imports
    def import_file(self, path: Path, source_type: str = "file") -> ImportOutcome:
        path = Path(path).expanduser()
        if not path.exists() or not path.is_file():
            raise ExtractionError("文件不存在或已被移动。")
        suffix = path.suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            raise ExtractionError(f"暂不支持 {suffix or '该'} 格式的文件。")
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise ExtractionError(f"无法读取文件：{exc}") from exc
        sha256 = hashlib.sha256(raw).hexdigest()
        existing = self._find_by_sha(sha256)
        if existing:
            return ImportOutcome(
                status="skipped",
                name=existing["name"],
                format=existing["format"],
                doc_id=existing["id"],
                message=("该资料在回收站中，请先恢复或永久删除。" if existing.get("deleted_at") else "知识库中已存在相同内容的资料"),
            )

        extraction = extract_file(path)
        fmt = extraction.fmt or SUPPORTED_EXTENSIONS[suffix]
        return self._insert_document(
            extraction=extraction,
            name=path.name,
            fmt=fmt,
            source_type=source_type,
            source=str(path.resolve()),
            sha256=sha256,
            copy_from=path,
            size=len(raw),
        )

    def import_paste(self, title: str, text: str) -> ImportOutcome:
        content = (text or "").encode("utf-8")
        sha256 = hashlib.sha256(content).hexdigest()
        existing = self._find_by_sha(sha256)
        if existing:
            return ImportOutcome(
                status="skipped",
                name=existing["name"],
                format=existing["format"],
                doc_id=existing["id"],
                message=("该资料在回收站中，请先恢复或永久删除。" if existing.get("deleted_at") else "知识库中已存在相同内容的资料"),
            )
        extraction = extract_paste(title, text)
        return self._insert_document(
            extraction=extraction,
            name=extraction.title,
            fmt="paste",
            source_type="paste",
            source=extraction.title,
            sha256=sha256,
            stored_bytes=content,
            size=len(content),
        )

    def import_url(self, url: str) -> ImportOutcome:
        extraction = extract_url(url)
        normalized = extraction.extra.get("url") or url
        sha256 = hashlib.sha256(("url:" + normalized).encode("utf-8")).hexdigest()
        existing = self._find_by_sha(sha256)
        if existing:
            return ImportOutcome(
                status="skipped",
                name=existing["name"],
                format=existing["format"],
                doc_id=existing["id"],
                message=("该网页在回收站中，请先恢复或永久删除。" if existing.get("deleted_at") else "该网页已在知识库中"),
            )
        stored_text = "\n\n".join(c.text for c in extraction.chunks).encode("utf-8")
        return self._insert_document(
            extraction=extraction,
            name=extraction.title,
            fmt="url",
            source_type="url",
            source=normalized,
            sha256=sha256,
            stored_bytes=stored_text,
            size=len(stored_text),
        )

    # ---------------------------------------------------------------- default seed
    def seed_if_needed(self, default_pdf: Path) -> Optional[ImportOutcome]:
        """首次启动时自动收录随应用附带的示例 PDF；之后不再重复收录。"""
        with self._lock:
            if self._get_meta("initialized") == "1":
                return None
            outcome: Optional[ImportOutcome] = None
            try:
                if self.count_documents() == 0 and default_pdf.exists():
                    outcome = self.import_file(default_pdf, source_type="default")
            except Exception as exc:  # 初始资料问题不应阻止应用启动
                logger.exception("初始化示例资料失败：%s", exc)
            finally:
                self._set_meta("initialized", "1")
            return outcome

    # ---------------------------------------------------------------- delete
    def remove_document(self, doc_id: str) -> bool:
        """Move a document to the recycle bin while retaining files and chunks."""
        with self._lock:
            doc = self.get_document(doc_id)
            if not doc or doc.get("deleted_at"):
                return False
            try:
                with self._connection() as conn:
                    cursor = conn.execute(
                        "UPDATE documents SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL",
                        (_now_iso(), doc_id),
                    )
            except sqlite3.Error as exc:
                raise LibraryError(f"移入回收站失败：{exc}") from exc
            return cursor.rowcount > 0

    def list_deleted_documents(self) -> List[dict]:
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT id, name, format, source_type, source, stored_path, size, sha256, "
                "added_at, pages, chunk_count, char_count, deleted_at FROM documents "
                "WHERE deleted_at IS NOT NULL ORDER BY deleted_at DESC, rowid DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def restore_document(self, doc_id: str) -> bool:
        with self._lock:
            try:
                with self._connection() as conn:
                    row = conn.execute(
                        "SELECT name FROM documents WHERE id = ? AND deleted_at IS NOT NULL",
                        (doc_id,),
                    ).fetchone()
                    if row is None:
                        return False
                    restored_name = self._unique_name(conn, row["name"])
                    cursor = conn.execute(
                        "UPDATE documents SET name = ?, deleted_at = NULL "
                        "WHERE id = ? AND deleted_at IS NOT NULL",
                        (restored_name, doc_id),
                    )
            except sqlite3.Error as exc:
                raise LibraryError(f"恢复资料失败：{exc}") from exc
            return cursor.rowcount > 0

    def permanently_delete_document(self, doc_id: str) -> bool:
        with self._lock:
            doc = self.get_document(doc_id)
            if not doc or not doc.get("deleted_at"):
                return False
            stored_abs = self.resolve_stored_path(doc.get("stored_path", ""))
            try:
                with self._connection() as conn:
                    cursor = conn.execute(
                        "DELETE FROM documents WHERE id = ? AND deleted_at IS NOT NULL",
                        (doc_id,),
                    )
            except sqlite3.Error as exc:
                raise LibraryError(f"永久删除资料失败：{exc}") from exc
            if stored_abs is not None:
                try:
                    stored_abs.unlink(missing_ok=True)
                except OSError as exc:
                    logger.warning("永久删除资料副本失败：%s", exc)
            return cursor.rowcount > 0

    def empty_trash(self) -> int:
        with self._lock:
            docs = self.list_deleted_documents()
            for doc in docs:
                self.permanently_delete_document(doc["id"])
            return len(docs)
