"""把“文析 · 本地知识助理”打包成 Windows 桌面应用。

默认构建文件夹版本，安装到 %LOCALAPPDATA%\\Programs\\WenXiAssistant，
并在桌面创建“文析知识助理”快捷方式。加 --onefile 可生成单文件版本。

用法：
    python build_desktop.py
    python build_desktop.py --skip-desktop-copy
    python build_desktop.py --onefile

需要当前 Python 已安装 requirements-build.txt 中的依赖。
"""
from __future__ import annotations

import argparse
import base64
import ctypes
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD_NAME = "WenXiAssistant"
DESKTOP_FILENAME = "文析知识助理.exe"

EXCLUDES = [
    "PyQt5", "PyQt6",
    "torch", "torchvision", "torchaudio", "transformers", "sentence_transformers",
    "langchain", "langchain_core", "langchain_community", "langchain_ollama",
    "langchain_huggingface", "langchain_chroma", "langchain_text_splitters",
    "langgraph", "chromadb", "pandas", "numpy", "scipy", "matplotlib",
    "openpyxl", "PIL", "tkinter", "IPython", "jupyter", "notebook", "pytest",
    "cryptography", "Crypto",
]

# Conda 环境里的部分 pyd 依赖 Library/bin 下的 DLL；PyInstaller 不会自动全部收集。
NATIVE_DLLS = [
    "sqlite3.dll",
    "liblzma.dll",
    "libbz2.dll",
    "libexpat.dll",
    "ffi.dll",
    "libcrypto-3-x64.dll",
    "libssl-3-x64.dll",
]


def desktop_directory() -> Path | None:
    if sys.platform == "win32":
        buffer = ctypes.create_unicode_buffer(260)
        csidl_desktop = 0x0010
        result = ctypes.windll.shell32.SHGetFolderPathW(None, csidl_desktop, None, 0, buffer)
        if result == 0 and buffer.value:
            return Path(buffer.value)
    for candidate in (Path.home() / "Desktop", Path.home() / "OneDrive" / "Desktop"):
        if candidate.is_dir():
            return candidate
    return None


def programs_directory() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    return base / "Programs"


def _ps_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def create_shortcut(link: Path, target: Path, working_dir: Path, icon: Path, description: str) -> None:
    """通过 WScript.Shell 创建桌面快捷方式。"""
    script = "\n".join(
        [
            "$ErrorActionPreference = 'Stop'",
            "$shell = New-Object -ComObject WScript.Shell",
            f"$shortcut = $shell.CreateShortcut({_ps_quote(str(link))})",
            f"$shortcut.TargetPath = {_ps_quote(str(target))}",
            f"$shortcut.WorkingDirectory = {_ps_quote(str(working_dir))}",
            f"$shortcut.IconLocation = {_ps_quote(str(icon) + ',0')}",
            f"$shortcut.Description = {_ps_quote(description)}",
            "$shortcut.WindowStyle = 1",
            "$shortcut.Save()",
        ]
    )
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        check=True,
    )


def install_target_directory() -> Path:
    """优先安装到 Programs，权限不足时退回到用户主目录；返回可写目标目录。"""
    candidates = [
        programs_directory() / "WenXiAssistant",
        Path.home() / "WenXiAssistant",
    ]
    for candidate in candidates:
        try:
            candidate.parent.mkdir(parents=True, exist_ok=True)
            probe = candidate.parent / ".wenxi_install_probe"
            probe.mkdir(exist_ok=True)
            probe.rmdir()
            return candidate
        except OSError:
            continue
    raise RuntimeError("找不到可写的安装目录，请手动复制 dist 文件夹到目标位置。")


def install_onedir(exe: Path, desktop: Path | None) -> None:
    """把文件夹版本安装到用户程序目录，并在桌面创建快捷方式。"""
    source_dir = exe.parent
    target_dir = install_target_directory()
    if target_dir.exists():
        shutil.rmtree(target_dir)
    shutil.copytree(source_dir, target_dir)
    installed_exe = target_dir / exe.name
    print(f"已安装到：{target_dir}")
    if desktop is not None:
        link_name = "文析知识助理.lnk" if exe.stem == BUILD_NAME else f"{exe.stem}.lnk"
        link = desktop / link_name
        create_shortcut(
            link,
            installed_exe,
            target_dir,
            installed_exe,
            "文析 · 本地知识助理：本地文档问答与多格式资料导入",
        )
        print(f"桌面快捷方式：{link}")


def ensure_dependencies() -> None:
    missing = []
    for module in ("PySide6", "pypdf", "PyInstaller", "win32com.client"):
        try:
            __import__(module)
        except ImportError:
            missing.append(module)
    if missing:
        raise SystemExit(
            "当前 Python 缺少构建依赖：{}。\n"
            "请先执行：{} -m pip install -r requirements-build.txt".format(
                "、".join(missing), sys.executable
            )
        )


