"""文析 · 本地知识助理的桌面应用入口。

运行源码：
    python main_gui.py

运行测试或使用独立数据目录：
    set WENXI_DATA_DIR=D:\my_wenxi_data && python main_gui.py
"""
from __future__ import annotations

import sys

from wenxi.application import main

if __name__ == "__main__":
    sys.exit(main())
