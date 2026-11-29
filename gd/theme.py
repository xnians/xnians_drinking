# -*- coding: utf-8 -*-
"""theme.py —— 配色、字体、DPI

两套配色（浅色 / 深色）用同一组语义键，页面里只写 `t.p["primary"]` 这类名字，
换主题时界面自动跟着走，不用在每个控件上改颜色。
"""

from __future__ import annotations

import sys
import tkinter as tk
from tkinter import font as tkfont

LIGHT = {
    "bg": "#F1F5FA",
    "sidebar": "#FFFFFF",
    "card": "#FFFFFF",
    "card_alt": "#F7FAFE",
    "text": "#182030",
    "muted": "#77849A",
    "faint": "#A9B4C4",
    "line": "#E4EAF3",
    "primary": "#3B82F6",
    "primary_dark": "#2563EB",
    "primary_soft": "#E9F1FE",
    "mint": "#25B48C",
    "mint_soft": "#E3F6F0",
    "amber": "#E9962B",
    "amber_soft": "#FDF2E0",
    "danger": "#E0524F",
    "danger_soft": "#FDEBEA",
    "shadow": "#DDE5F0",
    "on_primary": "#FFFFFF",
}

DARK = {
    "bg": "#0F141B",
    "sidebar": "#151C25",
    "card": "#1A222C",
    "card_alt": "#202A36",
    "text": "#E8EFF8",
    "muted": "#8C99AC",
    "faint": "#5F6C7C",
    "line": "#28323F",
    "primary": "#5B9DFF",
    "primary_dark": "#4787EB",
    "primary_soft": "#1C2B41",
    "mint": "#35C9A5",
    "mint_soft": "#15322B",
    "amber": "#E9A93F",
    "amber_soft": "#332818",
    "danger": "#F07074",
    "danger_soft": "#372224",
    "shadow": "#0A0E13",
    "on_primary": "#0B1220",
}

TONE = {
    "ok": "mint",
    "warn": "amber",
    "high": "amber",
    "over": "danger",
    "primary": "primary",
}

_CANDIDATES = ("Microsoft YaHei UI", "微软雅黑", "PingFang SC", "Source Han Sans SC",
               "Noto Sans CJK SC", "SimHei", "TkDefaultFont")


def set_dpi_awareness() -> None:
    """Windows 上关掉系统缩放模糊，1080p 125% 缩放的笔记本才不会糊成一团。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class Theme:
    """三个倍率各管一件事，别看混了：

    scale  布局倍率（DPI / 96）。间距、控件像素尺寸用它，1080p 125% 缩放时 1.25。
    ppp    每磅多少像素（DPI / 72），字号换算用它。注意不是 scale：
           Tk 的 "tk scaling" 就是"每磅像素"，系统默认 dpi/72，
           早期这里错写成 dpi/96，等于把所有字号压小 25%，高分屏上尤其明显。
    ui     正文字号倍率（随窗口大小浮动，1.0–1.22）。窗口越大字越大，
           大屏全屏时内容不会缩在左上角。
    """

    def __init__(self) -> None:
        self.name = "light"
        self.p = dict(LIGHT)
        self.family = "Microsoft YaHei UI"
        self.scale = 1.0
        self.ppp = 1.3333
        self.ui = 1.0
        self._root: tk.Misc | None = None
        self._fonts: dict = {}

    # ---------- 初始化 ----------
    def install(self, root: tk.Tk) -> None:
        try:
            available = set(tkfont.families(root))
        except Exception:
            available = set()
        for name in _CANDIDATES:
            if name in available:
                self.family = name
                break
        try:
            dpi = float(root.winfo_fpixels("1i"))
        except Exception:
            dpi = 96.0
        self.scale = max(1.0, min(2.2, dpi / 96.0))
        self.ppp = max(1.0, min(3.4, dpi / 72.0))
        try:
            root.tk.call("tk", "scaling", self.ppp)
        except Exception:
            pass
        self._root = root
        self._fonts.clear()

    # ---------- 主题 ----------
    def use(self, name: str) -> None:
        self.name = "dark" if name == "dark" else "light"
        self.p = dict(DARK if self.name == "dark" else LIGHT)

    @property
    def dark(self) -> bool:
        return self.name == "dark"

    def tone(self, key: str) -> str:
        return self.p[TONE.get(key, "primary")]

    def tone_soft(self, key: str) -> str:
        name = TONE.get(key, "primary")
        return self.p.get(name + "_soft", self.p["card_alt"])

    # ---------- 字体 ----------
    def f(self, size: float = 10, weight: str = "normal"):
        """统一的字体入口。

        返回的是**命名字体对象**而不是元组：命名字体改一次 size，所有用它的
        标签和画布文字立刻跟着变，不用重建界面（见 set_ui）。
        字号按"磅 → 像素"显式换算后再取负值，交给 Tk 的是像素尺寸，
        这样 round() 的节奏由我们控制，ui 每涨 5% 都能真的落到位。
        """
        key = (round(float(size), 2), weight)
        fn = self._fonts.get(key)
        if fn is None:
            fn = tkfont.Font(root=self._root, family=self.family,
                             size=self._px_size(size), weight=weight)
            self._fonts[key] = fn
        return fn

    def _px_size(self, size: float) -> int:
        return -max(6, int(round(float(size) * self.ppp * self.ui)))

    def set_ui(self, ui: float) -> bool:
        """调整正文字号倍率，返回是否真的变了。"""
        ui = round(max(1.0, min(1.22, ui)) / 0.05) * 0.05
        ui = round(ui, 2)
        if abs(ui - self.ui) < 1e-6:
            return False
        self.ui = ui
        for (base, _weight), fn in self._fonts.items():
            try:
                fn.configure(size=self._px_size(base))
            except Exception:
                pass
        return True

    def grow(self, value: float) -> int:
        """跟着字号一起长的像素尺寸（进度环、图表高度、弹窗宽度这类）。"""
        return int(round(float(value) * self.ui))

    def px(self, value: float) -> int:
        return int(round(value * self.scale))


t = Theme()
