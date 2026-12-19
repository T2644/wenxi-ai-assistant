"""多格式资料提取：PDF、Word、PPT、Excel、CSV、文本、HTML、JSON、网页与粘贴内容。"""
from __future__ import annotations

import csv
import io
import json
import logging
import os
import posixpath
import re
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple
from xml.etree import ElementTree as ET

from .textutils import decode_bytes, extract_html, normalize_text, split_text

logger = logging.getLogger(__name__)

MAX_FILE_BYTES = 120 * 1024 * 1024
MAX_EXTRACTED_CHARS = 2_000_000
MAX_WEB_BYTES = 8 * 1024 * 1024

SUPPORTED_EXTENSIONS: Dict[str, str] = {
    ".pdf": "pdf",
    ".doc": "doc",
    ".docx": "docx",
    ".wps": "wps",
    ".pptx": "pptx",
    ".xlsx": "xlsx",
    ".csv": "csv",
    ".tsv": "csv",
    ".txt": "txt",
    ".md": "md",
    ".markdown": "md",
    ".html": "html",
    ".htm": "html",
    ".json": "json",
}

OLD_OFFICE_EXTENSIONS = {".ppt", ".xls"}


class ExtractionError(Exception):
    """用户可读的资料解析错误。"""


@dataclass
class ExtractedChunk:
    text: str
    page: Optional[int] = None
    section: str = ""


@dataclass
class Extraction:
    title: str
    chunks: List[ExtractedChunk]
    pages: int = 0
    char_count: int = 0
    fmt: str = ""
    extra: dict = field(default_factory=dict)


def supported_formats_label() -> str:
    return "PDF、Word/WPS（.doc/.docx/.wps）、PPT、Excel、CSV、TXT、Markdown、HTML、JSON"


def _finalize(title: str, chunks: Sequence[ExtractedChunk], pages: int = 0, fmt: str = "") -> Extraction:
    clean: List[ExtractedChunk] = []
    total = 0
    for chunk in chunks:
        text = normalize_text(chunk.text)
        if not text:
            continue
        total += len(text)
        if total > MAX_EXTRACTED_CHARS:
            raise ExtractionError(
                "资料内容过长（超过约 200 万字），请拆分后再导入，或只导入需要的章节。"
            )
        clean.append(ExtractedChunk(text=text, page=chunk.page, section=chunk.section))
    if not clean:
        raise ExtractionError("没有从资料中提取到可用文字。")
    return Extraction(title=title, chunks=clean, pages=pages, char_count=total, fmt=fmt)


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

def _extract_pdf(path: Path) -> Extraction:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - 依赖缺失时的友好提示
        raise ExtractionError("缺少 PDF 解析组件 pypdf，请先安装 requirements.txt 中的依赖。") from exc

    try:
        reader = PdfReader(str(path))
    except Exception as exc:
        raise ExtractionError(f"无法读取 PDF：{exc}") from exc

    if getattr(reader, "is_encrypted", False):
        try:
            if reader.decrypt("") == 0:
                raise ExtractionError("该 PDF 已加密，请先解除密码保护后再导入。")
        except ExtractionError:
            raise
        except Exception as exc:
            raise ExtractionError("该 PDF 已加密，请先解除密码保护后再导入。") from exc

    page_count = len(reader.pages)
    chunks: List[ExtractedChunk] = []
    for index, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception as exc:  # 单页损坏不影响其他页面
            logger.warning("PDF 第 %s 页解析失败：%s", index, exc)
            continue
        text = normalize_text(text)
        if not text:
            continue
        for piece in split_text(text, 700, 110):
            chunks.append(ExtractedChunk(piece, page=index, section=f"第 {index} 页"))

    if not chunks:
        raise ExtractionError(
            "未能在 PDF 中提取到文字。它可能是扫描件或图片型 PDF，请先进行 OCR 文字识别。"
        )
    return _finalize(path.stem, chunks, pages=page_count, fmt="pdf")


