"""界面组件：侧边栏、对话气泡、来源标签与欢迎页。"""
from __future__ import annotations

import html
import math
from datetime import datetime
from typing import Callable, List, Optional, Sequence

from PySide6.QtCore import QEvent, QMimeData, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QDrag,
    QFontMetrics,
    QGuiApplication,
    QIcon,
    QPalette,
    QPixmap,
    QTextOption,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QLayout,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextBrowser,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .engine import AnswerMeta, Source
from .paths import asset_path
from .textutils import shorten

ASSISTANT_CSS = """
body { color: #2A3548; font-size: 14px; }
p { margin-top: 3px; margin-bottom: 8px; }
h1 { font-size: 20px; font-weight: 600; margin-top: 8px; margin-bottom: 6px; }
h2 { font-size: 17px; font-weight: 600; margin-top: 8px; margin-bottom: 5px; }
h3 { font-size: 15px; font-weight: 600; margin-top: 6px; margin-bottom: 4px; }
ul, ol { margin-top: 4px; margin-bottom: 8px; }
li { margin-bottom: 3px; }
a { color: #2563EB; }
code { font-family: Consolas, "Courier New"; font-size: 13px; color: #B42318; }
pre { font-family: Consolas, "Courier New"; font-size: 12px; background-color: #F6F8FB; }
blockquote { color: #667085; margin-left: 8px; }
th { background-color: #F1F5F9; color: #334155; font-weight: 600; }
td { padding: 3px; }
"""

FORMAT_SHORT = {
    "pdf": "PDF",
    "docx": "DOC",
    "pptx": "PPT",
    "xlsx": "XLS",
    "csv": "CSV",
    "txt": "TXT",
    "md": "MD",
    "html": "WEB",
    "json": "JSON",
    "url": "WEB",
    "paste": "TXT",
}

FORMAT_NAME = {
    "pdf": "PDF",
    "docx": "Word",
    "pptx": "PPT",
    "xlsx": "Excel",
    "csv": "CSV",
    "txt": "文本",
    "md": "Markdown",
    "html": "网页",
    "json": "JSON",
    "url": "网页",
    "paste": "文本",
}

FORMAT_ICON = {
    "pdf": "file_pdf",
    "docx": "file_doc",
    "pptx": "file_ppt",
    "xlsx": "file_xls",
    "csv": "file_xls",
    "txt": "file_txt",
    "md": "file_txt",
    "html": "file_web",
    "json": "file_txt",
    "url": "file_url",
    "paste": "file_txt",
}


def load_icon(name: str) -> QIcon:
    icon = QIcon(str(asset_path("icons") / f"{name}.png"))
    return icon


