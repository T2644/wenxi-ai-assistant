"""应用启动入口。"""
from __future__ import annotations

import ctypes
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QTimer, QTranslator, Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from .engine import DocumentAssistantEngine
from .main_window import MainWindow
from .paths import (
    APP_DISPLAY_NAME,
    APP_ID,
    APP_VERSION,
    app_data_dir,
    asset_path,
    resource_path,
)
from .theme import build_stylesheet

logger = logging.getLogger(__name__)


def _set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:
        pass


def _setup_logging(data_dir: Path) -> None:
    log_dir = data_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_dir / "app.log", maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    )
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def _install_translator(app: QApplication) -> None:
    candidates = [
        asset_path("translations") / "qtbase_zh_CN.qm",
    ]
    try:
        candidates.append(
            Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)) / "qtbase_zh_CN.qm"
        )
    except Exception:
        pass
    for candidate in candidates:
        if not candidate.exists():
            continue
        translator = QTranslator(app)
        if translator.load(str(candidate)):
            app.installTranslator(translator)
            return


def _show_fatal(message: str) -> None:
    app = QApplication.instance()
    if app is None:
        return
    box = QMessageBox()
    box.setWindowTitle("启动失败")
    box.setIcon(QMessageBox.Icon.Critical)
    box.setText("应用启动失败")
    box.setInformativeText(message)
    button = box.addButton("退出", QMessageBox.ButtonRole.AcceptRole)
    box.setDefaultButton(button)
    box.exec()


def main() -> int:
    _set_windows_app_id()
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_DISPLAY_NAME)
    app.setOrganizationName("WenXi")
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setWindowIcon(QIcon(str(asset_path("app.ico"))))
    _install_translator(app)

    try:
        data_dir = app_data_dir()
        _setup_logging(data_dir)
        app.setStyleSheet(build_stylesheet(asset_path("")))
        engine = DocumentAssistantEngine(data_dir=data_dir, auto_seed=True)
    except Exception as exc:
        logger.exception("启动初始化失败")
        _show_fatal(
            "无法初始化本地知识库。\n"
            f"{exc}\n\n"
            "请确认当前用户对应用数据目录有写入权限，然后重新启动。"
        )
        return 1

    window = MainWindow(engine)
    window.show()

    # 仅用于开发与自动化截图测试；正常使用不会触发。
    auto_query = os.environ.get("WENXI_TEST_QUERY", "").strip()
    if auto_query:
        QTimer.singleShot(900, lambda: window._send(auto_query))
    screenshot = os.environ.get("WENXI_SCREENSHOT", "").strip()
    if screenshot:
        delay = int(os.environ.get("WENXI_SCREENSHOT_DELAY", "1600") or "1600")

        def capture() -> None:
            try:
                target = Path(screenshot)
                target.parent.mkdir(parents=True, exist_ok=True)
                window.grab().save(str(target))
            finally:
                QTimer.singleShot(150, app.quit)

        QTimer.singleShot(delay, capture)

    return app.exec()