# ---------------------------------------------------------------------------
# Word (.docx) 与 PowerPoint (.pptx)：直接读取 OOXML，避免额外重依赖
# ---------------------------------------------------------------------------

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"


def _w(tag: str) -> str:
    return f"{{{_W_NS}}}{tag}"


def _a(tag: str) -> str:
    return f"{{{_A_NS}}}{tag}"


def _docx_paragraph_text(paragraph) -> str:
    parts: List[str] = []
    for node in paragraph.iter():
        tag = node.tag
        if tag == _w("t") and node.text:
            parts.append(node.text)
        elif tag == _w("tab"):
            parts.append("\t")
        elif tag in (_w("br"), _w("cr")):
            parts.append("\n")
    return normalize_text("".join(parts))


def _extract_docx(path: Path) -> Extraction:
    try:
        with zipfile.ZipFile(path) as zf:
            xml = zf.read("word/document.xml")
    except KeyError as exc:
        try:
            return _extract_legacy_word(
                path,
                servers=["KWPS.Application", "Kwps.Application", "WPS.Application", "Word.Application"],
            )
        except ExtractionError as office_error:
            raise ExtractionError(_docx_recovery_message()) from office_error
    except (zipfile.BadZipFile, OSError) as exc:
        try:
            return _extract_legacy_word(
                path,
                servers=["KWPS.Application", "Kwps.Application", "WPS.Application", "Word.Application"],
            )
        except ExtractionError as office_error:
            raise ExtractionError(_docx_recovery_message()) from office_error

    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        try:
            return _extract_legacy_word(
                path,
                servers=["KWPS.Application", "Kwps.Application", "WPS.Application", "Word.Application"],
            )
        except ExtractionError as office_error:
            raise ExtractionError(_docx_recovery_message()) from office_error

    body = root.find(_w("body"))
    if body is None:
        try:
            return _extract_legacy_word(
                path,
                servers=["KWPS.Application", "Kwps.Application", "WPS.Application", "Word.Application"],
            )
        except ExtractionError as office_error:
            raise ExtractionError(_docx_recovery_message()) from office_error

    blocks: List[str] = []
    for child in body:
        tag = child.tag
        if tag == _w("p"):
            text = _docx_paragraph_text(child)
            if text:
                blocks.append(text)
        elif tag == _w("tbl"):
            rows: List[str] = []
            for tr in child.findall(_w("tr")):
                cells: List[str] = []
                for tc in tr.findall(_w("tc")):
                    paragraphs = [_docx_paragraph_text(p) for p in tc.findall(_w("p"))]
                    cells.append(" ".join(p for p in paragraphs if p))
                if any(cells):
                    rows.append(" | ".join(cells))
            if rows:
                blocks.append("[表格]\n" + "\n".join(rows))
    content = "\n\n".join(blocks)
    chunks = [
        ExtractedChunk(piece, page=None, section="正文")
        for piece in split_text(content, 700, 110)
    ]
    return _finalize(path.stem, chunks, pages=0, fmt="docx")


def _docx_recovery_message() -> str:
    return (
        "该文件不是可直接解析的 .docx，WPS/Word 也未能读取。它可能是旧版 .doc 文件仅改了扩展名，"
        "或文件已损坏。请在 WPS 中打开原文件，使用“另存为”并选择 Word 文档（.docx）；"
        "仅重命名文件后缀不会转换格式。"
    )


