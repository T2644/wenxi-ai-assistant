"""设置、粘贴文本与网页链接等对话框。"""
from __future__ import annotations

from datetime import datetime
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, Qt, QThread, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
)

from .engine import DocumentAssistantEngine
from .extractors import ExtractionError, normalize_url
from .workers import OllamaCheckWorker, friendly_error


def _label(text: str, object_name: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName(object_name)
    if object_name in {"hintLabel", "dialogSubtitle", "errorLabel"}:
        label.setWordWrap(True)
    return label


def _card() -> tuple[QFrame, QVBoxLayout]:
    card = QFrame()
    card.setObjectName("dialogSectionCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 13, 16, 13)
    layout.setSpacing(7)
    return card, layout


class SettingsDialog(QDialog):
    def __init__(self, engine: DocumentAssistantEngine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self._worker: Optional[OllamaCheckWorker] = None
        self._test_on_result = False
        self.setMinimumWidth(680)
        self.setObjectName("settingsDialog")
        self.setWindowTitle("设置")
        self.setModal(True)
        self.setMinimumWidth(640)
        self.setMaximumWidth(700)

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 20)
        root.setSpacing(12)

        title = _label("设置", "dialogTitle")
        subtitle = _label("选择本地模型或云端模型，并管理联网搜索与数据存储。", "dialogSubtitle")
        root.addWidget(title)
        root.addWidget(subtitle)

        root.addWidget(_label("模型服务", "fieldLabel"))
        self.provider_combo = QComboBox()
        self.provider_combo.addItem("本地 Ollama", "ollama")
        self.provider_combo.addItem("DeepSeek / 兼容 OpenAI API", "openai_compatible")
        self.provider_combo.setCurrentIndex(max(0, self.provider_combo.findData(engine.provider)))
        self.provider_combo.currentIndexChanged.connect(self._update_provider_fields)
        root.addWidget(self.provider_combo)

        # ---------------------------------------------------------- 本地模型
        card, layout = _card()
        layout.addWidget(_label("本地模型服务", "sectionLabel"))
        url_label = _label("Ollama 地址", "fieldLabel")
        self.url_edit = QLineEdit(str(engine.ollama_url))
        self.url_edit.setPlaceholderText("http://127.0.0.1:11434")
        self.url_edit.setClearButtonEnabled(True)
        layout.addWidget(url_label)
        layout.addWidget(self.url_edit)

        model_row = QHBoxLayout()
        model_row.setSpacing(8)
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.model_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.model_combo.addItem(str(engine.model))
        self.model_combo.lineEdit().setPlaceholderText("例如 qwen2.5:3b")
        self.refresh_models_button = QPushButton("刷新模型")
        self.refresh_models_button.setObjectName("secondaryButton")
        self.refresh_models_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_models_button.clicked.connect(lambda: self._start_check(for_test=False))
        model_row.addWidget(self.model_combo, 1)
        model_row.addWidget(self.refresh_models_button)
        layout.addWidget(_label("对话模型", "fieldLabel"))
        layout.addLayout(model_row)
        layout.addWidget(
            _label(
                "需要先启动 Ollama。模型可在此选择；如果列表为空，可手动输入模型名，"
                "例如 qwen2.5:3b。",
                "hintLabel",
            )
        )
        self.ollama_fields = [url_label, self.url_edit, self.model_combo, self.refresh_models_button]
        root.addWidget(card)

        card, layout = _card()
        layout.addWidget(_label("云端模型", "sectionLabel"))
        self.api_url_edit = QLineEdit(engine.api_base_url)
        self.api_url_edit.setPlaceholderText("https://api.deepseek.com")
        self.api_model_edit = QLineEdit(engine.api_model)
        self.api_model_edit.setPlaceholderText("deepseek-chat")
        self.api_key_edit = QLineEdit(engine.api_key)
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("填写服务商提供的 API Key")
        self.api_key_edit.setClearButtonEnabled(True)
        for label_text, widget in (("兼容 API 地址", self.api_url_edit), ("模型名称", self.api_model_edit), ("API Key", self.api_key_edit)):
            layout.addWidget(_label(label_text, "fieldLabel"))
            layout.addWidget(widget)
        layout.addWidget(_label("DeepSeek 使用 https://api.deepseek.com；兼容接口填写服务商地址。云端请求会发送问题及相关检索片段。", "hintLabel"))
        self.cloud_card = card
        root.addWidget(card)

        # ---------------------------------------------------------- 联网增强
        card, layout = _card()
        layout.addWidget(_label("联网增强", "sectionLabel"))
        self.web_check = QCheckBox("按需联网搜索实时信息")
        self.web_check.setChecked(bool(engine.web_enabled))
        self.web_check.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addWidget(self.web_check)
        layout.addWidget(
            _label(
                "仅在问题涉及实时信息，或本地知识库资料不足时才调用联网搜索；"
                "上传到网页搜索的只有问题文本，不会上传本地文档。",
                "hintLabel",
            )
        )
        self.key_edit = QLineEdit(engine.tavily_api_key)
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("tvly-…")
        self.key_edit.setClearButtonEnabled(True)
        layout.addWidget(_label("Tavily API Key", "fieldLabel"))
        layout.addWidget(self.key_edit)
        root.addWidget(card)

        # ---------------------------------------------------------- 数据存储
        card, layout = _card()
        layout.addWidget(_label("数据存储", "sectionLabel"))
        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        self.path_edit = QLineEdit(str(engine.data_dir))
        self.path_edit.setReadOnly(True)
        self.path_edit.setCursorPosition(0)
        self.path_edit.setToolTip(str(engine.data_dir))
        open_button = QPushButton("打开文件夹")
        open_button.setObjectName("secondaryButton")
        open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        open_button.clicked.connect(self._open_data_folder)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(open_button)
        layout.addLayout(path_row)
        layout.addWidget(
            _label("文档副本、检索索引与设置都保存在这里。", "hintLabel")
        )
        backup_button = QPushButton("导出完整备份…")
        backup_button.setObjectName("secondaryButton")
        backup_button.clicked.connect(self._export_backup)
        layout.addWidget(backup_button)
        root.addWidget(card)
        root.addStretch(1)

        self.error_label = _label("", "errorLabel")
        self.error_label.hide()
        root.addWidget(self.error_label)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self.test_button = QPushButton("测试连接")
        self.test_button.setObjectName("secondaryButton")
        self.test_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_button.clicked.connect(self._test_connection)
        self.test_status = _label("", "testStatus")
        self.test_status.setWordWrap(True)
        bottom.addWidget(self.test_button)
        bottom.addWidget(self.test_status, 1)
        cancel_button = QPushButton("取消")
        cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_button.clicked.connect(self.reject)
        save_button = QPushButton("保存设置")
        save_button.setObjectName("primaryButton")
        save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        save_button.setDefault(True)
        save_button.clicked.connect(self._save)
        bottom.addWidget(cancel_button)
        bottom.addWidget(save_button)
        root.addLayout(bottom)

        self._update_provider_fields()
        self._start_check(for_test=False, quiet=True)

    def _update_provider_fields(self, *_args) -> None:
        local = self.provider_combo.currentData() == "ollama"
        for widget in self.ollama_fields:
            widget.setVisible(local)
        self.cloud_card.setVisible(not local)
        self.refresh_models_button.setEnabled(local and not (self._worker and self._worker.isRunning()))
        self.test_button.setEnabled(local)

    # ------------------------------------------------------------------ checks
    def _start_check(self, for_test: bool, quiet: bool = False) -> None:
        if self.provider_combo.currentData() != "ollama":
            self.test_status.setText("云端连接将在发送问题时验证。")
            return
        url = self.url_edit.text().strip()
        if not url.startswith(("http://", "https://")):
            self._show_error("Ollama 地址需以 http:// 或 https:// 开头。")
            return
        if self._worker is not None and self._worker.isRunning():
            return
        self._hide_error()
        self._test_on_result = for_test
        self.refresh_models_button.setEnabled(False)
        self.test_button.setEnabled(False)
        if not quiet:
            self.test_status.setText("正在连接…")
            self.test_status.setProperty("state", "checking")
            self._repolish_status()
        worker = OllamaCheckWorker(url, timeout=3.5)
        worker.result.connect(self._on_check_result)
        worker.finished.connect(self._on_worker_finished)
        self._worker = worker
        worker.start()

    def _on_worker_finished(self) -> None:
        worker = self.sender()
        if worker is self._worker:
            self._worker = None
        if worker is not None:
            worker.deleteLater()

    def _on_check_result(self, ok: bool, models: object, message: str) -> None:
        self.refresh_models_button.setEnabled(True)
        self.test_button.setEnabled(True)
        model_list = [str(item) for item in (models or [])]
        current = self.model_combo.currentText().strip()
        if ok:
            self.model_combo.blockSignals(True)
            self.model_combo.clear()
            if current and current not in model_list:
                self.model_combo.addItem(current)
            for item in model_list:
                self.model_combo.addItem(item)
            if current:
                index = self.model_combo.findText(current)
                if index >= 0:
                    self.model_combo.setCurrentIndex(index)
                else:
                    self.model_combo.setEditText(current)
            elif model_list:
                self.model_combo.setCurrentIndex(0)
            self.model_combo.blockSignals(False)

        if self._test_on_result:
            if not ok:
                self._set_test_status(message or "连接失败。", "off")
            elif not model_list:
                self._set_test_status("已连接 Ollama，但还没有下载任何模型。", "off")
            elif current and current not in model_list:
                self._set_test_status(f"已连接，但未找到模型“{current}”。", "off")
            else:
                self._set_test_status(f"连接成功，发现 {len(model_list)} 个本地模型。", "ok")
        elif not ok:
            self._set_test_status("未能读取模型列表，请确认 Ollama 已启动。", "off")
        else:
            self._set_test_status("已更新本地模型列表。", "ok")
        self._test_on_result = False

    def _test_connection(self) -> None:
        self._start_check(for_test=True)

    def _set_test_status(self, text: str, state: str) -> None:
        self.test_status.setText(text)
        self.test_status.setProperty("state", state)
        self._repolish_status()

    def _repolish_status(self) -> None:
        style = self.test_status.style()
        style.unpolish(self.test_status)
        style.polish(self.test_status)
        self.test_status.update()

    def _show_error(self, text: str) -> None:
        self.error_label.setText(text)
        self.error_label.show()

    def _hide_error(self) -> None:
        self.error_label.clear()
        self.error_label.hide()

    # ------------------------------------------------------------------ actions
    def _open_data_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.engine.data_dir)))

    def _export_backup(self) -> None:
        default_name = f"WenXiAssistant_Backup_{datetime.now():%Y%m%d_%H%M}.zip"
        target, _ = QFileDialog.getSaveFileName(
            self, "导出完整备份", str(Path.home() / default_name), "ZIP 压缩包 (*.zip)"
        )
        if not target:
            return
        if not target.lower().endswith(".zip"):
            target += ".zip"
        target_path = Path(target).resolve()
        try:
            with tempfile.TemporaryDirectory(prefix="wenxi-backup-") as temporary:
                db_copy = Path(temporary) / "library.db"
                with sqlite3.connect(str(self.engine.data_dir / "library.db")) as source:
                    with sqlite3.connect(str(db_copy)) as destination:
                        source.backup(destination)
                with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
                    for path in self.engine.data_dir.rglob("*"):
                        if not path.is_file() or path.resolve() == target_path or path.name.endswith((".tmp", "-wal", "-shm")):
                            continue
                        relative = path.relative_to(self.engine.data_dir)
                        if relative.as_posix() == "library.db":
                            archive.write(db_copy, "library.db")
                        else:
                            archive.write(path, relative.as_posix())
        except (OSError, sqlite3.Error, zipfile.BadZipFile) as exc:
            self._show_error(f"备份失败：{exc}")
            return
        self._hide_error()
        self.test_status.setText(f"备份已导出：{target}")

    def _save(self) -> None:
        provider = str(self.provider_combo.currentData() or "ollama")
        url = self.url_edit.text().strip().rstrip("/")
        if provider == "ollama" and not url.startswith(("http://", "https://")):
            self._show_error("Ollama 地址需以 http:// 或 https:// 开头。")
            self.url_edit.setFocus()
            return
        model = self.model_combo.currentText().strip()
        if provider == "ollama" and not model:
            self._show_error("请选择或填写一个对话模型。")
            self.model_combo.setFocus()
            return
        web_enabled = self.web_check.isChecked()
        key = self.key_edit.text().strip()
        api_url = self.api_url_edit.text().strip().rstrip("/")
        api_model = self.api_model_edit.text().strip()
        api_key = self.api_key_edit.text().strip()
        if provider == "openai_compatible" and (not api_url.startswith(("http://", "https://")) or not api_model or not api_key):
            self._show_error("请填写有效的兼容 API 地址、模型名称和 API Key。")
            return
        self.engine.settings_store.update(
            provider=provider,
            ollama_url=url,
            model=model,
            api_base_url=api_url,
            api_model=api_model,
            api_key=api_key,
            web_enabled=web_enabled,
            tavily_api_key=key,
        )
        self.engine.apply_settings()
        self.accept()

    def _shutdown_worker(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait(4500)

    def reject(self) -> None:
        self._shutdown_worker()
        super().reject()

    def accept(self) -> None:
        self._shutdown_worker()
        super().accept()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._shutdown_worker()
        super().closeEvent(event)


class PasteTextDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.title_value = ""
        self.content_value = ""
        self.setObjectName("settingsDialog")
        self.setWindowTitle("粘贴文本")
        self.setModal(True)
        self.resize(680, 540)
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 20)
        root.setSpacing(10)
        root.addWidget(_label("粘贴文本", "dialogTitle"))
        root.addWidget(
            _label("适合导入会议纪要、笔记、文章等没有本地文件的文字内容。", "dialogSubtitle")
        )

        root.addWidget(_label("资料名称（可选）", "fieldLabel"))
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText(f"例如：项目会议纪要 {datetime.now():%Y-%m-%d}")
        self.title_edit.setClearButtonEnabled(True)
        root.addWidget(self.title_edit)

        root.addWidget(_label("文本内容", "fieldLabel"))
        self.text_edit = QTextEdit()
        self.text_edit.setObjectName("dialogTextEdit")
        self.text_edit.setAcceptRichText(False)
        self.text_edit.setPlaceholderText("在这里粘贴需要导入的知识库内容…")
        self.text_edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        root.addWidget(self.text_edit, 1)

        self.error_label = _label("", "errorLabel")
        self.error_label.hide()
        root.addWidget(self.error_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        self.import_button = QPushButton("导入知识库")
        self.import_button.setObjectName("primaryButton")
        self.import_button.setDefault(True)
        self.import_button.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.import_button)
        root.addLayout(buttons)
        self.text_edit.setFocus()

    def _accept(self) -> None:
        content = self.text_edit.toPlainText().strip()
        if not content:
            self.error_label.setText("请先粘贴要导入的文本内容。")
            self.error_label.show()
            self.text_edit.setFocus()
            return
        if len(content) > 600_000:
            self.error_label.setText("文本过长（超过 60 万字），请拆分成多份后导入。")
            self.error_label.show()
            return
        self.error_label.hide()
        self.title_value = self.title_edit.text().strip() or f"粘贴文本 {datetime.now():%Y-%m-%d %H%M}"
        self.content_value = content
        super().accept()


class UrlDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.url_value = ""
        self.setObjectName("settingsDialog")
        self.setWindowTitle("从网页链接导入")
        self.setModal(True)
        self.setMinimumWidth(600)
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 20)
        root.setSpacing(10)
        root.addWidget(_label("从网页链接导入", "dialogTitle"))
        root.addWidget(
            _label("输入公开网页地址，应用会提取正文并加入本地知识库。", "dialogSubtitle")
        )
        root.addSpacing(6)
        root.addWidget(_label("网页地址", "fieldLabel"))
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://example.com/article")
        self.url_edit.setClearButtonEnabled(True)
        root.addWidget(self.url_edit)
        root.addWidget(
            _label(
                "暂不支持直接导入需要登录的页面、PDF 链接或图片型页面。",
                "hintLabel",
            )
        )
        self.error_label = _label("", "errorLabel")
        self.error_label.hide()
        root.addWidget(self.error_label)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        self.import_button = QPushButton("导入知识库")
        self.import_button.setObjectName("primaryButton")
        self.import_button.setDefault(True)
        self.import_button.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.import_button)
        root.addLayout(buttons)
        self.url_edit.setFocus()

    def _accept(self) -> None:
        try:
            value = normalize_url(self.url_edit.text())
        except ExtractionError as exc:
            self.error_label.setText(str(exc))
            self.error_label.show()
            self.url_edit.setFocus()
            return
        self.url_value = value
        super().accept()


