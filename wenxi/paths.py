"""应用路径与资源定位。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "文析"
APP_DISPLAY_NAME = "文析 · 本地知识助理"
APP_ID = "WenXiAssistant"
APP_VERSION = "1.3.2"


def project_root() -> Path:
    """源码运行时的项目根目录。"""
    return Path(__file__).resolve().parent.parent


def bundled_root() -> Path:
    """打包后资源所在的目录；源码运行时等同于项目根目录。"""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return project_root()


def resource_path(relative: str) -> Path:
    return bundled_root() / relative


def asset_path(relative: str) -> Path:
    return resource_path("assets") / relative


def local_data_root() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))


def app_data_dir() -> Path:
    """用户数据目录。设置 WENXI_DATA_DIR 可方便测试或做便携版。"""
    override = os.environ.get("WENXI_DATA_DIR", "").strip()
    if override:
        path = Path(override).expanduser().resolve()
    else:
        path = local_data_root() / APP_ID
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_pdf_path() -> Path:
    """随应用附带的初始资料。"""
    return resource_path("data") / "data.pdf"