def _extract_legacy_word(path: Path, servers: Optional[Sequence[str]] = None) -> Extraction:
    """Read binary .doc/.wps documents through an installed Office COM server."""
    if os.name != "nt":
        raise ExtractionError("旧版 Word/WPS 文件需要 Windows 上已安装的 WPS Office 或 Microsoft Word。")
    try:
        import pythoncom
        import win32com.client
    except ImportError as exc:
        raise ExtractionError(
            "当前版本缺少 Office 自动化组件，请使用新版便携包或在 WPS 中另存为 .docx。"
        ) from exc

    if servers is None:
        servers = ["KWPS.Application", "Kwps.Application", "WPS.Application"]
        if path.suffix.lower() == ".doc":
            servers.append("Word.Application")
    pythoncom.CoInitialize()
    try:
        for server in servers:
            app = None
            document = None
            try:
                app = win32com.client.DispatchEx(server)
                app.Visible = False
                app.DisplayAlerts = 0
                try:
                    app.AutomationSecurity = 3
                except Exception:
                    pass
                document = app.Documents.Open(
                    str(path.resolve()),
                    ConfirmConversions=False,
                    ReadOnly=True,
                    AddToRecentFiles=False,
                )
                text = normalize_text(document.Content.Text or "")
                if not text:
                    raise ExtractionError("文档中没有可提取的文字。")
                chunks = [
                    ExtractedChunk(piece, section="正文")
                    for piece in split_text(text, 700, 110)
                ]
                return _finalize(path.stem, chunks, pages=0, fmt=path.suffix.lower()[1:])
            except ExtractionError:
                raise
            except Exception:
                continue
            finally:
                if document is not None:
                    try:
                        document.Close(False)
                    except Exception:
                        pass
                if app is not None:
                    try:
                        app.Quit()
                    except Exception:
                        pass
    finally:
        pythoncom.CoUninitialize()

    if path.suffix.lower() == ".docx":
        raise ExtractionError(_docx_recovery_message())
    raise ExtractionError(
        "无法通过本机 WPS/Word 读取该文件。请确认已安装 WPS Office 或 Microsoft Word 且自动化接口可用；"
        "也可以在 WPS 中选择“另存为 .docx”后重新导入。"
    )


def _slide_number(name: str) -> int:
    match = re.search(r"slide(\d+)\.xml$", name)
    return int(match.group(1)) if match else 0