class ChatHistoryDialog(QDialog):
    def __init__(self, records: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle("聊天记录")
        self.setMinimumSize(520, 480)
        self.path_value = ""
        root = QVBoxLayout(self)
        root.addWidget(_label("按日期保存的本地对话", "dialogTitle"))
        root.addWidget(_label("选择一条记录即可在当前窗口继续回顾。", "dialogSubtitle"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索话题")
        self.search.setClearButtonEnabled(True)
        root.addWidget(self.search)
        self.list = QListWidget()
        self.list.setObjectName("chatHistoryList")
        for record in records:
            title = str(record.get("title") or "新对话")
            updated = str(record.get("updated_at") or "")[:16].replace("T", " ")
            item = QListWidgetItem(f"{updated}  ·  {title}")
            item.setData(Qt.ItemDataRole.UserRole, record.get("path", ""))
            item.setToolTip(title)
            self.list.addItem(item)
        self.search.textChanged.connect(self._filter)
        root.addWidget(self.list, 1)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        cancel = QPushButton("取消")
        open_button = QPushButton("打开对话")
        open_button.setObjectName("primaryButton")
        open_button.setDefault(True)
        cancel.clicked.connect(self.reject)
        open_button.clicked.connect(self._accept)
        self.list.itemDoubleClicked.connect(self._accept_item)
        bottom.addWidget(cancel)
        bottom.addWidget(open_button)
        root.addLayout(bottom)

    def _filter(self, text: str) -> None:
        needle = text.strip().casefold()
        for index in range(self.list.count()):
            item = self.list.item(index)
            item.setHidden(needle not in item.text().casefold())

    def _accept_item(self, *_args):
        self._accept()

    def _accept(self):
        item = self.list.currentItem()
        if item is not None:
            self.path_value = str(item.data(Qt.ItemDataRole.UserRole) or "")
            if self.path_value:
                super().accept()


class PromptPreviewDialog(QDialog):
    def __init__(self, template: dict[str, str], parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"提示词预览 · {template['name']}")
        self.setMinimumSize(560, 420)
        root = QVBoxLayout(self)
        root.addWidget(_label(template["name"], "dialogTitle"))
        root.addWidget(_label("规则在新发送的回答中生效；模型与温度等参数不受此设置影响。", "dialogSubtitle"))
        content = QTextEdit()
        content.setReadOnly(True)
        content.setPlainText(template["content"])
        root.addWidget(content, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        close = QPushButton("关闭")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        root.addLayout(row)


class RecycleBinDialog(QDialog):
    def __init__(self, engine: DocumentAssistantEngine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.setWindowTitle("知识库回收站")
        self.setMinimumSize(540, 430)
        root = QVBoxLayout(self)
        root.addWidget(_label("知识库回收站", "dialogTitle"))
        root.addWidget(_label("移入回收站的资料可恢复；永久删除后无法从软件中恢复。", "dialogSubtitle"))
        self.list = QListWidget()
        self.list.setObjectName("recycleBinList")
        self.list.currentItemChanged.connect(self._on_selection_changed)
        root.addWidget(self.list, 1)

        actions = QHBoxLayout()
        self.restore_button = QPushButton("恢复")
        self.restore_button.setObjectName("primaryButton")
        self.restore_button.clicked.connect(self._restore_selected)
        self.delete_button = QPushButton("永久删除")
        self.delete_button.setObjectName("dangerButton")
        self.delete_button.clicked.connect(self._delete_selected)
        self.empty_button = QPushButton("清空回收站")
        self.empty_button.setObjectName("dangerButton")
        self.empty_button.clicked.connect(self._empty_trash)
        close_button = QPushButton("关闭")
        close_button.clicked.connect(self.accept)
        actions.addWidget(self.restore_button)
        actions.addWidget(self.delete_button)
        actions.addWidget(self.empty_button)
        actions.addStretch(1)
        actions.addWidget(close_button)
        root.addLayout(actions)
        self._refresh()

    def _refresh(self) -> None:
        self.list.clear()
        for record in self.engine.list_deleted_documents():
            deleted = str(record.get("deleted_at") or "")[:16].replace("T", " ")
            item = QListWidgetItem(f"{record.get('name', '未命名资料')}\n移入时间：{deleted}")
            item.setData(Qt.ItemDataRole.UserRole, record.get("id", ""))
            item.setToolTip(str(record.get("source") or record.get("name") or ""))
            self.list.addItem(item)
        self.empty_button.setEnabled(self.list.count() > 0)
        self._on_selection_changed(self.list.currentItem(), None)

    def _on_selection_changed(self, current, _previous) -> None:
        selected = current is not None
        self.restore_button.setEnabled(selected)
        self.delete_button.setEnabled(selected)

    def _selected_id(self) -> str:
        item = self.list.currentItem()
        return str(item.data(Qt.ItemDataRole.UserRole) or "") if item else ""

    def _show_error(self, title: str, error: Exception) -> None:
        QMessageBox.warning(self, title, str(error))

    def _restore_selected(self) -> None:
        doc_id = self._selected_id()
        if not doc_id:
            return
        try:
            self.engine.restore_document(doc_id)
            self._refresh()
        except Exception as exc:
            self._show_error("恢复失败", exc)

    def _delete_selected(self) -> None:
        doc_id = self._selected_id()
        if not doc_id:
            return
        answer = QMessageBox.question(
            self,
            "永久删除资料",
            "永久删除所选资料及其知识库副本？此操作无法撤销。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.engine.permanently_delete_document(doc_id)
            self._refresh()
        except Exception as exc:
            self._show_error("删除失败", exc)

    def _empty_trash(self) -> None:
        if not self.list.count():
            return
        answer = QMessageBox.question(
            self,
            "清空回收站",
            f"永久删除回收站中的 {self.list.count()} 份资料？此操作无法撤销。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.engine.empty_trash()
            self._refresh()
        except Exception as exc:
            self._show_error("清空失败", exc)
