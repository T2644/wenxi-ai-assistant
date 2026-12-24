"""主窗口：侧边栏、问答区与底部多方式导入。"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, QThread, QTimer, QUrl
from PySide6.QtGui import (
    QAction,
    QColor,
    QDesktopServices,
    QDragEnterEvent,
    QDropEvent,
    QIcon,
    QKeySequence,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .dialogs import (
    ChatHistoryDialog,
    PasteTextDialog,
    PromptPreviewDialog,
    RecycleBinDialog,
    SettingsDialog,
    UrlDialog,
)
from .chat_store import ChatStore
from .engine import DocumentAssistantEngine, ImportRequest, ImportSummary
from .extractors import SUPPORTED_EXTENSIONS, supported_formats_label
from .paths import APP_DISPLAY_NAME, APP_VERSION, asset_path
from .theme import build_stylesheet
from .widgets import (
    AssistantMessage,
    PromptTextEdit,
    Sidebar,
    UserMessage,
    WelcomePage,
    load_icon,
    repolish,
)
from .workers import ImportWorker, OllamaCheckWorker, QAWorker, friendly_error

logger = logging.getLogger(__name__)

FILE_FILTER = (
    "所有支持的资料 ("
    "*.pdf *.doc *.docx *.wps *.pptx *.xlsx *.csv *.tsv *.txt *.md *.markdown *.html *.htm *.json);;"
    "PDF 文档 (*.pdf);;"
    "Word / WPS 文档 (*.doc *.docx *.wps);;"
    "PowerPoint 演示文稿 (*.pptx);;"
    "Excel 表格 (*.xlsx);;"
    "CSV / TSV 表格 (*.csv *.tsv);;"
    "文本与网页 (*.txt *.md *.markdown *.html *.htm *.json)"
)

MAX_FOLDER_FILES = 300


class DropOverlay(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("dropOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.hide()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.addStretch(1)
        card = QFrame()
        card.setObjectName("dropCard")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        card.setMaximumWidth(460)
        card.setMinimumHeight(210)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(36, 28, 36, 28)
        card_layout.setSpacing(10)
        card_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon = QLabel()
        icon.setObjectName("dropIcon")
        icon.setFixedSize(58, 58)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setPixmap(
            QPixmap(str(asset_path("icons") / "upload.png")).scaled(
                26,
                26,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        title = QLabel("松开即可导入资料")
        title.setObjectName("dropTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle = QLabel("支持 PDF、Word、PPT、Excel、CSV、文本与网页")
        subtitle.setObjectName("dropSubtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)
        card_layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignHCenter)
        card_layout.addWidget(title)
        card_layout.addWidget(subtitle)
        layout.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)


class MainWindow(QMainWindow):
    def __init__(self, engine: DocumentAssistantEngine):
        super().__init__()
        self.engine = engine
        self.chat_store = ChatStore(engine.data_dir)
        self.setWindowTitle(f"{APP_DISPLAY_NAME} v{APP_VERSION}")
        self.setWindowIcon(QIcon(str(asset_path("app.ico"))))
        self.setMinimumSize(900, 600)
        self.resize(1300, 860)
        self._center_window()
        self.setAcceptDrops(True)

        self._qa_worker: Optional[QAWorker] = None
        self._import_worker: Optional[ImportWorker] = None
        self._check_worker: Optional[OllamaCheckWorker] = None
        self._history: List[dict] = []
        self._chat_messages: List[dict] = []
        self._chat_id: Optional[str] = None
        self._attached_doc_ids: List[str] = []
        self._attach_import_results = False
        self._current_bubble: Optional[AssistantMessage] = None
        self._current_question: str = ""
        self._is_generating = False
        self._cancel_requested = False
        self._is_importing = False
        self._follow_bottom = True

        self._toast_label: Optional[QLabel] = None
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._hide_toast)
        self._drop_overlay: Optional[DropOverlay] = None

        self._build_ui()
        self.setStyleSheet(build_stylesheet(asset_path("")))
        self._apply_initial_state()

        # 打开时检测本地模型服务，避免阻塞界面启动。
        QTimer.singleShot(220, self._check_service)
        self._install_shortcuts()

    # ------------------------------------------------------------------ window
    def _center_window(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        available = screen.availableGeometry()
        width = min(1300, max(self.minimumWidth(), available.width() - 80))
        height = min(860, max(self.minimumHeight(), available.height() - 80))
        self.resize(width, height)
        frame = self.frameGeometry()
        frame.moveCenter(available.center())
        self.move(frame.topLeft())

    def _install_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self._new_chat)
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self._import_files)
        QShortcut(QKeySequence("Ctrl+,"), self, activated=self._open_settings)

    # ------------------------------------------------------------------ build ui
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("root")
        central.setAcceptDrops(True)
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.sidebar = Sidebar()
        self.sidebar.docs_scroll.viewport().installEventFilter(self)
        self.sidebar.libraryDropRequested.connect(self._import_files)
        root_layout.addWidget(self.sidebar)

        main_area = QWidget()
        main_area.setObjectName("mainArea")
        main_layout = QVBoxLayout(main_area)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        root_layout.addWidget(main_area, 1)

        # ---------------------------- header
        header = QWidget()
        header.setObjectName("headerBar")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(28, 20, 28, 12)
        header_layout.setSpacing(10)
        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(2)
        self.page_title = QLabel("智能问答")
        self.page_title.setObjectName("pageTitle")
        self.page_subtitle = QLabel("基于本地资料回答，并标注可追溯的来源")
        self.page_subtitle.setObjectName("pageSubtitle")
        title_col.addWidget(self.page_title)
        title_col.addWidget(self.page_subtitle)
        header_layout.addLayout(title_col)
        header_layout.addStretch(1)

        self.status_button = QPushButton("● 正在检测模型…")
        self.status_button.setObjectName("statusPill")
        self.status_button.setProperty("state", "checking")
        self.status_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.status_button.setToolTip("点击重新检测本地模型服务")
        self.status_button.clicked.connect(self._check_service)
        header_layout.addWidget(self.status_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self.settings_button = QToolButton()
        self.settings_button.setObjectName("iconButton")
        self.settings_button.setIcon(load_icon("settings"))
        self.settings_button.setIconSize(QSize(19, 19))
        self.settings_button.setFixedSize(36, 36)
        self.settings_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_button.setToolTip("设置")
        self.settings_button.clicked.connect(self._open_settings)
        header_layout.addWidget(self.settings_button, 0, Qt.AlignmentFlag.AlignVCenter)
        main_layout.addWidget(header)

        # ---------------------------- body
        self.body_stack = QStackedWidget()
        self.body_stack.setObjectName("bodyStack")
        self.welcome = WelcomePage()
        self.welcome.suggestionClicked.connect(self._on_suggestion)
        self.chat_page = QWidget()
        self.chat_page.setObjectName("chatPage")
        chat_page_layout = QVBoxLayout(self.chat_page)
        chat_page_layout.setContentsMargins(0, 0, 0, 0)
        chat_page_layout.setSpacing(0)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("chatScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll_content = QWidget()
        self.scroll_content.setObjectName("scrollContent")
        scroll_layout = QHBoxLayout(self.scroll_content)
        scroll_layout.setContentsMargins(28, 8, 28, 18)
        scroll_layout.setSpacing(0)
        scroll_layout.addStretch(1)
        self.chat_column = QWidget()
        self.chat_column.setObjectName("chatColumn")
        self.chat_column.setMaximumWidth(940)
        self.chat_column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.chat_column_layout = QVBoxLayout(self.chat_column)
        self.chat_column_layout.setContentsMargins(0, 0, 0, 0)
        self.chat_column_layout.setSpacing(18)
        self.chat_column_layout.addStretch(1)
        scroll_layout.addWidget(self.chat_column, 100)
        scroll_layout.addStretch(1)
        self.scroll.setWidget(self.scroll_content)
        self.scroll.verticalScrollBar().valueChanged.connect(self._on_scroll_value)
        chat_page_layout.addWidget(self.scroll)
        self.body_stack.addWidget(self.welcome)
        self.body_stack.addWidget(self.chat_page)
        main_layout.addWidget(self.body_stack, 1)

        # ---------------------------- import progress
        self.progress_wrap = QWidget()
        progress_wrap_layout = QHBoxLayout(self.progress_wrap)
        progress_wrap_layout.setContentsMargins(28, 0, 28, 10)
        progress_wrap_layout.setSpacing(0)
        progress_wrap_layout.addStretch(1)
        self.progress_row = QFrame()
        self.progress_row.setObjectName("progressRow")
        self.progress_row.setMaximumWidth(940)
        self.progress_row.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row_layout = QHBoxLayout(self.progress_row)
        row_layout.setContentsMargins(12, 7, 12, 7)
        row_layout.setSpacing(10)
        self.progress_label = QLabel("正在导入资料…")
        self.progress_label.setObjectName("progressLabel")
        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("progressBar")
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        self.progress_bar.setMinimumWidth(150)
        self.progress_cancel = QPushButton("取消")
        self.progress_cancel.setObjectName("progressCancel")
        self.progress_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.progress_cancel.clicked.connect(self._cancel_import)
        row_layout.addWidget(self.progress_label)
        row_layout.addWidget(self.progress_bar, 1)
        row_layout.addWidget(self.progress_cancel)
        progress_wrap_layout.addWidget(self.progress_row, 100)
        progress_wrap_layout.addStretch(1)
        self.progress_wrap.hide()
        main_layout.addWidget(self.progress_wrap)

        # ---------------------------- composer
        composer_wrap = QWidget()
        composer_wrap_layout = QHBoxLayout(composer_wrap)
        composer_wrap_layout.setContentsMargins(28, 0, 28, 20)
        composer_wrap_layout.setSpacing(0)
        composer_wrap_layout.addStretch(1)
        self.composer = QFrame()
        self.composer.setObjectName("composer")
        self.composer.setProperty("focused", False)
        self.composer.setMaximumWidth(940)
        self.composer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        composer_layout = QVBoxLayout(self.composer)
        composer_layout.setContentsMargins(16, 12, 16, 11)
        composer_layout.setSpacing(7)

        self.input = PromptTextEdit()
        self.input.setFixedHeight(56)
        self.input.installEventFilter(self)
        self.input.textChanged.connect(self._on_input_changed)
        self.input.submitRequested.connect(self._on_input_submit)
        self.input.attachmentsDropped.connect(self._on_composer_drop)
        composer_layout.addWidget(self.input)

        self.attachments_row = QWidget()
        self.attachments_layout = QHBoxLayout(self.attachments_row)
        self.attachments_layout.setContentsMargins(0, 0, 0, 0)
        self.attachments_layout.setSpacing(6)
        self.attachments_row.hide()
        composer_layout.addWidget(self.attachments_row)

        tools = QHBoxLayout()
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(8)
        self.import_button = QToolButton()
        self.import_button.setObjectName("importButton")
        self.import_button.setText("导入数据")
        self.import_button.setIcon(load_icon("plus_blue"))
        self.import_button.setIconSize(QSize(15, 15))
        self.import_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.import_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.import_button.setMenu(self._build_import_menu())
        self.import_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_button.setToolTip(
            "导入 PDF、Word、PPT、Excel、CSV、文本、网页，或粘贴文本"
        )
        self.drop_hint = QLabel("支持 PDF / Word / PPT / Excel / CSV / 文本 / 网页")
        self.drop_hint.setObjectName("composerHint")
        self.prompt_template_combo = QComboBox()
        self.prompt_template_combo.setObjectName("promptTemplateCombo")
        self.prompt_template_combo.setToolTip("切换 Agent 提示词模板；切换后新发送的问题立即生效")
        for template in self.engine.agent_prompt_templates():
            self.prompt_template_combo.addItem(template["name"], template["id"])
        current_prompt = self.engine.agent_prompt_id
        selected = self.prompt_template_combo.findData(current_prompt)
        self.prompt_template_combo.setCurrentIndex(max(0, selected))
        self.prompt_template_combo.currentIndexChanged.connect(self._on_prompt_template_changed)
        self.prompt_preview_button = QToolButton()
        self.prompt_preview_button.setObjectName("iconButton")
        self.prompt_preview_button.setText("预览")
        self.prompt_preview_button.setToolTip("预览当前 Agent 提示词内容")
        self.prompt_preview_button.clicked.connect(self._preview_prompt_template)
        self.web_toggle = QToolButton()
        self.web_toggle.setObjectName("webToggle")
        self.web_toggle.setText("联网增强")
        self.web_toggle.setIcon(load_icon("globe"))
        self.web_toggle.setIconSize(QSize(15, 15))
        self.web_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.web_toggle.setCheckable(True)
        self.web_toggle.setChecked(bool(self.engine.web_enabled))
        self.web_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.web_toggle.setToolTip(
            "遇到实时问题或本地资料不足时，自动调用 Tavily 联网搜索；只发送问题文本"
        )
        self.web_toggle.clicked.connect(self._on_web_toggled)
        self.send_button = QPushButton()
        self.send_button.setObjectName("sendButton")
        self.send_button.setFixedSize(42, 42)
        self.send_button.setIcon(load_icon("send_white"))
        self.send_button.setIconSize(QSize(18, 18))
        self.send_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_button.setToolTip("发送 (Enter)")
        self.send_button.clicked.connect(self._on_send_clicked)
        tools.addWidget(self.import_button)
        tools.addWidget(self.drop_hint)
        tools.addStretch(1)
        tools.addWidget(self.prompt_template_combo)
        tools.addWidget(self.prompt_preview_button)
        tools.addWidget(self.web_toggle)
        tools.addWidget(self.send_button)
        composer_layout.addLayout(tools)
        composer_wrap_layout.addWidget(self.composer, 100)
        composer_wrap_layout.addStretch(1)
        main_layout.addWidget(composer_wrap)

        # ---------------------------- connections
        self.sidebar.newChatRequested.connect(self._new_chat)
        self.sidebar.historyRequested.connect(self._open_chat_history)
        self.sidebar.recycleBinRequested.connect(self._open_recycle_bin)
        self.sidebar.removeDocRequested.connect(self._remove_document)
        self.sidebar.removeDocumentsRequested.connect(self._remove_documents)
        self.sidebar.documentOpenRequested.connect(self._open_library_document)
        self.sidebar.importRequested.connect(self._import_files)

        self._drop_overlay = DropOverlay(central)
        self._drop_overlay.setGeometry(central.rect())

    def _build_import_menu(self):
        menu = QMenu(self)
        menu.setObjectName("importMenu")
        info = QAction(f"支持 {supported_formats_label()}", menu)
        info.setEnabled(False)
        menu.addAction(info)
        menu.addSeparator()
        actions = [
            ("upload", "导入文件…", "可一次选择多个文件", self._import_files),
            ("folder", "导入文件夹…", "批量导入文件夹内的资料", self._import_folder),
            ("paste", "粘贴文本…", "导入会议纪要、笔记、文章等文字", self._import_paste),
            ("link", "从网页链接导入…", "提取公开网页正文", self._import_url),
        ]
        for icon_name, text, tip, slot in actions:
            action = QAction(load_icon(icon_name), text, menu)
            action.setToolTip(tip)
            action.triggered.connect(lambda _checked=False, callback=slot: callback())
            menu.addAction(action)
        return menu

    def _apply_initial_state(self) -> None:
        self.web_toggle.blockSignals(True)
        self.web_toggle.setChecked(bool(self.engine.web_enabled))
        self.web_toggle.blockSignals(False)
        self._refresh_library_ui()
        self._update_send_button()
        self.progress_wrap.hide()
        self.body_stack.setCurrentWidget(self.welcome)
        QTimer.singleShot(0, self._autosize_input)

    # ------------------------------------------------------------------ event filters / sizing
    def eventFilter(self, watched, event):  # noqa: N802
        if watched is self.sidebar.docs_scroll.viewport():
            if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove):
                if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
                    event.acceptProposedAction()
                    return True
            elif event.type() == QEvent.Type.Drop:
                paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
                if paths:
                    event.acceptProposedAction()
                    self.sidebar.libraryDropRequested.emit(paths)
                    return True
        if hasattr(self, "input") and watched is self.input:
            if event.type() == QEvent.Type.FocusIn:
                self._set_composer_focus(True)
            elif event.type() == QEvent.Type.FocusOut:
                self._set_composer_focus(False)
        return super().eventFilter(watched, event)

    def _on_prompt_template_changed(self, index: int) -> None:
        prompt_id = str(self.prompt_template_combo.itemData(index) or "knowledge_first")
        self.engine.set_agent_prompt_id(prompt_id)

    def _preview_prompt_template(self) -> None:
        prompt_id = str(self.prompt_template_combo.currentData() or "knowledge_first")
        template = next(
            (item for item in self.engine.agent_prompt_templates() if item["id"] == prompt_id),
            self.engine.agent_prompt_templates()[0],
        )
        PromptPreviewDialog(template, self).exec()

    def _set_composer_focus(self, focused: bool) -> None:
        self.composer.setProperty("focused", focused)
        repolish(self.composer)

    def _autosize_input(self) -> None:
        doc = self.input.document()
        width = self.input.viewport().width()
        if width < 100:
            width = max(300, self.input.width() - 8)
        doc.setTextWidth(width)
        target = int(min(max(doc.size().height() + 14, 52), 132))
        if self.input.height() != target:
            self.input.setFixedHeight(target)

    def _on_input_changed(self) -> None:
        self._autosize_input()
        self._update_send_button()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._drop_overlay is not None:
            self._drop_overlay.setGeometry(self.centralWidget().rect())
        self._position_toast()
        QTimer.singleShot(0, self._autosize_input)

    # ------------------------------------------------------------------ send controls
    def _update_send_button(self) -> None:
        if self._is_generating:
            self.send_button.setIcon(load_icon("stop_white"))
            self.send_button.setToolTip("停止生成")
            self.send_button.setEnabled(not self._cancel_requested)
        else:
            self.send_button.setIcon(load_icon("send_white"))
            has_text = bool(self.input.toPlainText().strip())
            self.send_button.setEnabled(has_text)
            self.send_button.setToolTip("发送 (Enter)")

    def _on_input_submit(self) -> None:
        # Enter 只负责发送；生成过程中再次按 Enter 不应误触“停止”。
        if self._is_generating:
            return
        self._send()

    def _on_send_clicked(self) -> None:
        if self._is_generating:
            self._stop_generation()
        else:
            self._send()

    def _send(self, question: Optional[str] = None) -> None:
        if self._is_generating:
            return
        if self._is_importing:
            self._show_toast("请等待资料导入完成，再发送问题。", "info")
            return
        if question is None:
            question = self.input.toPlainText().strip()
            if not question:
                return
        question = question.strip()
        if not question:
            return
        self.input.clear()
        self._hide_toast()
        if self.body_stack.currentWidget() is not self.chat_page:
            self.body_stack.setCurrentWidget(self.chat_page)
        user_message = UserMessage(question)
        self._add_message(user_message)
        bubble = AssistantMessage()
        self._add_message(bubble)
        bubble.start_loading("正在检索知识库")
        self._current_bubble = bubble
        self._current_question = question
        self._follow_bottom = True
        self._is_generating = True
        self._cancel_requested = False
        self.sidebar.set_new_chat_enabled(False)
        self._update_send_button()
        self._scroll_to_bottom()

        worker = QAWorker(
            self.engine,
            question,
            history=list(self._history[-8:]),
            allow_web=self.web_toggle.isChecked(),
            attachment_ids=self._attached_doc_ids,
        )
        worker.status_changed.connect(self._on_qa_status)
        worker.meta_ready.connect(self._on_meta_ready)
        worker.token.connect(self._on_token)
        worker.completed.connect(self._on_answer_completed)
        worker.failed.connect(self._on_answer_failed)
        worker.finished.connect(self._on_qa_thread_finished)
        self._qa_worker = worker
        worker.start()

    def _on_suggestion(self, text: str) -> None:
        if self._is_generating:
            self._show_toast("请先等待当前回答完成，或点击停止按钮。", "info")
            return
        self._send(text)

    def _stop_generation(self) -> None:
        if not self._is_generating or self._qa_worker is None:
            return
        self._cancel_requested = True
        self._qa_worker.cancel()
        if self._current_bubble is not None:
            self._current_bubble.update_loading_prefix("正在停止")
        self._update_send_button()

    # ------------------------------------------------------------------ qa callbacks
    def _add_message(self, widget: QWidget) -> None:
        # 保持末尾 stretch 始终在最后。
        self.chat_column_layout.insertWidget(self.chat_column_layout.count() - 1, widget)
        if isinstance(widget, AssistantMessage):
            widget.contentChanged.connect(self._on_bubble_content_changed)
            widget.sourceClicked.connect(self._open_source)

    def _on_qa_status(self, status: str) -> None:
        if self._current_bubble is not None and self._is_generating:
            self._current_bubble.update_loading_prefix(status)

    def _on_meta_ready(self, meta) -> None:
        if self._current_bubble is not None:
            self._current_bubble.set_meta(meta)
            if self._follow_bottom:
                QTimer.singleShot(0, self._scroll_to_bottom_now)

    def _on_token(self, delta: str) -> None:
        if self._current_bubble is not None and self._is_generating:
            self._current_bubble.append_text(delta)

    def _on_bubble_content_changed(self) -> None:
        if self._follow_bottom:
            QTimer.singleShot(0, self._scroll_to_bottom_now)

    def _on_answer_completed(self, answer: str, meta, cancelled: bool) -> None:
        bubble = self._current_bubble
        if bubble is not None:
            bubble.set_meta(meta)
            bubble.finish(cancelled=cancelled)
        if answer.strip() and not cancelled:
            self._history.append({"role": "user", "content": self._current_question})
            self._history.append({"role": "assistant", "content": answer})
            self._history = self._history[-10:]
            self._chat_messages.extend([
                {"role": "user", "content": self._current_question},
                {"role": "assistant", "content": answer},
            ])
            try:
                record = self.chat_store.save(self._chat_messages, self._chat_id)
                self._chat_id = record["id"]
            except OSError as exc:
                logger.exception("保存聊天记录失败")
                self._show_toast(f"聊天记录保存失败：{exc}", "error", duration=5000)
        self._finish_qa_ui()

    def _on_answer_failed(self, message: str) -> None:
        if self._current_bubble is not None:
            self._current_bubble.set_error(message)
        self._finish_qa_ui()

    def _finish_qa_ui(self) -> None:
        self._is_generating = False
        self._cancel_requested = False
        self._current_bubble = None
        self._current_question = ""
        self.sidebar.set_new_chat_enabled(True)
        self._update_send_button()
        self.input.setFocus()
        if self._follow_bottom:
            QTimer.singleShot(0, self._scroll_to_bottom_now)

    def _on_qa_thread_finished(self) -> None:
        worker = self.sender()
        if worker is self._qa_worker:
            self._qa_worker = None
        if worker is not None:
            worker.deleteLater()

    def _scroll_to_bottom(self) -> None:
        QTimer.singleShot(0, self._scroll_to_bottom_now)
        QTimer.singleShot(80, self._scroll_to_bottom_now)

    def _scroll_to_bottom_now(self) -> None:
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _on_scroll_value(self, value: int) -> None:
        bar = self.scroll.verticalScrollBar()
        self._follow_bottom = value >= bar.maximum() - 40

    def _open_source(self, source) -> None:
        url = getattr(source, "url", None)
        if url:
            QDesktopServices.openUrl(QUrl(url))
            return
        path = getattr(source, "path", None)
        if path:
            local = Path(path)
            if local.exists():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(local)))
                return
        self._show_toast("来源文件已不存在。", "error")

    # ------------------------------------------------------------------ service status
    def _check_service(self) -> None:
        if self.engine.provider == "openai_compatible":
            configured = bool(self.engine.api_key and self.engine.api_base_url and self.engine.api_model)
            state = "ok" if configured else "warn"
            detail = (
                f"云端模型已配置 · {self.engine.api_model}"
                if configured else "请在设置中填写云端 API 地址、模型和密钥"
            )
            self.status_button.setProperty("state", state)
            self.status_button.setText("● 云端模型已配置" if configured else "● 云端模型未配置")
            self.status_button.setEnabled(True)
            self.status_button.setToolTip(detail)
            repolish(self.status_button)
            self.sidebar.set_service(state, detail)
            return
        if self._check_worker is not None and self._check_worker.isRunning():
            return
        self.status_button.setEnabled(False)
        self.status_button.setProperty("state", "checking")
        self.status_button.setText("● 正在检测模型…")
        repolish(self.status_button)
        self.sidebar.set_service("checking", "正在检测 Ollama…")
        worker = OllamaCheckWorker(self.engine.ollama_url, timeout=3.5)
        worker.result.connect(self._on_check_result)
        worker.finished.connect(self._on_check_thread_finished)
        self._check_worker = worker
        worker.start()

    def _on_check_result(self, ok: bool, models: object, message: str) -> None:
        model_list = [str(item) for item in (models or [])]
        if ok and self.engine.model in model_list:
            state, pill, detail = "ok", "● 模型就绪", f"Ollama 已连接 · {self.engine.model}"
        elif ok:
            state, pill, detail = (
                "warn",
                "● 未找到模型",
                f"Ollama 已连接，但缺少模型 {self.engine.model}",
            )
        else:
            state, pill, detail = (
                "off",
                "● Ollama 未连接",
                "未连接 · 请启动 Ollama 后点击右上角状态重试",
            )
        self.status_button.setProperty("state", state)
        self.status_button.setText(pill)
        self.status_button.setEnabled(True)
        self.status_button.setToolTip(
            f"{self.engine.ollama_url}\n{detail}\n点击重新检测"
        )
        repolish(self.status_button)
        self.sidebar.set_service(state, detail)

    def _on_check_thread_finished(self) -> None:
        worker = self.sender()
        if worker is self._check_worker:
            self._check_worker = None
        if worker is not None:
            worker.deleteLater()

    # ------------------------------------------------------------------ settings
    def _open_settings(self) -> None:
        if self._is_generating or self._is_importing:
            self._show_toast("请等待当前任务完成后再修改设置。", "info")
            return
        dialog = SettingsDialog(self.engine, self)
        if dialog.exec() == SettingsDialog.DialogCode.Accepted:
            self.web_toggle.blockSignals(True)
            self.web_toggle.setChecked(bool(self.engine.web_enabled))
            self.web_toggle.blockSignals(False)
            self._check_service()
            self._show_toast("设置已保存", "success")

    def _on_web_toggled(self, checked: bool) -> None:
        try:
            self.engine.settings_store.update(web_enabled=bool(checked))
        except OSError as exc:
            logger.exception("保存联网设置失败")
            self._show_toast(f"保存设置失败：{exc}", "error")
            return
        self._show_toast("联网增强已开启" if checked else "联网增强已关闭", "info")

    # ------------------------------------------------------------------ library
    def _refresh_library_ui(self) -> None:
        documents = self.engine.list_documents()
        self.sidebar.set_documents(documents, len(self.engine.list_deleted_documents()))
        stats = self.engine.stats()
        self.welcome.set_library_state(stats["documents"], stats["chunks"])

    def _open_recycle_bin(self) -> None:
        dialog = RecycleBinDialog(self.engine, self)
        dialog.exec()
        self._refresh_library_ui()

    def _open_library_document(self, doc_id: str) -> None:
        doc = next((item for item in self.engine.list_documents() if item["id"] == doc_id), None)
        if doc is None:
            return
        source = str(doc.get("source") or "")
        if str(doc.get("source_type")) == "url" and source.startswith(("http://", "https://")):
            QDesktopServices.openUrl(QUrl(source))
            return
        local = Path(source) if source else None
        if local is None or not local.is_file():
            local = self.engine.library.resolve_stored_path(str(doc.get("stored_path") or ""))
        if local is not None and local.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(local)))
        else:
            self._show_toast("原始文件不可用，知识库副本也未找到。", "error")

    def _render_attachments(self) -> None:
        while self.attachments_layout.count():
            item = self.attachments_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        docs = {item["id"]: item for item in self.engine.list_documents()}
        for doc_id in self._attached_doc_ids:
            doc = docs.get(doc_id)
            if doc is None:
                continue
            button = QToolButton()
            button.setObjectName("importButton")
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setIcon(load_icon("close"))
            name = str(doc.get("name", "资料"))
            button.setText(name if len(name) <= 26 else name[:23] + "...")
            button.setToolTip("从本次提问中移除此资料")
            button.setMaximumWidth(260)
            button.clicked.connect(lambda _checked=False, value=doc_id: self._remove_attachment(value))
            self.attachments_layout.addWidget(button)
        self.attachments_layout.addStretch(1)
        self.attachments_row.setVisible(bool(self._attached_doc_ids))

    def _remove_attachment(self, doc_id: str) -> None:
        self._attached_doc_ids = [value for value in self._attached_doc_ids if value != doc_id]
        self._render_attachments()

    def _on_composer_drop(self, doc_ids: List[str], paths: List[str]) -> None:
        known = {str(item["id"]) for item in self.engine.list_documents()}
        requested_ids = list(dict.fromkeys(
            self._attached_doc_ids + [value for value in doc_ids if value in known]
        ))
        if len(requested_ids) > 4:
            self._show_toast("单次提问最多关联 4 份资料。", "info")
        self._attached_doc_ids = requested_ids[:4]
        if paths:
            if self._is_importing:
                self._show_toast("正在导入其他资料，请稍后再拖入。", "info")
                self._render_attachments()
                return
            files, too_many = self._collect_files(paths)
            if too_many:
                self._show_toast(f"一次最多拖入 {MAX_FOLDER_FILES} 份资料。", "error")
                return
            if files:
                self._attach_import_results = True
                self._start_import([ImportRequest("file", str(path)) for path in files])
            else:
                self._show_toast("没有找到支持的资料文件。", "info")
        self._render_attachments()

    def _remove_document(self, doc_id: str) -> None:
        if self._is_importing:
            self._show_toast("正在导入资料，请稍后再移除。", "info")
            return
        doc = next((item for item in self.engine.list_documents() if item["id"] == doc_id), None)
        if doc is None:
            return
        if not self._ask_confirm(
            "移入回收站",
            f"将「{doc['name']}」移入回收站？",
            "资料会从知识库检索中暂时隐藏，可在知识库旁的回收站中恢复。",
            "移入回收站",
        ):
            return
        try:
            removed = self.engine.remove_document(doc_id)
        except Exception as exc:
            logger.exception("移除资料失败")
            self._show_message("移除失败", friendly_error(exc), kind="warning")
            return
        if removed:
            self._refresh_library_ui()
            self._show_toast(f"已移入回收站：「{doc['name']}」", "success")

    def _remove_documents(self, doc_ids: List[str]) -> None:
        if self._is_importing:
            self._show_toast("正在导入资料，请稍候再删除。", "info")
            return
        selected = {str(value) for value in doc_ids}
        documents = [item for item in self.engine.list_documents() if item["id"] in selected]
        if not documents:
            self.sidebar.clear_selection_mode()
            return
        names = [str(item.get("name") or "未命名资料") for item in documents]
        preview = "\n".join(names[:6])
        if len(names) > 6:
            preview += f"\n以及其他 {len(names) - 6} 份资料"
        if not self._ask_confirm(
            "批量移入回收站",
            f"将选中的 {len(documents)} 份资料移入回收站？",
            preview + "\n\n之后可以在回收站中恢复。",
            "移入回收站",
        ):
            return
        try:
            removed = self.engine.remove_documents([item["id"] for item in documents])
        except Exception as exc:
            logger.exception("批量移入回收站失败")
            self._show_message("操作失败", friendly_error(exc), kind="warning")
            return
        self.sidebar.clear_selection_mode()
        self._refresh_library_ui()
        self._show_toast(f"已将 {removed} 份资料移入回收站", "success")

    # ------------------------------------------------------------------ import
    def _default_import_dir(self) -> str:
        last = str(self.engine.settings_store.get("last_import_dir", "") or "")
        if last and Path(last).is_dir():
            return last
        documents = Path.home() / "Documents"
        return str(documents if documents.is_dir() else Path.home())

    def _remember_import_dir(self, path: Path) -> None:
        try:
            self.engine.settings_store.update(last_import_dir=str(path))
        except OSError:
            logger.warning("保存最近导入目录失败")

    def _import_files(self, paths: Optional[List[str]] = None) -> None:
        if isinstance(paths, bool):
            paths = None
        if self._is_importing:
            self._show_toast("正在导入资料，请稍候。", "info")
            return
        if paths is None:
            files, _ = QFileDialog.getOpenFileNames(
                self, "导入资料", self._default_import_dir(), FILE_FILTER
            )
            if not files:
                return
            self._remember_import_dir(Path(files[0]).parent)
        else:
            files = [str(item) for item in paths]
        requests = [ImportRequest("file", str(path)) for path in files if Path(path).is_file()]
        if not requests:
            self._show_toast("没有找到可导入的文件。", "info")
            return
        self._start_import(requests)

    def _import_folder(self) -> None:
        if self._is_importing:
            self._show_toast("正在导入资料，请稍候。", "info")
            return
        directory = QFileDialog.getExistingDirectory(self, "选择资料文件夹", self._default_import_dir())
        if not directory:
            return
        files, too_many = self._collect_files([directory])
        if too_many:
            self._show_message(
                "资料过多",
                f"文件夹内支持的资料超过 {MAX_FOLDER_FILES} 个。",
                "请分成多个文件夹后分批导入，避免一次处理过多文件。",
                kind="warning",
            )
            return
        if not files:
            self._show_toast("文件夹内没有支持的资料文件。", "info")
            return
        self._remember_import_dir(Path(directory))
        self._start_import([ImportRequest("file", str(path)) for path in files])

    def _import_paste(self) -> None:
        if self._is_importing:
            self._show_toast("正在导入资料，请稍候。", "info")
            return
        dialog = PasteTextDialog(self)
        if dialog.exec() == PasteTextDialog.DialogCode.Accepted:
            self._start_import(
                [ImportRequest("paste", dialog.content_value, dialog.title_value)]
            )

    def _import_url(self) -> None:
        if self._is_importing:
            self._show_toast("正在导入资料，请稍候。", "info")
            return
        dialog = UrlDialog(self)
        if dialog.exec() == UrlDialog.DialogCode.Accepted:
            self._start_import([ImportRequest("url", dialog.url_value)])

    def _collect_files(self, paths: List[str]) -> tuple[List[Path], bool]:
        files: List[Path] = []
        seen = set()
        skip_dirs = {"__pycache__", "node_modules", ".git", ".venv", "venv"}
        for raw in paths:
            path = Path(raw).expanduser()
            if path.is_dir():
                for dirpath, dirnames, filenames in os.walk(path):
                    dirnames[:] = [
                        name for name in dirnames if name not in skip_dirs and not name.startswith(".")
                    ]
                    for filename in filenames:
                        candidate = Path(dirpath) / filename
                        if candidate.suffix.lower() in SUPPORTED_EXTENSIONS:
                            try:
                                key = str(candidate.resolve()).lower()
                            except OSError:
                                key = str(candidate).lower()
                            if key not in seen:
                                seen.add(key)
                                files.append(candidate)
                                if len(files) > MAX_FOLDER_FILES:
                                    return files, True
            elif path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
                try:
                    key = str(path.resolve()).lower()
                except OSError:
                    key = str(path).lower()
                if key not in seen:
                    seen.add(key)
                    files.append(path)
                    if len(files) > MAX_FOLDER_FILES:
                        return files, True
        files.sort(key=lambda item: str(item).lower())
        return files, False

    def _start_import(self, requests: List[ImportRequest]) -> None:
        if self._is_importing:
            return
        self._is_importing = True
        self.import_button.setEnabled(False)
        self.progress_wrap.show()
        self.progress_label.setText("准备导入资料…")
        self.progress_bar.setRange(0, max(1, len(requests)))
        self.progress_bar.setValue(0)
        self.progress_cancel.setEnabled(True)
        self.progress_cancel.setText("取消")

        worker = ImportWorker(self.engine, requests)
        worker.progress.connect(self._on_import_progress)
        worker.completed.connect(self._on_import_completed)
        worker.failed.connect(self._on_import_failed)
        worker.finished.connect(self._on_import_thread_finished)
        self._import_worker = worker
        worker.start()

    def _on_import_progress(self, index: int, total: int, name: str) -> None:
        self.progress_bar.setRange(0, max(1, total))
        self.progress_bar.setValue(index)
        short_name = name if len(name) <= 42 else name[:39] + "…"
        self.progress_label.setText(f"正在导入 {index + 1}/{total} · {short_name}")

    def _cancel_import(self) -> None:
        if self._import_worker is None:
            return
        self.progress_cancel.setEnabled(False)
        self.progress_label.setText("正在取消导入…")
        self._import_worker.cancel()

    def _on_import_completed(self, summary: ImportSummary) -> None:
        self._is_importing = False
        self.import_button.setEnabled(True)
        self.progress_bar.setValue(self.progress_bar.maximum())
        self.progress_wrap.hide()
        self._refresh_library_ui()
        if self._attach_import_results:
            requested_ids = list(dict.fromkeys(
                self._attached_doc_ids + [item.doc_id for item in summary.outcomes if item.doc_id]
            ))
            if len(requested_ids) > 4:
                self._show_toast("单次提问最多关联 4 份资料。", "info")
            self._attached_doc_ids = requested_ids[:4]
            self._attach_import_results = False
            self._render_attachments()
        self._show_import_summary(summary)

    def _show_import_summary(self, summary: ImportSummary) -> None:
        added_text = (
            f"已导入 {summary.added} 份资料，新增 {summary.chunks} 个片段。"
            if summary.added
            else "没有新增资料。"
        )
        skipped_text = (
            f"跳过 {summary.skipped} 份知识库中已存在的资料。" if summary.skipped else ""
        )
        cancel_text = "导入已取消，已经完成的资料会保留在知识库中。" if summary.cancelled else ""
        if summary.failed:
            text = "部分资料未能导入。"
            info_parts = [added_text, skipped_text, cancel_text]
            info_parts.extend(summary.errors[:6])
            if len(summary.errors) > 6:
                info_parts.append(f"另有 {len(summary.errors) - 6} 条错误未显示。")
            self._show_message(
                "导入结果",
                text,
                "\n".join(part for part in info_parts if part),
                kind="warning",
            )
            return
        if summary.cancelled:
            self._show_toast("已取消导入。", "info")
            return
        if summary.added:
            self._show_toast(
                f"已导入 {summary.added} 份资料，新增 {summary.chunks} 个片段"
                + (f"；跳过 {summary.skipped} 份已存在资料" if summary.skipped else ""),
                "success",
            )
        elif summary.skipped:
            self._show_toast("所选资料已在知识库中，未重复导入。", "info")

    def _on_import_failed(self, message: str) -> None:
        self._is_importing = False
        self.import_button.setEnabled(True)
        self.progress_wrap.hide()
        self._attach_import_results = False
        self._refresh_library_ui()
        self._show_message("导入失败", message, kind="warning")

    def _on_import_thread_finished(self) -> None:
        worker = self.sender()
        if worker is self._import_worker:
            self._import_worker = None
        if worker is not None:
            worker.deleteLater()

    # ------------------------------------------------------------------ drag & drop
    def _show_drop_overlay(self) -> None:
        if self._drop_overlay is not None:
            self._drop_overlay.setGeometry(self.centralWidget().rect())
            self._drop_overlay.raise_()
            self._drop_overlay.show()

    def _hide_drop_overlay(self) -> None:
        if self._drop_overlay is not None:
            self._drop_overlay.hide()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if self._is_importing or not event.mimeData().hasUrls():
            event.ignore()
            return
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            self._show_drop_overlay()
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls() and any(
            url.isLocalFile() for url in event.mimeData().urls()
        ):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self._hide_drop_overlay()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        self._hide_drop_overlay()
        if self._is_importing:
            self._show_toast("正在导入资料，请稍候。", "info")
            event.ignore()
            return
        # 本次拖放没有开始导入时，不要沿用上一次的附件标记。
        self._attach_import_results = False
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if not paths:
            event.ignore()
            return
        files, too_many = self._collect_files(paths)
        if too_many:
            self._show_message(
                "资料过多",
                f"一次拖入的资料超过 {MAX_FOLDER_FILES} 个。",
                "请分批拖入，或合并到文件夹后通过「导入文件夹」处理。",
                kind="warning",
            )
            event.acceptProposedAction()
            return
        if not files:
            self._show_toast("没有找到支持的资料文件。", "info")
            event.acceptProposedAction()
            return
        self._remember_import_dir(files[0].parent)
        # 直接拖入的文件加入知识库后，自动作为本次提问的资料范围；
        # 拖入文件夹仍保持“仅导入知识库”，避免整批资料占满附件。
        self._attach_import_results = all(Path(path).is_file() for path in paths)
        event.acceptProposedAction()
        self._start_import([ImportRequest("file", str(path)) for path in files])

    # ------------------------------------------------------------------ new chat
    def _new_chat(self) -> None:
        if self._is_generating:
            self._show_toast("请先停止当前回答，再开始新对话。", "info")
            return
        if self._has_messages():
            if not self._ask_confirm(
                "新建对话",
                "确定开始新的对话吗？",
                "当前聊天记录将被清空，但不会影响知识库里的资料。",
                "新建对话",
            ):
                return
        while self.chat_column_layout.count() > 1:
            item = self.chat_column_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._history.clear()
        self._chat_messages.clear()
        self._chat_id = None
        self._attached_doc_ids.clear()
        self._render_attachments()
        self._current_bubble = None
        self._current_question = ""
        self._follow_bottom = True
        self.body_stack.setCurrentWidget(self.welcome)
        self.input.clear()
        self.input.setFocus()

    def _open_chat_history(self) -> None:
        if self._is_generating:
            self._show_toast("请等待当前回答完成后再打开聊天记录。", "info")
            return
        dialog = ChatHistoryDialog(self.chat_store.list(), self)
        if dialog.exec() != ChatHistoryDialog.DialogCode.Accepted:
            return
        record = self.chat_store.load(dialog.path_value)
        if not record:
            self._show_toast("聊天记录无法读取。", "error")
            return
        self._clear_chat_widgets()
        self._chat_id = str(record.get("id") or "") or None
        self._chat_messages = [dict(item) for item in record.get("messages", [])]
        self._history = self._chat_messages[-10:]
        self._attached_doc_ids.clear()
        self._render_attachments()
        for item in self._chat_messages:
            role, content = item.get("role"), str(item.get("content", ""))
            if role == "user":
                self._add_message(UserMessage(content))
            elif role == "assistant":
                bubble = AssistantMessage()
                self._add_message(bubble)
                bubble.append_text(content)
                bubble.finish()
        self.body_stack.setCurrentWidget(self.chat_page)
        self._follow_bottom = True
        self._scroll_to_bottom()

    def _clear_chat_widgets(self) -> None:
        while self.chat_column_layout.count() > 1:
            item = self.chat_column_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _has_messages(self) -> bool:
        return self.chat_column_layout.count() > 1

    # ------------------------------------------------------------------ toast / dialogs
    def _show_toast(self, text: str, kind: str = "info", duration: int = 2800) -> None:
        if self._toast_label is None:
            self._toast_label = QLabel(self.centralWidget())
            self._toast_label.setObjectName("toast")
            self._toast_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self._toast_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._toast_label.hide()
        self._toast_label.setText(text)
        self._toast_label.setProperty("kind", kind)
        repolish(self._toast_label)
        self._toast_label.adjustSize()
        self._toast_label.show()
        self._toast_label.raise_()
        self._position_toast()
        self._toast_timer.start(duration)

    def _hide_toast(self) -> None:
        self._toast_timer.stop()
        if self._toast_label is not None:
            self._toast_label.hide()

    def _position_toast(self) -> None:
        if self._toast_label is None or not self._toast_label.isVisible():
            return
        central = self.centralWidget()
        self._toast_label.adjustSize()
        x = max(12, (central.width() - self._toast_label.width()) // 2)
        y = max(12, central.height() - self._toast_label.height() - 112)
        self._toast_label.move(x, y)

    def _show_message(
        self, title: str, text: str, informative: str = "", kind: str = "info"
    ) -> None:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        box.setTextFormat(Qt.TextFormat.PlainText)
        if informative:
            box.setInformativeText(informative)
        icon = {
            "warning": QMessageBox.Icon.Warning,
            "error": QMessageBox.Icon.Critical,
        }.get(kind, QMessageBox.Icon.Information)
        box.setIcon(icon)
        button = box.addButton("知道了", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(button)
        box.exec()

    def _ask_confirm(
        self,
        title: str,
        text: str,
        informative: str,
        accept_text: str,
        danger: bool = False,
    ) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setInformativeText(informative)
        box.setIcon(QMessageBox.Icon.Question)
        cancel = box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        accept = box.addButton(
            accept_text,
            QMessageBox.ButtonRole.DestructiveRole if danger else QMessageBox.ButtonRole.AcceptRole,
        )
        accept.setObjectName("dangerButton" if danger else "primaryButton")
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        return box.clickedButton() is accept

    # ------------------------------------------------------------------ close
    def _shutdown_workers(self) -> None:
        for attr, kind in (
            ("_qa_worker", "qa"),
            ("_import_worker", "import"),
            ("_check_worker", "check"),
        ):
            worker = getattr(self, attr, None)
            if worker is None:
                continue
            try:
                if kind == "qa":
                    worker.cancel()
                elif kind == "import":
                    worker.cancel()
                if worker.isRunning():
                    worker.wait(8000 if kind != "check" else 4500)
                if worker.isRunning():
                    worker.terminate()
                    worker.wait(1000)
            except RuntimeError:
                pass
            setattr(self, attr, None)

    def closeEvent(self, event) -> None:  # noqa: N802
        busy = (
            (self._is_generating and self._qa_worker is not None)
            or (self._is_importing and self._import_worker is not None)
        )
        if busy and not self._ask_confirm(
            "退出应用",
            "还有任务正在进行，确定退出吗？",
            "正在生成的回答会被停止，未完成的导入不会写入知识库。",
            "退出",
            danger=True,
        ):
            event.ignore()
            return
        self._shutdown_workers()
        event.accept()