def _extract_pptx(path: Path) -> Extraction:
    try:
        with zipfile.ZipFile(path) as zf:
            names = sorted(
                (n for n in zf.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                key=_slide_number,
            )
            if not names:
                raise ExtractionError("PowerPoint 文档中没有可读取的幻灯片。")
            chunks: List[ExtractedChunk] = []
            for name in names:
                slide_no = _slide_number(name)
                try:
                    root = ET.fromstring(zf.read(name))
                except ET.ParseError:
                    continue
                paragraphs: List[str] = []
                for paragraph in root.iter(_a("p")):
                    texts = [t.text for t in paragraph.iter(_a("t")) if t.text]
                    line = normalize_text("".join(texts))
                    if line:
                        paragraphs.append(line)
                # 表格中的文本也由 a:t 承载，上面的段落遍历已覆盖大多数情况。
                if not paragraphs:
                    continue
                content = "\n".join(paragraphs)
                for piece in split_text(content, 700, 100):
                    chunks.append(ExtractedChunk(piece, page=slide_no, section=f"幻灯片 {slide_no}"))
    except ExtractionError:
        raise
    except (zipfile.BadZipFile, OSError) as exc:
        raise ExtractionError("无法读取 PowerPoint 文档，请确认它是有效的 .pptx 文件。") from exc
    return _finalize(path.stem, chunks, pages=len(names), fmt="pptx")


# ---------------------------------------------------------------------------
# Excel (.xlsx) / CSV / TSV
# ---------------------------------------------------------------------------

_XLSX_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_XLSX_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_XLSX_PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"


def _x(tag: str) -> str:
    return f"{{{_XLSX_MAIN}}}{tag}"


def _xlsx_date_styles(zf: zipfile.ZipFile) -> List[bool]:
    """返回每个 cellXfs 样式是否表示日期。"""
    try:
        styles = ET.fromstring(zf.read("xl/styles.xml"))
    except (KeyError, ET.ParseError):
        return []
    custom: Dict[int, str] = {}
    num_fmts = styles.find(_x("numFmts"))
    if num_fmts is not None:
        for fmt in num_fmts.findall(_x("numFmt")):
            try:
                custom[int(fmt.get("numFmtId", "-1"))] = fmt.get("formatCode", "")
            except ValueError:
                continue
    builtin_date_ids = {14, 15, 16, 17, 18, 19, 20, 21, 22, 45, 46, 47}
    flags: List[bool] = []
    cell_xfs = styles.find(_x("cellXfs"))
    if cell_xfs is None:
        return flags
    for xf in cell_xfs.findall(_x("xf")):
        try:
            fmt_id = int(xf.get("numFmtId", "0"))
        except ValueError:
            fmt_id = 0
        code = custom.get(fmt_id, "")
        is_date = fmt_id in builtin_date_ids
        if not is_date and code:
            # 去掉引号里的字面量后查找日期/时间占位符。
            cleaned = re.sub(r'"[^"]*"', "", code)
            is_date = bool(re.search(r"[ymdhs]", cleaned, re.IGNORECASE))
        flags.append(is_date)
    return flags


def _excel_serial_to_text(raw: str) -> Optional[str]:
    try:
        serial = float(raw)
    except (TypeError, ValueError):
        return None
    if serial < 0 or serial > 2958465:
        return None
    try:
        value = datetime(1899, 12, 30) + timedelta(days=serial)
    except (OverflowError, ValueError):
        return None
    if abs(serial - round(serial)) < 1e-8:
        return value.strftime("%Y-%m-%d")
    return value.strftime("%Y-%m-%d %H:%M")


def _format_excel_number(raw: str) -> str:
    text = (raw or "").strip()
    try:
        number = float(text)
    except ValueError:
        return text
    if number.is_integer():
        return str(int(number))
    return format(number, ".15g")


def _xlsx_cell_text(cell, shared: Sequence[str], date_flags: Sequence[bool]) -> str:
    cell_type = cell.get("t", "n")
    value_node = cell.find(_x("v"))
    raw = value_node.text if value_node is not None else None
    if cell_type == "inlineStr":
        node = cell.find(_x("is"))
        return "".join(t.text or "" for t in node.iter(_x("t"))) if node is not None else ""
    if cell_type == "s":
        if raw is None:
            return ""
        try:
            return shared[int(raw)]
        except (ValueError, IndexError):
            return raw
    if cell_type == "b":
        return "是" if raw == "1" else ("否" if raw == "0" else (raw or ""))
    if cell_type in ("str", "e"):
        return raw or ""
    if raw is None:
        return ""
    try:
        style_index = int(cell.get("s", "0"))
    except ValueError:
        style_index = 0
    if 0 <= style_index < len(date_flags) and date_flags[style_index]:
        converted = _excel_serial_to_text(raw)
        if converted is not None:
            return converted
    return _format_excel_number(raw)


def _column_index(cell_ref: str) -> int:
    match = re.match(r"([A-Za-z]+)", cell_ref or "")
    if not match:
        return -1
    index = 0
    for char in match.group(1).upper():
        index = index * 26 + (ord(char) - ord("A") + 1)
    return index - 1


def _is_number_like(value: str) -> bool:
    text = (value or "").strip().replace(",", "")
    if not text:
        return False
    if re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}", text):
        return True
    try:
        float(text)
        return True
    except ValueError:
        return False


