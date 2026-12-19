"""生成应用图标与界面图标（开发脚本）。

用法：
    python scripts/make_icons.py
依赖：PySide6、Pillow（仅构建时使用）。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image  # noqa: E402
from PySide6.QtCore import QByteArray, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
ICONS = OUT / "icons"
ICONS.mkdir(parents=True, exist_ok=True)

COLORS = {
    "slate": "#52637A",
    "slate_light": "#8A96A8",
    "muted": "#98A2B3",
    "blue": "#2563EB",
    "blue_soft": "#5B8DEF",
    "green": "#0F9F7A",
    "red": "#D64545",
    "white": "#FFFFFF",
}

BODIES = {
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "send": '<path d="M12 19V5M5.5 11.5 12 5l6.5 6.5"/>',
    "stop": '<rect x="7" y="7" width="10" height="10" rx="2.4" fill="{color}" stroke="none"/>',
    "settings": '<path d="M4 7h9M19 7h1M4 17h1M11 17h9"/>'
    '<circle cx="16" cy="7" r="2.4"/><circle cx="8" cy="17" r="2.4"/>',
    "trash": '<path d="M4 7h16M9 7V4h6v3M7 7l1 13h8l1-13M10 11v6M14 11v6"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.6 2.6 4 5.6 4 9s-1.4 6.4-4 9c-2.6-2.6-4-5.6-4-9s1.4-6.4 4-9z"/>',
    "copy": '<rect x="8" y="8" width="11" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h2"/>',
    "refresh": '<path d="M20 11a8 8 0 0 0-14.8-3M4 4v4h4M4 13a8 8 0 0 0 14.8 3M20 20v-4h-4"/>',
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
    "check": '<path d="M5 12.5l4.2 4.2L19 7"/>',
    "chevron_down": '<path d="M6 9l6 6 6-6"/>',
    "shield": '<path d="M12 3l7 3v5.5c0 4.4-2.9 7.4-7 9-4.1-1.6-7-4.6-7-9V6l7-3z"/><path d="M8.5 12l2.2 2.2 4.6-4.6"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/>',
    "paste": '<rect x="6" y="5" width="12" height="16" rx="2"/><path d="M9 5V4h6v1M9 10h6M9 14h6M9 18h3"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3A4 4 0 0 0 13 5.3l-1.5 1.5"/>'
    '<path d="M14 10a4 4 0 0 0-5.7 0l-3 3A4 4 0 0 0 11 18.7l1.5-1.5"/>',
    "file": '<path d="M6 3h7l5 5v13H6z"/><path d="M13 3v5h5"/>',
    "file_text": '<path d="M6 3h7l5 5v13H6z"/><path d="M13 3v5h5M9 12h6M9 16h4"/>',
    "upload": '<path d="M12 16V4M7 9l5-5 5 5M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>',
    "summary": '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8 9h8M8 13h8M8 17h5"/>',
    "chart": '<path d="M4 20h16M7 17v-6M12 17V7M17 17v-9"/>',
    "bulb": '<path d="M9 18h6M10 21h4M8.5 14.5a6 6 0 1 1 7 0c-.9.8-1.5 1.6-1.5 2.5h-4c0-.9-.6-1.7-1.5-2.5z"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "database": '<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/>',
    "chat": '<path d="M4 5h16v11H9l-5 4z"/><path d="M8 9h8M8 12h5"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
    "spark": '<path d="M12 2l1.9 5.6L19.5 9l-5.6 1.9L12 16.5l-1.9-5.6L4.5 9l5.6-1.4L12 2z" fill="{color}" stroke="none"/>',
}

ICON_SPECS = [
    ("plus_white", "plus", "white", 1.8),
    ("plus_blue", "plus", "blue", 1.8),
    ("send_white", "send", "white", 1.9),
    ("stop_white", "stop", "white", 1.8),
    ("settings", "settings", "slate", 1.8),
    ("settings_white", "settings", "white", 1.8),
    ("trash", "trash", "slate_light", 1.8),
    ("globe", "globe", "slate", 1.8),
    ("globe_blue", "globe", "blue", 1.8),
    ("copy", "copy", "slate", 1.8),
    ("refresh", "refresh", "slate", 1.8),
    ("close", "close", "slate", 1.9),
    ("check_white", "check", "white", 2.2),
    ("chevron_down", "chevron_down", "slate", 1.9),
    ("shield", "shield", "green", 1.8),
    ("folder", "folder", "slate", 1.8),
    ("paste", "paste", "slate", 1.8),
    ("link", "link", "slate", 1.8),
    ("file", "file", "slate", 1.8),
    ("file_text", "file_text", "slate", 1.8),
    ("upload", "upload", "blue", 1.8),
    ("summary", "summary", "blue", 1.7),
    ("chart", "chart", "blue", 1.8),
    ("bulb", "bulb", "blue", 1.7),
    ("search", "search", "blue", 1.8),
    ("lock", "lock", "green", 1.8),
    ("database", "database", "muted", 1.7),
    ("chat", "chat", "blue", 1.8),
    ("info", "info", "blue", 1.8),
    ("spark", "spark", "blue", 1.8),
    ("spark_green", "spark", "green", 1.8),
]


def icon_svg(body: str, color: str, stroke_width: float = 1.8) -> str:
    body = body.format(color=color)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="{stroke_width}" '
        f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    )


FILE_ICONS = {
    "file_pdf": ("#E5484D", "file"),
    "file_doc": ("#2563EB", "file_text"),
    "file_ppt": ("#F97316", "file_text"),
    "file_xls": ("#16A34A", "chart"),
    "file_txt": ("#64748B", "file_text"),
    "file_web": ("#0D9488", "globe"),
    "file_url": ("#0D9488", "globe"),
}

LOGO_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#2563EB"/>
      <stop offset="0.56" stop-color="#1D4ED8"/>
      <stop offset="1" stop-color="#0F766E"/>
    </linearGradient>
    <linearGradient id="fold" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#E0ECFF"/>
      <stop offset="1" stop-color="#BFDBFE"/>
    </linearGradient>
    <filter id="shadow" x="-30%" y="-30%" width="160%" height="160%">
      <feDropShadow dx="0" dy="18" stdDeviation="16" flood-color="#0B255A" flood-opacity="0.28"/>
    </filter>
  </defs>
  <rect x="28" y="28" width="456" height="456" rx="118" fill="url(#bg)"/>
  <circle cx="402" cy="110" r="112" fill="#FFFFFF" opacity="0.07"/>
  <circle cx="108" cy="420" r="132" fill="#0B255A" opacity="0.14"/>
  <g filter="url(#shadow)">
    <path d="M150 148h144l84 84v154c0 20-16 36-36 36H150c-20 0-36-16-36-36V184c0-20 16-36 36-36z"
          fill="#FFFFFF"/>
    <path d="M294 148v84h84z" fill="url(#fold)"/>
    <path d="M294 148v84h84" fill="none" stroke="#93C5FD" stroke-width="5" opacity="0.5"/>
    <path d="M166 282h146M166 328h112M166 374h132" fill="none" stroke="#2563EB"
          stroke-width="18" stroke-linecap="round"/>
    <path d="M170 235h74" fill="none" stroke="#93C5FD" stroke-width="16" stroke-linecap="round"/>
  </g>
  <path d="M410 86l12.5 33.5L456 132l-33.5 12.5L410 178l-12.5-33.5L364 132l33.5-12.5L410 86z"
        fill="#FDE68A"/>
</svg>
"""


def render_svg(svg: str, path: Path, size: int = 64) -> None:
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    image.save(str(path))


def render_file_icon(name: str, color: str, glyph: str) -> None:
    inner = BODIES[glyph].format(color="#FFFFFF")
    svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">
      <rect x="1.5" y="1.5" width="21" height="21" rx="6" fill="{color}"/>
      <g fill="none" stroke="#FFFFFF" stroke-width="1.55" stroke-linecap="round"
         stroke-linejoin="round">{inner}</g>
    </svg>
    """.strip()
    render_svg(svg, ICONS / f"{name}.png", 64)


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    for filename, body, color_key, width in ICON_SPECS:
        render_svg(icon_svg(BODIES[body], COLORS[color_key], width), ICONS / f"{filename}.png", 64)
    for filename, (color, glyph) in FILE_ICONS.items():
        render_file_icon(filename, color, glyph)

    # 应用 Logo 与 ICO
    render_svg(LOGO_SVG, OUT / "app_logo.png", 512)
    image = Image.open(OUT / "app_logo.png").convert("RGBA")
    image.resize((256, 256), Image.LANCZOS).save(OUT / "app_logo_256.png")
    image.save(
        OUT / "app.ico",
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)],
    )
    print(f"icons written to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
