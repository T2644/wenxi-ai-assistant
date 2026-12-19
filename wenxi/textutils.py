"""文本清洗、编码识别与切块工具。"""
from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Iterable, List, Tuple

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")
_BLANK_LINES_RE = re.compile(r"\n{3,}")
_TRAILING_SPACE_RE = re.compile(r"[ \t]+\n")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")


def normalize_text(text: str) -> str:
    """统一换行、去除零宽字符和多余空行，同时尽量保留原文排版。"""
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    text = _ZERO_WIDTH_RE.sub("", text)
    text = _TRAILING_SPACE_RE.sub("\n", text)
    text = _MULTI_SPACE_RE.sub(" ", text)
    text = _BLANK_LINES_RE.sub("\n\n", text)
    return text.strip()


class _HTMLTextExtractor(HTMLParser):
    SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "canvas", "iframe"}
    BLOCK_TAGS = {
        "p", "div", "section", "article", "header", "footer", "main", "aside",
        "li", "ul", "ol", "tr", "table", "blockquote", "pre", "h1", "h2",
        "h3", "h4", "h5", "h6", "br", "hr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: List[str] = []
        self.title_parts: List[str] = []
        self._skip_depth = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag == "title":
            self._in_title = True
        if tag in self.SKIP_TAGS:
            self._skip_depth += 1
        elif tag in ("td", "th"):
            self.parts.append(" | ")
        elif tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_startendtag(self, tag: str, attrs) -> None:
        if tag.lower() == "br":
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1
        elif tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
            return
        if self._skip_depth:
            return
        self.parts.append(data)

    def result(self) -> Tuple[str, str]:
        return normalize_text("".join(self.parts)), normalize_text(" ".join(self.title_parts))


def extract_html(html: str) -> Tuple[str, str]:
    """从 HTML 中提取正文与标题。"""
    parser = _HTMLTextExtractor()
    try:
        parser.feed(html or "")
        parser.close()
    except Exception:
        # HTMLParser 对畸形网页很宽容，这里只是最后一道保险。
        return normalize_text(re.sub(r"<[^>]+>", " ", html or "")), ""
    return parser.result()


def decode_bytes(data: bytes) -> str:
    """面向中文资料的编码探测，不依赖第三方库。"""
    if not data:
        return ""
    if data.startswith(b"\xef\xbb\xbf"):
        candidates = ("utf-8-sig", "utf-8", "gb18030", "big5")
    elif data.startswith((b"\xff\xfe", b"\xfe\xff")):
        candidates = ("utf-16", "utf-8", "gb18030")
    else:
        candidates = ("utf-8", "gb18030", "big5", "latin-1")
    for encoding in candidates:
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


def split_text(text: str, chunk_size: int = 700, overlap: int = 110) -> List[str]:
    """按语义边界切块，中文长文本也能保持句子基本完整。"""
    text = normalize_text(text)
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks: List[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            min_pos = start + int(chunk_size * 0.55)
            positions: List[int] = []
            for sep in ("\n\n", "\n", "。", "！", "？", "；", ".", "!", "?", ";"):
                pos = text.rfind(sep, min_pos, end)
                if pos != -1:
                    positions.append(pos + len(sep))
            if positions:
                end = max(positions)
            else:
                pos = text.rfind(" ", min_pos, end)
                if pos != -1:
                    end = pos + 1
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= length:
            break
        start = max(end - overlap, start + 1)
    return chunks


def human_size(num_bytes: int) -> str:
    size = float(num_bytes or 0)
    units = ("B", "KB", "MB", "GB")
    for unit in units:
        if size < 1024 or unit == units[-1]:
            if unit == "B":
                return f"{int(size)} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def shorten(text: str, limit: int = 60) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)] + "…"


def unique_preserve(items: Iterable[str]) -> List[str]:
    seen = set()
    result: List[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result