def _table_chunks(sheet_name: str, rows: Sequence[Sequence[str]], max_chars: int = 650) -> List[str]:
    """把表格行整理成带表头的可检索片段。"""
    cleaned: List[List[str]] = [
        [("" if cell is None else str(cell)).strip() for cell in row]
        for row in rows
    ]
    cleaned = [row for row in cleaned if any(row)]
    if not cleaned:
        return []

    has_header = any(not _is_number_like(cell) for cell in cleaned[0] if cell)
    if has_header:
        headers = [cell or f"列{i + 1}" for i, cell in enumerate(cleaned[0])]
        data_rows = cleaned[1:]
        start_row = 2
    else:
        headers = [f"列{i + 1}" for i in range(len(cleaned[0]))]
        data_rows = cleaned
        start_row = 1

    width = max([len(headers)] + [len(row) for row in data_rows])
    headers = headers + [f"列{i + 1}" for i in range(len(headers), width)]
    prefix = "工作表：{}\n表头：{}\n".format(sheet_name, " | ".join(headers))
    if not data_rows:
        return [prefix.strip()]

    lines: List[str] = []
    for offset, row in enumerate(data_rows):
        pairs: List[str] = []
        for i, value in enumerate(row):
            if value:
                header = headers[i] if i < len(headers) else f"列{i + 1}"
                pairs.append(f"{header}：{value}")
        if pairs:
            lines.append(f"第{start_row + offset}行｜" + "；".join(pairs))

    if not lines:
        return [prefix.strip()]

    chunks: List[str] = []
    current: List[str] = []
    current_len = len(prefix)
    for line in lines:
        if current and current_len + len(line) + 1 > max_chars:
            chunks.append(prefix + "\n".join(current))
            current = []
            current_len = len(prefix)
        if len(prefix) + len(line) + 1 > max_chars:
            # 极宽的行：拆分但保留表头上下文。
            long_text = prefix + line
            for piece in split_text(long_text, chunk_size=max_chars, overlap=80) or [long_text]:
                chunks.append(piece)
            continue
        current.append(line)
        current_len += len(line) + 1
    if current:
        chunks.append(prefix + "\n".join(current))
    return chunks


def _extract_xlsx(path: Path) -> Extraction:
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ExtractionError("无法读取 Excel 文件，请确认它是有效的 .xlsx 文件。") from exc

    with zf:
        try:
            workbook = ET.fromstring(zf.read("xl/workbook.xml"))
        except (KeyError, ET.ParseError) as exc:
            raise ExtractionError("Excel 文件结构不完整。") from exc
        rels_root = None
        try:
            rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        except (KeyError, ET.ParseError):
            rels_root = None
        rels: Dict[str, str] = {}
        if rels_root is not None:
            for rel in rels_root.findall(f"{{{_XLSX_PKG_REL}}}Relationship"):
                rel_id = rel.get("Id")
                target = rel.get("Target")
                if rel_id and target:
                    rels[rel_id] = target

        shared: List[str] = []
        try:
            shared_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in shared_root.findall(_x("si")):
                shared.append("".join(t.text or "" for t in si.iter(_x("t"))))
        except (KeyError, ET.ParseError):
            pass
        date_flags = _xlsx_date_styles(zf)

        sheet_nodes = workbook.findall(f".//{_x('sheet')}")
        if not sheet_nodes:
            raise ExtractionError("Excel 文件里没有工作表。")

        chunks: List[ExtractedChunk] = []
        sheet_count = 0
        for sheet in sheet_nodes:
            sheet_name = sheet.get("name") or f"Sheet{sheet_count + 1}"
            rel_id = sheet.get(f"{{{_XLSX_REL}}}id")
            target = rels.get(rel_id or "", "")
            if not target:
                continue
            if target.startswith("/"):
                sheet_path = target.lstrip("/")
            else:
                sheet_path = posixpath.normpath(posixpath.join("xl", target))
            try:
                sheet_root = ET.fromstring(zf.read(sheet_path))
            except (KeyError, ET.ParseError):
                continue
            sheet_count += 1
            rows: List[List[str]] = []
            for row_node in sheet_root.findall(f".//{_x('sheetData')}/{_x('row')}"):
                cells: Dict[int, str] = {}
                next_index = 0
                for cell in row_node.findall(_x("c")):
                    index = _column_index(cell.get("r", ""))
                    if index < 0:
                        index = next_index
                    cells[index] = _xlsx_cell_text(cell, shared, date_flags)
                    next_index = index + 1
                if not cells:
                    continue
                max_index = max(cells)
                rows.append([cells.get(i, "") for i in range(max_index + 1)])
            for text in _table_chunks(sheet_name, rows):
                chunks.append(ExtractedChunk(text, page=None, section=f"工作表 {sheet_name}"))

        if not chunks:
            raise ExtractionError("Excel 文件里没有可读取的数据。")
        return _finalize(path.stem, chunks, pages=sheet_count, fmt="xlsx")


