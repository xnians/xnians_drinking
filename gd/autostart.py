# -*- coding: utf-8 -*-
"""autostart.py —— 开机自启动

做法和原来的喝水提醒一致：往「启动」文件夹里放一个 .vbs，不用管理员权限，
不进注册表，用户随时能在任务管理器的「启动」页里关掉，删掉文件也就取消了。

.vbs 里不写死路径，而是转去调用同目录的「启动.vbs」——那个脚本本来就会自己
找带 tkinter 的 Python，整个文件夹搬到别的电脑也能用。文件用 UTF-16LE + BOM
写，Windows 脚本宿主才不会把中文注释认成乱码。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Tuple

from .paths import BASE_DIR

NAME = "咕咚校园桌面助手.vbs"


def startup_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    return base / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def startup_file() -> Path:
    return startup_dir() / NAME


def is_enabled() -> bool:
    try:
        return startup_file().exists()
    except OSError:
        return False


def _target() -> Path:
    """优先走「启动.vbs」（自带解释器探测），没有就退回同目录的主程序。"""
    vbs = BASE_DIR / "启动.vbs"
    return vbs if vbs.exists() else (BASE_DIR / "咕咚校园.py")


def _script(target: Path) -> str:
    quoted = str(target).replace('"', '""')
    return (
        "' 咕咚校园 · 桌面助手 —— 开机自启动\r\n"
        "' 由「设置 · 启动与快捷键」里的开关生成；删掉本文件即取消自启。\r\n"
        "Set sh = CreateObject(\"WScript.Shell\")\r\n"
        "sh.CurrentDirectory = \"{folder}\"\r\n"
        "sh.Run Chr(34) & \"{target}\" & Chr(34), 0, False\r\n"
    ).format(folder=str(BASE_DIR).replace('"', '""'), target=quoted)


def set_enabled(flag: bool) -> Tuple[bool, str]:
    """写入或删除启动项，返回 (是否成功, 给人看的一句话)。"""
    path = startup_file()
    if not flag:
        try:
            if path.exists():
                path.unlink()
            return True, "已取消开机自启动"
        except OSError as exc:
            return False, "取消失败：{}".format(exc)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # 写字节而不是 write_text：文本模式会把 \n 再翻成 \r\n，变成 \r\r\n，
        # 某些 Windows 版本的脚本宿主会因此解析出错。
        path.write_bytes(_script(_target()).encode("utf-16"))
        return True, "已加入开机启动"
    except OSError as exc:
        return False, "写入失败：{}".format(exc)


def repair() -> None:
    """程序挪过位置后，启动项里记的还是旧路径，启动时顺手纠正一次。"""
    try:
        if is_enabled() and startup_file().read_text(encoding="utf-16") != _script(_target()):
            set_enabled(True)
    except (OSError, UnicodeDecodeError):
        pass
