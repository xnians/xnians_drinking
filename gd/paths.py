# -*- coding: utf-8 -*-
"""paths.py —— 路径统一在这里算，源码运行和 PyInstaller 打包都能用。

数据文件永远放在"程序所在目录"，不放临时解包目录：单文件打包时
sys._MEIPASS 每次运行都会变，把 data.json 放那儿等于每次重启都丢数据。
"""

from __future__ import annotations

import sys
from pathlib import Path


def _app_dir() -> Path:
    if getattr(sys, "frozen", False):          # PyInstaller 单文件
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


BASE_DIR = _app_dir()
ASSET_DIR = BASE_DIR / "assets"
DATA_FILE = BASE_DIR / "data.json"


def asset(*parts: str) -> Path:
    """素材路径。打包后素材在 _MEIPASS 里，优先用程序目录，找不到再退回。"""
    p = ASSET_DIR.joinpath(*parts)
    if p.exists():
        return p
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        q = Path(meipass).joinpath("assets", *parts)
        if q.exists():
            return q
    return p