def _sniff_csv_delimiter(text: str, suffix: str) -> str:
    if suffix == ".tsv":
        return "\t"
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        return ","


def _extract_csv(path: Path) -> Extraction:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ExtractionError(f"无法读取表格文件：{exc}") from exc
    text = decode_bytes(raw)
    if not text.strip():
        raise ExtractionError("表格文件是空的。")
    delimiter = _sniff_csv_delimiter(text, path.suffix.lower())
    try:
        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    except csv.Error as exc:
        raise ExtractionError(f"CSV 表格格式有误：{exc}") from exc
    chunks = [
        ExtractedChunk(piece, page=None, section="表格")
        for piece in _table_chunks(path.stem, rows)
    ]
    return _finalize(path.stem, chunks, pages=0, fmt="csv")


# ---------------------------------------------------------------------------
# 文本 / Markdown / JSON / HTML
# ---------------------------------------------------------------------------

def _extract_text_file(path: Path, fmt: str) -> Extraction:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ExtractionError(f"无法读取文件：{exc}") from exc
    text = normalize_text(decode_bytes(raw))
    if not text:
        raise ExtractionError("文件内容为空。")
    if fmt == "json":
        try:
            text = json.dumps(json.loads(text), ensure_ascii=False, indent=2)
        except ValueError:
            # 不是严格 JSON 时，照常当文本检索。
            pass
    chunks = [
        ExtractedChunk(piece, page=None, section="正文")
        for piece in split_text(text, 700, 110)
    ]
    return _finalize(path.stem, chunks, pages=0, fmt=fmt)


def _extract_html_file(path: Path) -> Extraction:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ExtractionError(f"无法读取网页文件：{exc}") from exc
    html = decode_bytes(raw)
    content, html_title = extract_html(html)
    if not content:
        raise ExtractionError("网页文件里没有可读取的正文。")
    chunks = [
        ExtractedChunk(piece, page=None, section="网页正文")
        for piece in split_text(content, 700, 110)
    ]
    title = html_title if html_title and len(html_title) <= 80 else path.stem
    return _finalize(title, chunks, pages=0, fmt="html")


# ---------------------------------------------------------------------------
# 网页链接 / 粘贴文本
# ---------------------------------------------------------------------------

def normalize_url(url: str) -> str:
    value = (url or "").strip()
    if not value:
        raise ExtractionError("请输入网页地址。")
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", value):
        value = "https://" + value
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ExtractionError("请输入有效的 http 或 https 网页地址。")
    # 中文路径/查询参数在直接请求前需要转为百分号编码，同时避免重复编码已有的 %XX。
    safe_path = "/:@!$&'()*+,;=%-._~"
    safe_query = "=&?/:@!$'()*+,;%-._~"
    netloc = parsed.netloc
    try:
        hostname = parsed.hostname
    except ValueError:
        hostname = None
    if hostname and any(ord(char) > 127 for char in hostname):
        try:
            encoded_host = hostname.encode("idna").decode("ascii")
        except UnicodeError as exc:
            raise ExtractionError("网页地址中的域名无法识别。") from exc
        userinfo = ""
        if parsed.username is not None:
            userinfo = urllib.parse.quote(parsed.username, safe="")
            if parsed.password is not None:
                userinfo += ":" + urllib.parse.quote(parsed.password, safe="")
            userinfo += "@"
        port = f":{parsed.port}" if parsed.port else ""
        netloc = f"{userinfo}{encoded_host}{port}"
    value = urllib.parse.urlunsplit(
        (
            parsed.scheme,
            netloc,
            urllib.parse.quote(parsed.path, safe=safe_path),
            urllib.parse.quote(parsed.query, safe=safe_query),
            parsed.fragment,
        )
    )
    return value