def native_library_dir() -> Path | None:
    for base in (Path(sys.base_prefix), Path(sys.prefix)):
        candidate = base / "Library" / "bin"
        if candidate.is_dir():
            return candidate
    return None


def build_args(console: bool = False, onedir: bool = True) -> list[str]:
    args = [
        sys.executable,
        "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir" if onedir else "--onefile",
        "--console" if console else "--windowed",
        "--name", BUILD_NAME,
        "--icon", str(ROOT / "assets" / "app.ico"),
        "--version-file", str(ROOT / "scripts" / "version_info.txt"),
        "--add-data", f"{ROOT / 'assets'}{os.pathsep}assets",
        "--add-data", f"{ROOT / 'data' / 'data.pdf'}{os.pathsep}data",
        "--collect-submodules", "pypdf",
        "--collect-submodules", "win32com",
        "--hidden-import", "pythoncom",
        "--hidden-import", "pywintypes",
        "--workpath", str(ROOT / "build" / "pyinstaller"),
        "--specpath", str(ROOT / "build"),
        "--paths", str(ROOT),
    ]
    library_dir = native_library_dir()
    if library_dir is not None:
        for dll in NATIVE_DLLS:
            dll_path = library_dir / dll
            if dll_path.exists():
                args.extend(["--add-binary", f"{dll_path}{os.pathsep}."])
    for module in EXCLUDES:
        args.extend(["--exclude-module", module])
    args.append(str(ROOT / "main_gui.py"))
    return args


def build_environment() -> dict:
    env = os.environ.copy()
    library_dir = native_library_dir()
    if library_dir is not None:
        env["PATH"] = str(library_dir) + os.pathsep + env.get("PATH", "")
    env["PYTHONUTF8"] = "1"
    return env


def main() -> int:
    parser = argparse.ArgumentParser(description="构建文析桌面应用")
    parser.add_argument("--skip-desktop-copy", action="store_true", help="只构建，不安装到桌面")
    parser.add_argument("--portable", action="store_true", help="构建可复制到其他 Windows 电脑的 ZIP 包（不安装到本机）")
    parser.add_argument("--name", default=BUILD_NAME, help="构建产物名称（不含扩展名）")
    parser.add_argument("--console", action="store_true", help="调试用：构建带控制台窗口的版本")
    parser.add_argument(
        "--onefile",
        action="store_true",
        help="构建单文件版本（复制到桌面）；默认构建文件夹版本并创建桌面快捷方式",
    )
    options = parser.parse_args()
    onedir = not options.onefile

    os.chdir(ROOT)
    ensure_dependencies()
    print(f"Python: {sys.executable}")
    command = build_args(console=options.console, onedir=onedir)
    if options.name != BUILD_NAME:
        index = command.index("--name") + 1
        command[index] = options.name
    print("开始构建，请稍候……")
    result = subprocess.run(command, env=build_environment())
    if result.returncode != 0:
        print("PyInstaller 构建失败。", file=sys.stderr)
        return result.returncode

    exe = (
        ROOT / "dist" / options.name / f"{options.name}.exe"
        if onedir
        else ROOT / "dist" / f"{options.name}.exe"
    )
    if not exe.exists():
        print(f"未找到构建产物：{exe}", file=sys.stderr)
        return 1
    print(f"构建完成：{exe}")

    if options.portable:
        archive = ROOT / "dist" / f"{options.name}_Portable"
        if onedir:
            note = exe.parent / "使用说明.txt"
            note.write_text(
                "请先将整个 ZIP 压缩包解压到普通文件夹，再打开本文件所在的应用文件夹运行：\n"
                f"  {exe.name}\n\n"
                "不要从压缩包预览中直接运行，也不要单独移动 EXE。程序需要与 EXE 同目录的 _internal 文件夹。\n"
                "本地模型模式仍需安装 Ollama 并下载模型；云端模式需网络和个人 API Key。\n",
                encoding="utf-8",
            )
            shutil.make_archive(str(archive), "zip", root_dir=exe.parent.parent, base_dir=exe.parent.name)
        else:
            shutil.make_archive(str(archive), "zip", root_dir=exe.parent, base_dir=exe.name)
        print(f"便携包：{archive.with_suffix('.zip')}")
        return 0

    if options.skip_desktop_copy:
        return 0
    desktop = desktop_directory()
    if desktop is not None:
        desktop.mkdir(parents=True, exist_ok=True)
    if onedir:
        install_onedir(exe, desktop)
    else:
        if desktop is None:
            print("未找到桌面目录，构建产物仍保留在 dist 中。", file=sys.stderr)
            return 0
        target = desktop / (DESKTOP_FILENAME if options.name == BUILD_NAME else f"{options.name}.exe")
        shutil.copy2(exe, target)
        print(f"已放到桌面：{target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