def logo_pixmap(logical_size: int, dpr: float = 2.0) -> QPixmap:
    pixmap = QPixmap(str(asset_path("app_logo.png")))
    if pixmap.isNull():
        return pixmap
    pixel_size = max(1, int(round(logical_size * dpr)))
    scaled = pixmap.scaled(
        pixel_size,
        pixel_size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    scaled.setDevicePixelRatio(dpr)
    return scaled


def repolish(widget: QWidget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def _now_time() -> str:
    return datetime.now().strftime("%H:%M")


class FlowLayout(QLayout):
    """自动换行的来源标签布局。"""

    def __init__(self, parent=None, margin: int = 0, h_spacing: int = 6, v_spacing: int = 6):
        super().__init__(parent)
        self._items = []
        self._h_spacing = h_spacing
        self._v_spacing = v_spacing
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int):  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        margins = self.contentsMargins()
        effective = rect.adjusted(
            margins.left(), margins.top(), -margins.right(), -margins.bottom()
        )
        x = effective.x()
        y = effective.y()
        line_height = 0
        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + self._h_spacing
            if next_x - self._h_spacing > effective.right() and line_height > 0:
                x = effective.x()
                y = y + line_height + self._v_spacing
                next_x = x + hint.width() + self._h_spacing
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


class AutoHeightTextBrowser(QTextBrowser):
    """随内容自动调整高度的 Markdown 显示区。"""

    heightChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("answerText")
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setOpenExternalLinks(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setAcceptDrops(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.document().setDocumentMargin(0)
        self.document().setDefaultStyleSheet(ASSISTANT_CSS)
        self.viewport().setAutoFillBackground(False)
        self._last_width = -1
        self._last_height = 24
        self.setFixedHeight(24)
        self.setProperty("state", "normal")

    def set_markdown(self, text: str) -> None:
        self.setMarkdown(text or "")
        QTimer.singleShot(0, self._fit_height)

    def set_html_content(self, markup: str) -> None:
        self.setHtml(markup)
        QTimer.singleShot(0, self._fit_height)

    def set_state(self, state: str) -> None:
        self.setProperty("state", state)
        repolish(self)

    def _fit_height(self) -> None:
        width = self.viewport().width()
        if width <= 20:
            width = max(240, self.width() - 2)
        if width <= 20:
            return
        if width != self._last_width:
            self._last_width = width
            self.document().setTextWidth(width)
        height = self.document().size().height()
        target = max(24, int(math.ceil(height)) + 2)
        if target != self._last_height:
            self._last_height = target
            self.setFixedHeight(target)
            self.heightChanged.emit()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            QTimer.singleShot(0, self._fit_height)


class SourceChip(QPushButton):
    activated = Signal(object)

    def __init__(self, source: Source, parent=None):
        super().__init__(parent)
        self.source = source
        self.setObjectName("sourceChip")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(15, 15))
        icon_name = "file_web" if source.kind == "web" else FORMAT_ICON.get(source.format, "file")
        self.setIcon(load_icon(icon_name))
        self.setText(shorten(source.label, 42))
        tip = source.label
        if source.url:
            tip += f"\n{source.url}"
        elif source.path:
            tip += "\n点击打开本机资料副本"
        self.setToolTip(tip)
        self.setAccessibleName(source.label)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.clicked.connect(lambda _checked=False: self.activated.emit(self.source))


class ElidedLabel(QLabel):
    """单行省略标签。

    resizeEvent 中会把显示的文本改成省略后的短文本。QLabel 的 sizeHint /
    minimumSizeHint 默认又取决于当前文本，于是“布局变窄 -> 文本变短 ->
    sizeHint 变小 -> 布局再次变窄”会在 QScrollArea 中被同步触发放大，
    极端情况下递归上千层并栈溢出（0xC00000FD）。这里让尺寸提示只取决于
    完整文本，与当前省略状态无关，并在刷新时防止重入。
    """

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full_text = text
        self._eliding = False
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self.setText(text)
        self.setToolTip(text)

    def sizeHint(self) -> QSize:  # noqa: N802
        metrics = QFontMetrics(self.font())
        # 宽度只作为首选宽度，不随省略结果变化；上限避免长文件名把侧栏撑宽。
        width = min(max(0, metrics.horizontalAdvance(self._full_text)), 200)
        return QSize(width, super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        # 最小宽度恒为 0，省略后的文本不能反向影响布局的最小宽度。
        return QSize(0, super().minimumSizeHint().height())

    def set_full_text(self, text: str) -> None:
        if text == self._full_text:
            return
        self._full_text = text
        self.setToolTip(text)
        self._refresh()

    def _refresh(self) -> None:
        if self._eliding:
            return
        self._eliding = True
        try:
            metrics = QFontMetrics(self.font())
            width = max(10, self.width())
            elided = metrics.elidedText(self._full_text, Qt.TextElideMode.ElideRight, width)
            if elided != self.text():
                self.setText(elided)
        finally:
            self._eliding = False

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._refresh()


class UserMessage(QWidget):
    def __init__(self, text: str, time_text: Optional[str] = None, parent=None):
        super().__init__(parent)
        self._text = text
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addStretch(1)

        column = QVBoxLayout()
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(5)
        meta = QHBoxLayout()
        meta.setContentsMargins(0, 0, 0, 0)
        meta.setSpacing(6)
        meta.addStretch(1)
        name = QLabel("你")
        name.setObjectName("assistantName")
        stamp = QLabel(time_text or _now_time())
        stamp.setObjectName("metaLabel")
        meta.addWidget(name)
        meta.addWidget(stamp)
        column.addLayout(meta)

        self.bubble = QLabel(text)
        self.bubble.setObjectName("userBubble")
        self.bubble.setTextFormat(Qt.TextFormat.PlainText)
        self.bubble.setWordWrap(True)
        self.bubble.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.bubble.setMaximumWidth(620)
        self.bubble.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        column.addWidget(self.bubble, 0, Qt.AlignmentFlag.AlignRight)
        outer.addLayout(column, 0)
        QTimer.singleShot(0, self._fit_bubble)
        QTimer.singleShot(35, self._fit_bubble)

    def _fit_bubble(self) -> None:
        """让短消息按内容收窄，同时为长消息保留合适的换行宽度。"""
        metrics = self.bubble.fontMetrics()
        lines = self._text.splitlines() or [self._text]
        text_width = max((metrics.horizontalAdvance(line) for line in lines), default=0)
        desired = min(620, max(52, int(text_width) + 40))
        if self.bubble.width() != desired:
            self.bubble.setFixedWidth(desired)
            self.bubble.updateGeometry()


class AssistantMessage(QWidget):
    sourceClicked = Signal(object)
    contentChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._raw = ""
        self._state = "idle"
        self._loading_prefix = ""
        self._loading_dots = 0
        self._finished = False

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(10)
        outer.setAlignment(Qt.AlignmentFlag.AlignTop)

        avatar = QLabel()
        avatar.setObjectName("avatar")
        avatar.setFixedSize(32, 32)
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setPixmap(logo_pixmap(32))
        outer.addWidget(avatar, 0, Qt.AlignmentFlag.AlignTop)

        column = QVBoxLayout()
        column.setContentsMargins(0, 2, 0, 0)
        column.setSpacing(6)

        meta = QHBoxLayout()
        meta.setContentsMargins(0, 0, 0, 0)
        meta.setSpacing(6)
        name = QLabel("文析")
        name.setObjectName("assistantName")
        stamp = QLabel(_now_time())
        stamp.setObjectName("metaLabel")
        self.status_tag = QLabel("")
        self.status_tag.setObjectName("statusTag")
        self.status_tag.hide()
        self.copy_button = QPushButton("复制")
        self.copy_button.setObjectName("copyButton")
        self.copy_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_button.setToolTip("复制回答")
        self.copy_button.hide()
        self.copy_button.clicked.connect(self._copy)
        meta.addWidget(name)
        meta.addWidget(stamp)
        meta.addWidget(self.status_tag)
        meta.addStretch(1)
        meta.addWidget(self.copy_button)
        column.addLayout(meta)

        self.card = QFrame()
        self.card.setObjectName("assistantCard")
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(14, 12, 14, 14)
        card_layout.setSpacing(10)

        self.browser = AutoHeightTextBrowser()
        self.browser.heightChanged.connect(self.contentChanged.emit)
        card_layout.addWidget(self.browser)

        self.sources_wrap = QWidget()
        sources_layout = QVBoxLayout(self.sources_wrap)
        sources_layout.setContentsMargins(0, 0, 0, 0)
        sources_layout.setSpacing(6)
        self.notice_label = QLabel()
        self.notice_label.setObjectName("noticeLabel")
        self.notice_label.setWordWrap(True)
        self.notice_label.hide()
        self.sources_title = QLabel("参考来源")
        self.sources_title.setObjectName("sourcesTitle")
        self.sources_title.hide()
        self.flow_host = QWidget()
        self.flow = FlowLayout(self.flow_host, margin=0, h_spacing=6, v_spacing=6)
        self.flow_host.hide()
        sources_layout.addWidget(self.notice_label)
        sources_layout.addWidget(self.sources_title)
        sources_layout.addWidget(self.flow_host)
        self.sources_wrap.hide()
        card_layout.addWidget(self.sources_wrap)

        column.addWidget(self.card)
        outer.addLayout(column, 1)

        self._loading_timer = QTimer(self)
        self._loading_timer.setInterval(450)
        self._loading_timer.timeout.connect(self._tick_loading)
        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(45)
        self._render_timer.timeout.connect(self._apply_markdown)
        self._copy_timer = QTimer(self)
        self._copy_timer.setSingleShot(True)
        self._copy_timer.setInterval(1500)
        self._copy_timer.timeout.connect(lambda: self.copy_button.setText("复制"))

    # ------------------------------------------------------------------ loading
    def start_loading(self, prefix: str = "正在检索资料") -> None:
        self._state = "loading"
        self._loading_prefix = prefix
        self._loading_dots = 0
        self._raw = ""
        self._finished = False
        self.copy_button.hide()
        self.status_tag.hide()
        self.browser.set_state("loading")
        self.browser.set_markdown(self._loading_prefix + "…")
        self._loading_timer.start()

    def update_loading_prefix(self, prefix: str) -> None:
        if self._state != "loading":
            return
        self._loading_prefix = prefix
        self._loading_dots = 0
        self.browser.set_markdown(prefix + "…")

    def _tick_loading(self) -> None:
        if self._state != "loading":
            self._loading_timer.stop()
            return
        self._loading_dots = (self._loading_dots % 3) + 1
        self.browser.set_state("loading")
        self.browser.set_markdown(self._loading_prefix + "." * self._loading_dots)

    # ------------------------------------------------------------------ content
    def append_text(self, delta: str) -> None:
        if not delta:
            return
        if self._state == "loading":
            self._loading_timer.stop()
            self._state = "streaming"
            self.browser.set_state("normal")
            self._raw = ""
        self._raw += delta
        if not self._render_timer.isActive():
            self._render_timer.start()

    def _apply_markdown(self) -> None:
        if self._state == "error":
            return
        self.browser.set_state("normal")
        self.browser.set_markdown(self._raw)

    def finish(self, cancelled: bool = False) -> None:
        self._loading_timer.stop()
        self._render_timer.stop()
        self._finished = True
        if self._state == "error":
            return
        self._state = "finished"
        if cancelled:
            self.status_tag.setText("已停止生成")
            self.status_tag.show()
            if not self._raw.strip():
                self.browser.set_state("normal")
                self.browser.set_html_content(
                    '<span style="color:#8A96A8;">已停止生成。</span>'
                )
                self.copy_button.hide()
                self.contentChanged.emit()
                return
        if self._raw.strip():
            self._leading_whitespace = self._raw.lstrip()
            self.browser.set_state("normal")
            self.browser.set_markdown(self._raw)
            self.copy_button.show()
        else:
            self.browser.set_state("normal")
            self.browser.set_html_content(
                '<span style="color:#8A96A8;">模型没有返回内容，请重试。</span>'
            )
            self.copy_button.hide()
        self.contentChanged.emit()

    def set_error(self, message: str) -> None:
        self._loading_timer.stop()
        self._render_timer.stop()
        self._finished = True
        self._state = "error"
        self.status_tag.hide()
        self.copy_button.hide()
        self.browser.set_state("error")
        safe = html.escape(message).replace("\n", "<br>")
        self.browser.set_html_content(
            '<p style="color:#B42318; font-weight:600; margin-bottom:6px;">回答失败</p>'
            f'<p style="color:#B42318;">{safe}</p>'
        )
        self.contentChanged.emit()

    def has_content(self) -> bool:
        return bool(self._raw.strip())

    def set_meta(self, meta: AnswerMeta) -> None:
        while self.flow.count():
            item = self.flow.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        sources = list(meta.sources or [])
        retrieval_status = f"本地检索到 {meta.local_hit_count} 个相关片段。"
        notice_text = " ".join(part for part in (retrieval_status, meta.notice) if part)
        if sources:
            self.sources_title.setText(f"参考来源 · {len(sources)}")
            self.sources_title.show()
            self.flow_host.show()
            for source in sources:
                chip = SourceChip(source)
                chip.activated.connect(self.sourceClicked.emit)
                self.flow.addWidget(chip)
            self.flow.invalidate()
            self.flow_host.updateGeometry()
        else:
            self.sources_title.hide()
            self.flow_host.hide()
        if notice_text:
            self.notice_label.setText(notice_text)
            self.notice_label.show()
        else:
            self.notice_label.hide()
        self.sources_wrap.setVisible(bool(sources) or bool(notice_text))
        if self._state == "loading":
            self.update_loading_prefix("正在阅读资料并组织回答")
        QTimer.singleShot(0, self.contentChanged.emit)

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self._raw)
        self.copy_button.setText("已复制")
        self._copy_timer.start()


class PromptTextEdit(QTextEdit):
    submitRequested = Signal()
    attachmentsDropped = Signal(list, list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("promptInput")
        self.setAcceptDrops(True)
        self.setTabChangesFocus(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setPlaceholderText("输入问题，或拖入资料作为提问附件并加入知识库…")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(52)
        self.setMaximumHeight(140)
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#98A2B3"))
        self.setPalette(palette)

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        mime = event.mimeData()
        if mime.hasFormat("application/x-wenxi-doc-id") or mime.hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        self.dragEnterEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        mime = event.mimeData()
        doc_ids = []
        if mime.hasFormat("application/x-wenxi-doc-id"):
            raw = bytes(mime.data("application/x-wenxi-doc-id")).decode("utf-8", errors="ignore")
            doc_ids = [item for item in raw.splitlines() if item]
        paths = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
        if doc_ids or paths:
            self.attachmentsDropped.emit(doc_ids, paths)
            event.acceptProposedAction()
        else:
            event.ignore()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
            event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            event.accept()
            self.submitRequested.emit()
            return
        super().keyPressEvent(event)


class WelcomePage(QWidget):
    suggestionClicked = Signal(str)

    SUGGESTIONS = [
        ("总结资料的核心内容", "summary"),
        ("提取关键数据与结论", "chart"),
        ("列出资料中的主要观点", "bulb"),
        ("这份资料适合谁阅读？", "search"),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("welcomePage")
        root = QVBoxLayout(self)
        root.setContentsMargins(42, 32, 42, 28)
        root.setSpacing(0)
        root.addStretch(3)

        content = QWidget()
        content.setMaximumWidth(760)
        content.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setPixmap(logo_pixmap(68))
        layout.addWidget(logo, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(18)

        title = QLabel("今天想从资料里了解什么？")
        title.setObjectName("heroTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        layout.addSpacing(10)

        subtitle = QLabel(
            "导入 PDF、Word、表格或网页后，我会用本地模型检索资料、归纳答案，"
            "并标出每条回答的参考来源。"
        )
        subtitle.setObjectName("heroSubtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
        layout.addSpacing(26)

        grid = QHBoxLayout()
        grid.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(12)
        right = QVBoxLayout()
        right.setSpacing(12)
        for index, (text, icon_name) in enumerate(self.SUGGESTIONS):
            button = QPushButton(text)
            button.setObjectName("suggestionCard")
            button.setIcon(load_icon(icon_name))
            button.setIconSize(QSize(18, 18))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda _checked=False, q=text: self.suggestionClicked.emit(q))
            (left if index % 2 == 0 else right).addWidget(button)
        grid.addLayout(left, 1)
        grid.addLayout(right, 1)
        layout.addLayout(grid)
        layout.addSpacing(20)

        hint_row = QHBoxLayout()
        hint_row.setSpacing(7)
        hint_row.addStretch(1)
        shield = QLabel()
        shield.setPixmap(
            QPixmap(str(asset_path("icons") / "shield.png")).scaled(
                16, 16, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        )
        hint_row.addWidget(shield)
        self.hint_label = QLabel("本地存储 · 本地检索 · 本地生成")
        self.hint_label.setObjectName("welcomeHint")
        hint_row.addWidget(self.hint_label)
        hint_row.addStretch(1)
        layout.addLayout(hint_row)

        root.addWidget(content, 0, Qt.AlignmentFlag.AlignHCenter)
        root.addStretch(4)

    def set_library_state(self, documents: int, chunks: int) -> None:
        if documents > 0:
            self.hint_label.setText(
                f"本地存储 · 已加载 {documents} 份资料 / {chunks} 个片段 · 检索与生成均在本地"
            )
        else:
            self.hint_label.setText("本地存储 · 知识库为空，点击下方「导入数据」添加资料")


class DocItem(QFrame):
    removeRequested = Signal(str)
    openRequested = Signal(str)
    selectionModeRequested = Signal(str)
    selectionChanged = Signal(str, bool)

    def __init__(
        self,
        document: dict,
        parent=None,
        selection_mode=False,
        selected=False,
        selected_ids_getter: Optional[Callable[[], Sequence[str]]] = None,
    ):
        super().__init__(parent)
        self.setObjectName("docItem")
        self.doc_id = str(document.get("id", ""))
        self.file_name = str(document.get("name", ""))
        self._drag_start = QPoint()
        self._dragged = False
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self.setMinimumHeight(54)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(7, 6, 5, 6)
        layout.setSpacing(9)

        self.selection_mode = bool(selection_mode)
        self._selected_ids_getter = selected_ids_getter
        self.select_checkbox = None
        if self.selection_mode:
            self.select_checkbox = QCheckBox()
            self.select_checkbox.setObjectName("docSelectCheckbox")
            self.select_checkbox.setChecked(bool(selected))
            self.select_checkbox.setToolTip("勾选后拖动此资料，可将全部已选资料加入提问")
            self.select_checkbox.toggled.connect(
                lambda checked, value=self.doc_id: self.selectionChanged.emit(value, checked)
            )
            layout.addWidget(self.select_checkbox)

        fmt = str(document.get("format", "txt"))
        badge = QLabel(FORMAT_SHORT.get(fmt, fmt.upper()[:3]))
        badge.setObjectName("fileBadge")
        badge.setProperty("format", fmt)
        badge.setFixedSize(34, 34)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(badge)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)
        name = ElidedLabel(str(document.get("name", "")))
        name.setObjectName("docName")
        meta = QLabel(
            f"{FORMAT_NAME.get(fmt, fmt)} · {int(document.get('chunk_count', 0))} 个片段"
        )
        meta.setObjectName("docMeta")
        text_col.addWidget(name)
        text_col.addWidget(meta)
        layout.addLayout(text_col, 1)

        remove = QToolButton()
        remove.setObjectName("docRemoveButton")
        remove.setIcon(load_icon("trash"))
        remove.setIconSize(QSize(15, 15))
        remove.setFixedSize(28, 28)
        remove.setCursor(Qt.CursorShape.PointingHandCursor)
        remove.setToolTip("移入回收站")
        remove.clicked.connect(lambda _checked=False, d=self.doc_id: self.removeRequested.emit(d))
        layout.addWidget(remove, 0, Qt.AlignmentFlag.AlignVCenter)
        remove.setVisible(not self.selection_mode)

        source = str(document.get("source", "") or "")
        selection_hint = "\n已选资料可拖入提问框" if self.selection_mode and selected else ""
        self.setToolTip(f"{document.get('name', '')}\n{source}{selection_hint}")

        for child in (badge, name, meta):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.position().toPoint()
            self._dragged = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return super().mouseMoveEvent(event)
        if (event.position().toPoint() - self._drag_start).manhattanLength() < QApplication.startDragDistance():
            return
        doc_ids = self.drag_doc_ids()
        if not doc_ids:
            return
        self._dragged = True
        mime = QMimeData()
        mime.setData("application/x-wenxi-doc-id", "\n".join(doc_ids).encode("utf-8"))
        mime.setText("\n".join(doc_ids))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)

    def drag_doc_ids(self) -> List[str]:
        if not self.selection_mode:
            return [self.doc_id]
        selected = list(self._selected_ids_getter() if self._selected_ids_getter else [])
        return selected if self.doc_id in selected else []

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and not self._dragged:
            if self.selection_mode and self.select_checkbox is not None:
                self.select_checkbox.toggle()
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def _show_context_menu(self, position: QPoint) -> None:
        menu = QMenu(self)
        open_action = QAction("打开", menu)
        copy_action = QAction("复制文件名", menu)
        multi_delete_action = QAction("选择多份资料", menu)
        open_action.triggered.connect(lambda _checked=False: self.openRequested.emit(self.doc_id))
        copy_action.triggered.connect(lambda _checked=False: QApplication.clipboard().setText(self.file_name))
        multi_delete_action.triggered.connect(
            lambda _checked=False: self.selectionModeRequested.emit(self.doc_id)
        )
        menu.addAction(open_action)
        menu.addAction(copy_action)
        menu.addSeparator()
        menu.addAction(multi_delete_action)
        menu.exec(self.mapToGlobal(position))


class Sidebar(QFrame):
    newChatRequested = Signal()
    historyRequested = Signal()
    documentOpenRequested = Signal(str)
    removeDocRequested = Signal(str)
    importRequested = Signal()
    recycleBinRequested = Signal()
    libraryDropRequested = Signal(list)
    removeDocumentsRequested = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setFixedWidth(276)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 20, 14, 18)
        root.setSpacing(0)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(0, 0, 0, 0)
        brand_row.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(38))
        logo.setFixedSize(38, 38)
        brand_row.addWidget(logo)
        brand_text = QVBoxLayout()
        brand_text.setContentsMargins(0, 0, 0, 0)
        brand_text.setSpacing(0)
        brand_name = QLabel("文析")
        brand_name.setObjectName("brandName")
        brand_tag = QLabel("本地知识助理")
        brand_tag.setObjectName("brandTagline")
        brand_text.addWidget(brand_name)
        brand_text.addWidget(brand_tag)
        brand_row.addLayout(brand_text, 1)
        root.addLayout(brand_row)
        root.addSpacing(18)

        self.new_chat_button = QPushButton("新建对话")
        self.new_chat_button.setObjectName("newChatButton")
        self.new_chat_button.setIcon(load_icon("plus_white"))
        self.new_chat_button.setIconSize(QSize(16, 16))
        self.new_chat_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_chat_button.setFixedHeight(42)
        self.new_chat_button.clicked.connect(self.newChatRequested.emit)
        root.addWidget(self.new_chat_button)
        root.addSpacing(8)
        self.history_button = QPushButton("聊天记录")
        self.history_button.setObjectName("secondaryButton")
        self.history_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.history_button.setFixedHeight(36)
        self.history_button.clicked.connect(self.historyRequested.emit)
        root.addWidget(self.history_button)
        root.addSpacing(14)

        section_row = QHBoxLayout()
        section_row.setContentsMargins(2, 0, 2, 0)
        section_row.setSpacing(7)
        section_title = QLabel("知识库")
        section_title.setObjectName("sectionTitle")
        self.count_badge = QLabel("0")
        self.count_badge.setObjectName("countBadge")
        self.count_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.trash_count_badge = QLabel("0")
        self.trash_count_badge.setObjectName("countBadge")
        self.trash_count_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.recycle_button = QToolButton()
        self.recycle_button.setObjectName("iconButton")
        self.recycle_button.setText("回收站")
        self.recycle_button.setIcon(load_icon("trash"))
        self.recycle_button.setIconSize(QSize(16, 16))
        self.recycle_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.recycle_button.setFixedSize(82, 30)
        self.recycle_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.recycle_button.setToolTip("回收站")
        self.recycle_button.clicked.connect(self.recycleBinRequested.emit)
        add_button = QToolButton()
        add_button.setObjectName("iconButton")
        add_button.setIcon(load_icon("plus_blue"))
        add_button.setIconSize(QSize(16, 16))
        add_button.setFixedSize(30, 30)
        add_button.setCursor(Qt.CursorShape.PointingHandCursor)
        add_button.setToolTip("导入资料")
        add_button.clicked.connect(self.importRequested.emit)
        section_row.addWidget(section_title)
        section_row.addWidget(self.count_badge)
        section_row.addStretch(1)
        section_row.addWidget(self.trash_count_badge)
        section_row.addWidget(self.recycle_button)
        section_row.addWidget(add_button)
        root.addLayout(section_row)
        root.addSpacing(4)

        self.doc_search = QLineEdit()
        self.doc_search.setPlaceholderText("搜索知识库资料")
        self.doc_search.setClearButtonEnabled(True)
        self.doc_search.textChanged.connect(self._filter_documents)
        root.addWidget(self.doc_search)
        root.addSpacing(5)

        self.docs_scroll = QScrollArea()
        self.docs_scroll.setObjectName("libraryDropArea")
        self.docs_scroll.setWidgetResizable(True)
        self.docs_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.docs_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.docs_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.docs_container = QWidget()
        self.docs_layout = QVBoxLayout(self.docs_container)
        self.docs_layout.setContentsMargins(0, 2, 2, 2)
        self.docs_layout.setSpacing(3)
        self.docs_layout.addStretch(1)
        self._documents = []
        self._selection_mode = False
        self._selected_doc_ids: set[str] = set()
        self.docs_scroll.setWidget(self.docs_container)

        self.selection_bar = QWidget()
        selection_layout = QHBoxLayout(self.selection_bar)
        selection_layout.setContentsMargins(0, 2, 0, 5)
        selection_layout.setSpacing(5)
        self.selection_count_label = QLabel("已选 0")
        self.selection_count_label.setObjectName("selectionCount")
        self.selection_count_label.setToolTip(
            "勾选多份资料后，拖动任一已选条目到输入框，可将所选资料作为提问附件。"
        )
        self.select_all_button = QToolButton()
        self.select_all_button.setObjectName("iconButton")
        self.select_all_button.setText("全选")
        self.select_all_button.clicked.connect(self._select_all_documents)
        self.remove_selected_button = QPushButton("移入回收站")
        self.remove_selected_button.setObjectName("batchDeleteButton")
        self.remove_selected_button.setFixedHeight(30)
        self.remove_selected_button.clicked.connect(self._request_remove_selected)
        self.cancel_selection_button = QToolButton()
        self.cancel_selection_button.setObjectName("iconButton")
        self.cancel_selection_button.setText("取消")
        self.cancel_selection_button.clicked.connect(self.clear_selection_mode)
        selection_layout.addWidget(self.selection_count_label)
        selection_layout.addWidget(self.select_all_button)
        selection_layout.addWidget(self.remove_selected_button)
        selection_layout.addWidget(self.cancel_selection_button)
        self.selection_bar.hide()
        root.addWidget(self.selection_bar)
        root.addWidget(self.docs_scroll, 1)

        service = QFrame()
        service.setObjectName("serviceCard")
        service_layout = QHBoxLayout(service)
        service_layout.setContentsMargins(11, 9, 11, 9)
        service_layout.setSpacing(9)
        self.status_dot = QLabel()
        self.status_dot.setObjectName("statusDot")
        self.status_dot.setFixedSize(8, 8)
        service_layout.addWidget(self.status_dot, 0, Qt.AlignmentFlag.AlignTop)
        service_text = QVBoxLayout()
        service_text.setContentsMargins(0, 0, 0, 0)
        service_text.setSpacing(2)
        self.service_title = QLabel("模型服务")
        self.service_title.setObjectName("serviceTitle")
        self.service_detail = QLabel("正在检测 Ollama…")
        self.service_detail.setObjectName("serviceDetail")
        self.service_detail.setWordWrap(True)
        service_text.addWidget(self.service_title)
        service_text.addWidget(self.service_detail)
        service_layout.addLayout(service_text, 1)
        root.addSpacing(10)
        root.addWidget(service)

        privacy = QHBoxLayout()
        privacy.setContentsMargins(2, 0, 2, 0)
        privacy.setSpacing(6)
        lock_icon = QLabel()
        lock_icon.setPixmap(
            QPixmap(str(asset_path("icons") / "lock.png")).scaled(
                14, 14, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        )
        privacy_label = QLabel("知识库副本保存在本机")
        privacy_label.setObjectName("privacyLabel")
        privacy.addWidget(lock_icon)
        privacy.addWidget(privacy_label)
        privacy.addStretch(1)
        root.addSpacing(10)
        root.addLayout(privacy)

        self.docs_scroll.setAcceptDrops(True)
        self.docs_scroll.viewport().setAcceptDrops(True)
        self.set_documents([])
        self.set_service("checking", "正在检测 Ollama…")

    def set_documents(self, documents: Sequence[dict], trash_count: int = 0) -> None:
        self._documents = list(documents)
        self.trash_count_badge.setText(str(trash_count))
        self.trash_count_badge.setVisible(trash_count > 0)
        self._filter_documents(self.doc_search.text())

    def _filter_documents(self, text: str = "") -> None:
        while self.docs_layout.count():
            item = self.docs_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.docs_layout.addStretch(1)
        self.count_badge.setText(str(len(self._documents)))
        needle = text.strip().casefold()
        documents = [doc for doc in self._documents if needle in str(doc.get("name", "")).casefold()]
        if not documents:
            message = "没有匹配的资料" if needle and self._documents else "知识库还是空的\n在下方导入 PDF、Word、表格或网页"
            empty = QLabel(message)
            empty.setObjectName("emptyDocs")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setWordWrap(True)
            self.docs_layout.insertWidget(0, empty)
            return
        for index, doc in enumerate(documents):
            item_widget = DocItem(
                doc,
                selection_mode=self._selection_mode,
                selected=str(doc.get("id", "")) in self._selected_doc_ids,
                selected_ids_getter=lambda: sorted(self._selected_doc_ids),
            )
            item_widget.removeRequested.connect(self.removeDocRequested.emit)
            item_widget.openRequested.connect(self.documentOpenRequested.emit)
            item_widget.selectionModeRequested.connect(self._enter_selection_mode)
            item_widget.selectionChanged.connect(self._on_document_selection_changed)
            self.docs_layout.insertWidget(index, item_widget)

    def _enter_selection_mode(self, doc_id: str) -> None:
        self._selection_mode = True
        self._selected_doc_ids = {doc_id}
        self.selection_bar.show()
        self._filter_documents(self.doc_search.text())
        self._update_selection_controls()

    def _on_document_selection_changed(self, doc_id: str, checked: bool) -> None:
        if checked:
            self._selected_doc_ids.add(doc_id)
        else:
            self._selected_doc_ids.discard(doc_id)
        self._update_selection_controls()

    def _select_all_documents(self) -> None:
        needle = self.doc_search.text().strip().casefold()
        visible = [doc for doc in self._documents if needle in str(doc.get("name", "")).casefold()]
        self._selected_doc_ids = {str(doc.get("id", "")) for doc in visible}
        self._filter_documents(self.doc_search.text())
        self._update_selection_controls()

    def _request_remove_selected(self) -> None:
        if self._selected_doc_ids:
            self.removeDocumentsRequested.emit(sorted(self._selected_doc_ids))

    def _update_selection_controls(self) -> None:
        self.selection_count_label.setText(f"已选 {len(self._selected_doc_ids)}")
        self.remove_selected_button.setEnabled(bool(self._selected_doc_ids))
        self.select_all_button.setEnabled(bool(self._documents))

    def clear_selection_mode(self) -> None:
        self._selection_mode = False
        self._selected_doc_ids.clear()
        self.selection_bar.hide()
        self._filter_documents(self.doc_search.text())

    def set_service(self, state: str, detail: str) -> None:
        self.status_dot.setProperty("state", state)
        repolish(self.status_dot)
        self.service_detail.setText(detail)

    def set_new_chat_enabled(self, enabled: bool) -> None:
        self.new_chat_button.setEnabled(enabled)