def _fetch_url(url: str, timeout: float = 18.0) -> Tuple[bytes, str, str]:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 WenXiAssistant/1.0"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.6",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            content_type = response.headers.get_content_type()
            raw = response.read(MAX_WEB_BYTES + 1)
            if len(raw) > MAX_WEB_BYTES:
                raise ExtractionError("网页内容过大（超过 8 MB），请改用本地文件导入。")
            charset = response.headers.get_content_charset() or ""
            return raw, content_type, charset
    except urllib.error.HTTPError as exc:
        messages = {
            401: "网页需要登录后才能访问。",
            403: "网页拒绝了访问请求。",
            404: "网页不存在（404）。",
            429: "网页访问过于频繁，请稍后再试。",
        }
        detail = messages.get(exc.code, f"网页返回了错误（HTTP {exc.code}）。")
        raise ExtractionError(detail) from exc
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        raise ExtractionError(f"无法访问该网页：{reason}") from exc
    except TimeoutError as exc:
        raise ExtractionError("访问网页超时，请检查网络后重试。") from exc


def extract_url(url: str, timeout: float = 18.0) -> Extraction:
    normalized = normalize_url(url)
    raw, content_type, charset = _fetch_url(normalized, timeout=timeout)
    if content_type not in (
        "text/html",
        "application/xhtml+xml",
        "text/plain",
        "application/xml",
        "text/xml",
    ):
        raise ExtractionError(
            f"暂不支持直接导入该链接的内容类型（{content_type or '未知'}）。"
            "请下载为 PDF、Word 或网页文件后导入。"
        )
    if charset:
        try:
            html = raw.decode(charset, errors="replace")
        except LookupError:
            html = decode_bytes(raw)
    else:
        html = decode_bytes(raw)
    content, title = extract_html(html) if content_type != "text/plain" else (normalize_text(html), "")
    if not content:
        raise ExtractionError("网页中没有可提取的正文。")
    parsed = urllib.parse.urlparse(normalized)
    display_title = title if title else (parsed.netloc or normalized)
    chunks = [
        ExtractedChunk(piece, page=None, section="网页正文")
        for piece in split_text(content, 700, 110)
    ]
    result = _finalize(display_title, chunks, pages=1, fmt="url")
    result.extra["url"] = normalized
    return result


def extract_paste(title: str, text: str) -> Extraction:
    content = normalize_text(text)
    if not content:
        raise ExtractionError("粘贴的文本是空的。")
    name = (title or "").strip() or "粘贴文本"
    chunks = [
        ExtractedChunk(piece, page=None, section="粘贴内容")
        for piece in split_text(content, 700, 110)
    ]
    return _finalize(name, chunks, pages=0, fmt="paste")


# ---------------------------------------------------------------------------
# 统一入口
# ---------------------------------------------------------------------------

def extract_file(path: Path) -> Extraction:
    path = Path(path)
    if not path.exists() or not path.is_file():
        raise ExtractionError("文件不存在或已被移动。")
    suffix = path.suffix.lower()
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ExtractionError(f"无法读取文件信息：{exc}") from exc
    if size > MAX_FILE_BYTES:
        raise ExtractionError("文件过大（超过 120 MB），请拆分后导入。")
    if suffix in OLD_OFFICE_EXTENSIONS:
        raise ExtractionError(
            f"暂不支持旧版 Office 格式（{suffix}），请另存为 .docx / .pptx / .xlsx 后再导入。"
        )
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ExtractionError(f"暂不支持 {suffix or '该'} 格式的文件。")

    if suffix == ".pdf":
        return _extract_pdf(path)
    if suffix in {".doc", ".wps"}:
        return _extract_legacy_word(path)
    if suffix == ".docx":
        return _extract_docx(path)
    if suffix == ".pptx":
        return _extract_pptx(path)
    if suffix == ".xlsx":
        return _extract_xlsx(path)
    if suffix in (".csv", ".tsv"):
        return _extract_csv(path)
    if suffix in (".html", ".htm"):
        return _extract_html_file(path)
    fmt = SUPPORTED_EXTENSIONS[suffix]
    return _extract_text_file(path, fmt)
