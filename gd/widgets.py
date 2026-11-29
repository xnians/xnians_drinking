# -*- coding: utf-8 -*-
"""widgets.py —— 自绘控件

tkinter 自带的按钮是方的、ttk 又改不动配色，所以几个关键控件自己用 Canvas 画：
圆角按钮、进度环、柱状图、热力图、开关、侧栏项、统一提醒弹窗。
好处是浅色/深色两套主题都能跟着配色走，也不会因为系统主题不同而变形。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from typing import Any, Callable, Dict, List, Optional, Sequence

from .paths import asset
from .theme import t

_IMG_CACHE: Dict[Any, Any] = {}


# --------------------------------------------------------------------------
# 基础
# --------------------------------------------------------------------------
def image(rel: str, target: Optional[int] = None):
    """加载 assets 下的 PNG，按目标像素做整数倍缩放（Tk 只支持 zoom/subsample）。"""
    key = (rel, target)
    if key in _IMG_CACHE:
        return _IMG_CACHE[key]
    try:
        img = tk.PhotoImage(file=str(asset(*rel.split("/"))))
        if target:
            factor = img.width() / float(target)
            if factor >= 1.9:
                img = img.subsample(max(1, int(round(factor))))
            elif factor <= 0.55:
                img = img.zoom(max(1, int(round(1 / factor))))
        _IMG_CACHE[key] = img
    except Exception:
        _IMG_CACHE[key] = None
    return _IMG_CACHE[key]


def round_rect(cv: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float,
               fill: str, outline: str = "", width: int = 1, tags: str = "") -> int:
    """平滑多边形近似圆角矩形——比逐段 arc 拼接好维护，视觉上足够圆。"""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
           x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
           x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, splinesteps=20, fill=fill,
                             outline=outline or fill, width=width, tags=tags)


def draw_icon(cv: tk.Canvas, name: str, cx: float, cy: float, size: float,
              color: str, width: float = 1.7, tags: str = "") -> None:
    """一套极简线性图标。size 是外接方形边长。"""
    s = size / 2.0
    w = max(1, int(round(width)))
    if name == "drop":
        pts = [cx, cy - s, cx + s * 0.78, cy + s * 0.28, cx + s * 0.44, cy + s * 0.86,
               cx, cy + s, cx - s * 0.44, cy + s * 0.86, cx - s * 0.78, cy + s * 0.28]
        cv.create_polygon(pts, smooth=True, splinesteps=18, fill="",
                          outline=color, width=w, tags=tags)
    elif name == "calendar":
        cv.create_rectangle(cx - s, cy - s * 0.82, cx + s, cy + s * 0.9,
                            outline=color, width=w, tags=tags)
        cv.create_line(cx - s, cy - s * 0.3, cx + s, cy - s * 0.3, fill=color, width=w, tags=tags)
        cv.create_line(cx - s * 0.45, cy - s, cx - s * 0.45, cy - s * 0.6,
                       fill=color, width=w, tags=tags)
        cv.create_line(cx + s * 0.45, cy - s, cx + s * 0.45, cy - s * 0.6,
                       fill=color, width=w, tags=tags)
    elif name == "gear":
        cv.create_oval(cx - s * 0.42, cy - s * 0.42, cx + s * 0.42, cy + s * 0.42,
                       outline=color, width=w, tags=tags)
        cv.create_oval(cx - s * 0.92, cy - s * 0.92, cx + s * 0.92, cy + s * 0.92,
                       outline=color, width=w, tags=tags)
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            cv.create_line(cx + dx * s * 0.92, cy + dy * s * 0.92,
                           cx + dx * s * 0.55, cy + dy * s * 0.55,
                           fill=t.p["bg"], width=w + 2, tags=tags)
    elif name == "chart":
        for i, h in enumerate((0.45, 0.78, 1.0)):
            x = cx - s + i * s * 0.78
            cv.create_line(x, cy + s * 0.9, x, cy + s * 0.9 - s * 1.8 * h,
                           fill=color, width=w + 1, capstyle="round", tags=tags)
    elif name == "bell":
        cv.create_arc(cx - s * 0.8, cy - s, cx + s * 0.8, cy + s * 0.7,
                      start=0, extent=180, style="arc", outline=color, width=w, tags=tags)
        cv.create_line(cx - s * 0.8, cy - s * 0.1, cx - s * 0.8, cy + s * 0.55,
                       fill=color, width=w, tags=tags)
        cv.create_line(cx + s * 0.8, cy - s * 0.1, cx + s * 0.8, cy + s * 0.55,
                       fill=color, width=w, tags=tags)
        cv.create_line(cx - s * 0.95, cy + s * 0.55, cx + s * 0.95, cy + s * 0.55,
                       fill=color, width=w, tags=tags)
        cv.create_oval(cx - s * 0.2, cy + s * 0.62, cx + s * 0.2, cy + s * 0.95,
                       outline=color, width=w, tags=tags)
    elif name == "clock":
        cv.create_oval(cx - s * 0.92, cy - s * 0.92, cx + s * 0.92, cy + s * 0.92,
                       outline=color, width=w, tags=tags)
        cv.create_line(cx, cy, cx, cy - s * 0.55, fill=color, width=w, tags=tags)
        cv.create_line(cx, cy, cx + s * 0.45, cy + s * 0.18, fill=color, width=w, tags=tags)
    elif name == "check":
        cv.create_line(cx - s * 0.7, cy + s * 0.05, cx - s * 0.12, cy + s * 0.62,
                       cx + s * 0.75, cy - s * 0.55, fill=color, width=w + 1,
                       capstyle="round", joinstyle="round", tags=tags)
    elif name == "plus":
        cv.create_line(cx - s * 0.8, cy, cx + s * 0.8, cy, fill=color, width=w + 1,
                       capstyle="round", tags=tags)
        cv.create_line(cx, cy - s * 0.8, cx, cy + s * 0.8, fill=color, width=w + 1,
                       capstyle="round", tags=tags)
    elif name == "cup":
        cv.create_polygon([cx - s * 0.65, cy - s * 0.75, cx + s * 0.65, cy - s * 0.75,
                           cx + s * 0.45, cy + s * 0.85, cx - s * 0.45, cy + s * 0.85],
                          fill="", outline=color, width=w, tags=tags)
        cv.create_line(cx - s * 0.55, cy + s * 0.2, cx + s * 0.55, cy + s * 0.2,
                       fill=color, width=w, tags=tags)
    elif name == "sun":
        cv.create_oval(cx - s * 0.42, cy - s * 0.42, cx + s * 0.42, cy + s * 0.42,
                       outline=color, width=w, tags=tags)
        for i in range(8):
            import math
            a = math.pi * i / 4
            cv.create_line(cx + math.cos(a) * s * 0.66, cy + math.sin(a) * s * 0.66,
                           cx + math.cos(a) * s * 0.95, cy + math.sin(a) * s * 0.95,
                           fill=color, width=w, capstyle="round", tags=tags)
    elif name == "moon":
        cv.create_arc(cx - s * 0.9, cy - s * 0.9, cx + s * 0.9, cy + s * 0.9,
                      start=60, extent=250, style="arc", outline=color, width=w, tags=tags)
    elif name == "close":
        cv.create_line(cx - s * 0.55, cy - s * 0.55, cx + s * 0.55, cy + s * 0.55,
                       fill=color, width=w + 1, capstyle="round", tags=tags)
        cv.create_line(cx + s * 0.55, cy - s * 0.55, cx - s * 0.55, cy + s * 0.55,
                       fill=color, width=w + 1, capstyle="round", tags=tags)
    elif name == "trash":
        cv.create_line(cx - s * 0.75, cy - s * 0.55, cx + s * 0.75, cy - s * 0.55,
                       fill=color, width=w, tags=tags)
        cv.create_line(cx - s * 0.3, cy - s * 0.55, cx - s * 0.3, cy - s * 0.9,
                       cx + s * 0.3, cy - s * 0.9, cx + s * 0.3, cy - s * 0.55,
                       fill=color, width=w, tags=tags)
        cv.create_polygon([cx - s * 0.58, cy - s * 0.5, cx + s * 0.58, cy - s * 0.5,
                           cx + s * 0.45, cy + s * 0.9, cx - s * 0.45, cy + s * 0.9],
                          fill="", outline=color, width=w, tags=tags)
    elif name == "edit":
        cv.create_line(cx - s * 0.7, cy + s * 0.7, cx - s * 0.55, cy + s * 0.15,
                       cx + s * 0.5, cy - s * 0.9, cx + s * 0.85, cy - s * 0.55,
                       cx - s * 0.2, cy + s * 0.5, cx - s * 0.7, cy + s * 0.7,
                       fill=color, width=w, joinstyle="round", tags=tags)
    elif name == "arrow":
        cv.create_line(cx - s * 0.6, cy, cx + s * 0.6, cy, fill=color, width=w + 1,
                       capstyle="round", tags=tags)
        cv.create_line(cx + s * 0.1, cy - s * 0.5, cx + s * 0.6, cy,
                       cx + s * 0.1, cy + s * 0.5, fill=color, width=w + 1,
                       capstyle="round", joinstyle="round", tags=tags)
    elif name == "book":
        # 摊开的书：中缝 + 左右两页，比画一摞书更像"课表"
        cv.create_polygon([cx, cy - s * 0.52, cx - s * 0.82, cy - s * 0.74,
                           cx - s * 0.82, cy + s * 0.5, cx, cy + s * 0.72],
                          fill="", outline=color, width=w, joinstyle="round", tags=tags)
        cv.create_polygon([cx, cy - s * 0.52, cx + s * 0.82, cy - s * 0.74,
                           cx + s * 0.82, cy + s * 0.5, cx, cy + s * 0.72],
                          fill="", outline=color, width=w, joinstyle="round", tags=tags)
        cv.create_line(cx, cy - s * 0.52, cx, cy + s * 0.72, fill=color, width=w, tags=tags)
    elif name == "target":
        cv.create_oval(cx - s * 0.92, cy - s * 0.92, cx + s * 0.92, cy + s * 0.92,
                       outline=color, width=w, tags=tags)
        cv.create_oval(cx - s * 0.5, cy - s * 0.5, cx + s * 0.5, cy + s * 0.5,
                       outline=color, width=w, tags=tags)
        cv.create_oval(cx - s * 0.16, cy - s * 0.16, cx + s * 0.16, cy + s * 0.16,
                       fill=color, outline=color, tags=tags)
    elif name == "play":
        cv.create_polygon([cx - s * 0.55, cy - s * 0.75, cx + s * 0.78, cy,
                           cx - s * 0.55, cy + s * 0.75],
                          fill=color, outline=color, width=w, joinstyle="round", tags=tags)
    elif name == "pause":
        cv.create_line(cx - s * 0.32, cy - s * 0.68, cx - s * 0.32, cy + s * 0.68,
                       fill=color, width=max(2, int(s * 0.34)), capstyle="round", tags=tags)
        cv.create_line(cx + s * 0.32, cy - s * 0.68, cx + s * 0.32, cy + s * 0.68,
                       fill=color, width=max(2, int(s * 0.34)), capstyle="round", tags=tags)


# --------------------------------------------------------------------------
# 滚动容器
# --------------------------------------------------------------------------
class ScrollFrame(tk.Frame):
    """可滚动容器。

    两处和"随手写一个 Canvas + Scrollbar"不一样的地方：

    1. 滚轮按像素滚（yscrollincrement=1）。按"行"滚时，触摸板或高精度鼠标每次
       只给几十的 delta，int(delta/120) 会被截成 0，手感就是"滚不动 / 一顿一顿"。
    2. body 高度取"内容高度"和"视口高度"的较大者。窗口最大化后内容不满一屏时
       页面才铺得开，否则底下永远空一块。
    """

    STEP_PX = 62          # 滚轮转一格滚动的像素，约三行正文

    def __init__(self, master: tk.Misc, bg: Optional[str] = None) -> None:
        bg = bg or t.p["bg"]
        super().__init__(master, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0,
                                yscrollincrement=1)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.bar = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview,
                                width=8, troughcolor=bg, bg=t.p["line"],
                                activebackground=t.p["faint"], relief="flat", bd=0)
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self._cw, self._ch = 0, 0
        self._win_size = (0, 0)
        self._bar_on = False
        self.body.bind("<Configure>", self._on_body)
        self.canvas.bind("<Configure>", self._on_canvas)

    def _on_body(self, _e=None) -> None:
        self._fit()

    def _on_canvas(self, event) -> None:
        self._cw, self._ch = event.width, event.height
        self._fit()

    def _fit(self) -> None:
        if not self._cw or not self._ch:
            return
        h = max(self._ch, self.body.winfo_reqheight())
        if (self._cw, h) != self._win_size:
            self._win_size = (self._cw, h)
            self.canvas.itemconfigure(self._win, width=self._cw, height=h)
        self.canvas.configure(scrollregion=(0, 0, self._cw, h))

    def refit(self) -> None:
        """内容重建后补算一次。

        body 的高度一旦被撑到视口高，内容后来又变多也不会改变 body 尺寸，
        自然就不会有 <Configure>，所以得由页面自己喊一声。
        """
        if getattr(self, "_refit_pending", False):
            return
        self._refit_pending = True

        def run() -> None:
            self._refit_pending = False
            try:
                self.update_idletasks()      # 先把 pack 的几何算完，再量高度
            except Exception:
                return
            self._fit()

        self.after_idle(run)

    def _on_scroll(self, first: str, last: str) -> None:
        # 滚动条只在"该出现/该收起"时动一次布局。原来每滚一格都 pack 一遍，
        # 整个窗口跟着重排，这就是滚轮发涩的主因。
        show = not (float(first) <= 0.0 and float(last) >= 1.0)
        if show != self._bar_on:
            self._bar_on = show
            if show:
                self.bar.pack(side="right", fill="y")
            else:
                self.bar.pack_forget()
        self.bar.set(first, last)

    # ------------------------------------------------------------------ 滚轮
    def wheel(self, event) -> None:
        """由主窗口统一转发（见 咕咚校园.py），不用 Enter/Leave 动态绑全局事件。

        Enter/Leave 那一套在鼠标移到卡片上时会误判成"离开画布"，于是滚轮时灵时不灵。
        """
        if self._win_size[1] <= self._ch:
            return
        delta = int(getattr(event, "delta", 0) or 0)
        if delta:
            px = int(round(-delta * self.STEP_PX / 120.0))
            if px == 0:                       # 触摸板的小 delta 别吞掉
                px = -1 if delta > 0 else 1
        else:
            px = -self.STEP_PX
        self.canvas.yview_scroll(px, "units")

    def to_top(self) -> None:
        self.canvas.yview_moveto(0)


# --------------------------------------------------------------------------
# 圆角按钮
# --------------------------------------------------------------------------
class Pill(tk.Canvas):
    KINDS = ("primary", "soft", "ghost", "mint", "danger", "plain")

    def __init__(self, master: tk.Misc, text: str, command: Optional[Callable] = None,
                 kind: str = "primary", size: float = 10, padx: int = 14,
                 pady: int = 7, icon: str = "", bg: Optional[str] = None,
                 width: Optional[int] = None, bold: bool = True) -> None:
        self._bg = bg or master.cget("bg")
        super().__init__(master, bg=self._bg, highlightthickness=0, bd=0)
        self._text = text
        self._icon = icon
        self._kind = kind if kind in self.KINDS else "primary"
        self._command = command
        self._padx, self._pady = padx, pady
        self._font = t.f(size, "bold" if bold else "normal")
        self._enabled = True
        self._hover = False
        self._pressed = False
        self._fixed = width

        f = tkfont.Font(font=self._font)
        tw = f.measure(text)
        ih = f.metrics("linespace") * 0.72 if icon else 0
        gap = 5 if icon else 0
        w = self._fixed or (tw + ih + gap + padx * 2)
        h = f.metrics("linespace") + pady * 2
        self.configure(width=w, height=h)
        self._draw()

        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Configure>", lambda e: self._draw())

    # ---------- 外观 ----------
    def _colors(self) -> Dict[str, str]:
        p = t.p
        if not self._enabled:
            return {"fill": p["card_alt"], "text": p["faint"], "line": p["line"]}
        k = self._kind
        if k == "primary":
            fill, text = p["primary_dark"] if self._pressed else (
                p["primary"] if not self._hover else p["primary_dark"]), p["on_primary"]
        elif k == "soft":
            fill = p["primary_soft"] if not self._hover else p["line"]
            text = p["primary"]
        elif k == "mint":
            fill, text = p["mint"], "#FFFFFF" if not t.dark else "#08251D"
        elif k == "danger":
            fill, text = p["danger"], "#FFFFFF"
        elif k == "ghost":
            fill = p["card_alt"] if not self._hover else p["line"]
            text = p["text"]
        else:
            fill = p["bg"] if not self._hover else p["card_alt"]
            text = p["muted"]
        return {"fill": fill, "text": text, "line": p["line"]}

    def _draw(self) -> None:
        self.delete("all")
        w = self.winfo_width() if self.winfo_width() > 1 else int(self.cget("width"))
        h = self.winfo_height() if self.winfo_height() > 1 else int(self.cget("height"))
        c = self._colors()
        r = h / 2
        if self._kind == "plain":
            if self._hover:
                round_rect(self, 0, 0, w, h, r, c["fill"])
        elif self._kind == "ghost":
            round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, r, c["fill"],
                       outline=c["line"], width=1)
        else:
            round_rect(self, 0, 0, w, h, r, c["fill"])
        f = tkfont.Font(font=self._font)
        tw = f.measure(self._text)
        ih = f.metrics("linespace") * 0.72 if self._icon else 0
        total = tw + ih + (5 if self._icon else 0)
        x = (w - total) / 2
        if self._icon:
            draw_icon(self, self._icon, x + ih / 2, h / 2, ih, c["text"], 1.6)
            x += ih + 5
        self.create_text(x, h / 2, text=self._text, anchor="w",
                         font=self._font, fill=c["text"])

    # ---------- 交互 ----------
    def _enter(self, _e=None) -> None:
        self._hover = True
        self.configure(cursor="hand2" if self._enabled else "arrow")
        self._draw()

    def _leave(self, _e=None) -> None:
        self._hover = False
        self._pressed = False
        self._draw()

    def _press(self, _e=None) -> None:
        if not self._enabled:
            return
        self._pressed = True
        self._draw()

    def _release(self, _e=None) -> None:
        if not self._enabled:
            return
        was = self._pressed
        self._pressed = False
        self._draw()
        if was and self._command:
            self._command()

    # ---------- 对外 ----------
    def set_text(self, text: str) -> None:
        if text != self._text:
            self._text = text
            if not self._fixed:
                f = tkfont.Font(font=self._font)
                ih = f.metrics("linespace") * 0.72 if self._icon else 0
                self.configure(width=f.measure(text) + ih + (5 if self._icon else 0)
                               + self._padx * 2)
            self._draw()

    def set_kind(self, kind: str) -> None:
        self._kind = kind if kind in self.KINDS else "primary"
        self._draw()

    def set_enabled(self, flag: bool) -> None:
        self._enabled = bool(flag)
        self.configure(cursor="hand2" if flag else "arrow")
        self._draw()


# --------------------------------------------------------------------------
# 进度环
# --------------------------------------------------------------------------
class Ring(tk.Canvas):
    def __init__(self, master: tk.Misc, size: int = 168, thickness: int = 13,
                 bg: Optional[str] = None) -> None:
        super().__init__(master, width=size, height=size,
                         bg=bg or master.cget("bg"), highlightthickness=0, bd=0)
        self._size, self._th = size, thickness
        self._value = (0, 8)
        self._draw()

    def set(self, done: int, goal: int, caption: str = "今日饮水") -> None:
        self._value = (max(0, int(done)), max(1, int(goal)))
        self._caption = caption
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        p = t.p
        s, th = self._size, self._th
        pad = th / 2 + 2
        box = (pad, pad, s - pad, s - pad)
        done, goal = self._value
        ratio = min(1.0, done / goal) if goal else 0
        self.create_oval(*box, outline=p["line"], width=th)
        if ratio > 0:
            self.create_arc(*box, start=90, extent=-359.9 * ratio, style="arc",
                            outline=p["primary"], width=th)
            self.create_arc(*box, start=90, extent=-359.9 * ratio, style="arc",
                            outline=p["mint"], width=max(2, th // 3))
        cap = getattr(self, "_caption", "今日饮水")
        self.create_text(s / 2, s / 2 - t.px(10), text="{}".format(done),
                         font=t.f(30, "bold"), fill=p["text"])
        self.create_text(s / 2 + t.px(24), s / 2 - t.px(4), text="/{}".format(goal),
                         font=t.f(11), fill=p["muted"], anchor="w")
        self.create_text(s / 2, s / 2 + t.px(22), text=cap,
                         font=t.f(9), fill=p["muted"])


class Stepper(tk.Frame):
    """− [ 45 ] + 的步进器：数字可以直接打字改。

    原来的中间是个 Label，从 45 调到 15 得点六下；现在它是输入框，
    回车或点到别处就生效，写错了（字母、空、超范围）还原成上一个值。
    两颗按钮退化成微调，仍然按 step 走。

    回调有两种写法：
        command(delta)   —— 老写法，自己按 delta 算新值再 set()
        on_set(value)    —— 新写法，直接收到夹好的绝对值
    """

    def __init__(self, master: tk.Misc, value: int, lo: int, hi: int,
                 command: Optional[Callable[[int], None]] = None, step: int = 1,
                 on_set: Optional[Callable[[int], None]] = None,
                 width: int = 3) -> None:
        super().__init__(master, bg=master.cget("bg"))
        self._lo, self._hi = int(lo), int(hi)
        self._command = command
        self._on_set = on_set
        # 分钟数这类"一次调 1 太磨人"的量，交给调用方给步长
        self._step = max(1, int(step))
        self._value = self._clamp(value)
        bg = self.cget("bg")

        Pill(self, "−", command=lambda: self._bump(-self._step), kind="ghost", size=9,
             padx=7, pady=2, bg=bg).pack(side="left")

        self.var = tk.StringVar(value=str(self._value))
        # 只放数字：字母、符号直接打不进去，省得提交时再猜用户想写什么
        check = (self.register(self._validate), "%P")
        self.entry = tk.Entry(self, textvariable=self.var, width=width,
                              font=t.f(10, "bold"), justify="center",
                              bg=t.p["card_alt"], fg=t.p["text"], relief="flat", bd=0,
                              insertbackground=t.p["text"], highlightthickness=1,
                              highlightbackground=t.p["line"],
                              highlightcolor=t.p["primary"], validate="key",
                              validatecommand=check, cursor="xterm")
        self.entry.pack(side="left", padx=2, ipady=2)
        # 回车＝确认并退出编辑；Esc＝放弃这次修改。原来只绑了 Return 提交、
        # 焦点留在框里不走，看着就像"一直卡在输入状态"。
        self.entry.bind("<Return>", self._on_return)
        self.entry.bind("<KP_Enter>", self._on_return)
        self.entry.bind("<Escape>", self._on_escape)
        self.entry.bind("<FocusOut>", self._commit)
        self.entry.bind("<Up>", lambda e: self._key_bump(e, self._step))
        self.entry.bind("<Down>", lambda e: self._key_bump(e, -self._step))
        self.entry.bind("<FocusIn>", self._select_all)

        Pill(self, "+", command=lambda: self._bump(self._step), kind="ghost", size=9,
             padx=7, pady=2, bg=bg).pack(side="left")

    # ---------- 取值 ----------
    def _clamp(self, value: Any) -> int:
        try:
            value = int(value)
        except (TypeError, ValueError):
            return self._lo
        return max(self._lo, min(self._hi, value))

    @staticmethod
    def _validate(text: str) -> bool:
        return text == "" or (text.isdigit() and len(text) <= 4)

    def _select_all(self, _e=None) -> None:
        # 点进来就全选：直接打 15 能一次换掉，不用先删掉旧的 45
        self.after_idle(lambda: (self.entry.select_range(0, "end"),
                                 self.entry.icursor("end")))

    def _key_bump(self, _e, delta: int) -> str:
        self._bump(delta)
        return "break"

    def _on_return(self, _e=None) -> str:
        self._commit()
        self.blur()
        return "break"

    def _on_escape(self, _e=None) -> str:
        """放弃这次修改：值退回上一个，顺带退出编辑。"""
        self.var.set(str(self._value))
        try:
            self.entry.selection_clear()
        except tk.TclError:
            pass
        self.blur()
        return "break"

    def blur(self) -> None:
        """把焦点还给窗口。之后 FocusOut 会再走一遍 _commit，值没变就是空转。"""
        try:
            self.winfo_toplevel().focus_set()
        except tk.TclError:
            pass

    def _bump(self, delta: int) -> None:
        target = self._value + delta
        # 当前值不在步长刻度上时（间隔手打成 1、步长却是 5），先对齐到最近刻度，
        # 免得点一下 + 变成 6、11、16 这种怪数
        if self._step > 1 and self._value % self._step:
            floor = self._value - self._value % self._step
            target = floor + (self._step if delta > 0 else 0)
            if target == self._value:
                target = self._value + delta
        value = self._clamp(target)
        if value == self._value:
            return                      # 到头了就什么都不做，别白刷一遍回调
        self._value = value
        self.var.set(str(value))
        self._emit(delta)

    def _commit(self, _e=None) -> None:
        text = self.var.get().strip()
        if text == "":
            self.var.set(str(self._value))       # 清空了没写，当没改
            return
        value = self._clamp(text)
        self.var.set(str(value))                 # 超范围的当场夹回来，让人看见
        if value == self._value:
            return
        delta, self._value = value - self._value, value
        self._emit(delta)

    def _emit(self, delta: int) -> None:
        if self._on_set is not None:
            self._on_set(self._value)
        elif self._command is not None:
            self._command(delta)

    # ---------- 对外 ----------
    def set(self, value: int) -> None:
        self._value = self._clamp(value)
        # 正在这个框里打字时别把人家打的字覆盖掉（刷新时会调到 set）
        try:
            editing = self.focus_get() is self.entry
        except tk.TclError:
            editing = False
        if not editing and self.var.get() != str(self._value):
            self.var.set(str(self._value))

    def set_range(self, lo: int, hi: int) -> None:
        self._lo, self._hi = int(lo), int(hi)
        self.set(self._value)

    def get(self) -> int:
        return self._value


# --------------------------------------------------------------------------
# 倒计时环（专注页）
# --------------------------------------------------------------------------
class TimerRing(tk.Canvas):
    """剩余时间做成"正在缩短的弧"：弧从满圈开始退，比涨上去更符合倒计时。

    和 Ring 分开写是因为它要每秒重画一次，只动弧和文字用不着整页重建；
    Ring 那边每次都是新数据、一天变不了几次。
    """

    def __init__(self, master: tk.Misc, size: int = 210, thickness: int = 15,
                 bg: Optional[str] = None) -> None:
        super().__init__(master, width=size, height=size,
                         bg=bg or master.cget("bg"), highlightthickness=0, bd=0)
        self._size, self._th = size, thickness
        self._left, self._total = 25 * 60, 25 * 60
        self._tone, self._label, self._running = "primary", "专注", False
        self._draw()

    def set(self, left: int, total: int, tone: str = "primary", label: str = "专注",
            running: bool = False) -> None:
        self._left = max(0, int(left))
        self._total = max(1, int(total))
        self._tone, self._label, self._running = tone, label, running
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        p = t.p
        s, th = self._size, self._th
        pad = th / 2 + 3
        box = (pad, pad, s - pad, s - pad)
        ratio = max(0.0, min(1.0, self._left / self._total))
        color = t.tone(self._tone)
        self.create_oval(*box, outline=p["line"], width=th)
        if ratio > 0:
            self.create_arc(*box, start=90, extent=-359.9 * ratio, style="arc",
                            outline=color, width=th)
            if ratio < 0.999:
                # 弧头加一个圆点，看得出"还在走"；满圈时不画，否则顶部会鼓起一块
                import math
                ang = math.radians(90 - 359.9 * ratio)
                r = (s - 2 * pad) / 2
                cx, cy = s / 2, s / 2
                self.create_oval(cx + math.cos(ang) * r - th * 0.62,
                                 cy - math.sin(ang) * r - th * 0.62,
                                 cx + math.cos(ang) * r + th * 0.62,
                                 cy - math.sin(ang) * r + th * 0.62,
                                 fill=color, outline=color)
        left = self._left
        self.create_text(s / 2, s / 2 - t.px(8),
                         text="{:02d}:{:02d}".format(left // 60, left % 60),
                         font=t.f(s * 0.085, "bold"), fill=p["text"])
        self.create_text(s / 2, s / 2 + t.px(26),
                         text=self._label + ("（进行中）" if self._running else ""),
                         font=t.f(9), fill=color if self._running else p["muted"])


# --------------------------------------------------------------------------
# 柱状图
# --------------------------------------------------------------------------
class BarChart(tk.Canvas):
    def __init__(self, master: tk.Misc, height: int = 132, bg: Optional[str] = None) -> None:
        super().__init__(master, height=height, bg=bg or master.cget("bg"),
                         highlightthickness=0, bd=0)
        self._data: List[Dict[str, Any]] = []
        self._goal = 8
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, data: Sequence[Dict[str, Any]], goal: int) -> None:
        self._data = list(data)
        self._goal = max(1, int(goal))
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        if not self._data:
            return
        p = t.p
        w = self.winfo_width() or 320
        h = self.winfo_height() or 132
        top, bottom = 16, h - 20
        n = len(self._data)
        slot = w / n
        bar_w = min(26, slot * 0.46)
        peak = max(self._goal, max(d["cups"] for d in self._data), 1)
        # 基线 + 目标线
        self.create_line(0, bottom + 1, w, bottom + 1, fill=p["line"])
        gy = bottom - (self._goal / peak) * (bottom - top)
        self.create_line(0, gy, w, gy, fill=p["line"], dash=(3, 4))
        for i, d in enumerate(self._data):
            cx = slot * (i + 0.5)
            x1, x2 = cx - bar_w / 2, cx + bar_w / 2
            bh = (d["cups"] / peak) * (bottom - top)
            fill = p["primary"] if d.get("is_today") else (
                p["mint"] if d.get("met") else p["primary_soft"])
            round_rect(self, x1, bottom - max(3, bh), x2, bottom,
                       min(5, bar_w / 2), fill)
            if d["cups"]:
                self.create_text(cx, bottom - max(3, bh) - t.px(8), text=str(d["cups"]),
                                 font=t.f(8, "bold"),
                                 fill=p["text"] if d.get("is_today") else p["muted"])
            self.create_text(cx, bottom + t.px(9), text=d["label"], font=t.f(8),
                             fill=p["primary"] if d.get("is_today") else p["faint"])


# --------------------------------------------------------------------------
# 热力图
# --------------------------------------------------------------------------
class Heatmap(tk.Canvas):
    def __init__(self, master: tk.Misc, cell: int = 13, gap: int = 4,
                 bg: Optional[str] = None) -> None:
        super().__init__(master, bg=bg or master.cget("bg"), highlightthickness=0, bd=0,
                         height=cell * 7 + gap * 6)
        self._cell, self._gap = cell, gap
        self._cols: List[List[Dict[str, Any]]] = []
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, cols: Sequence[Sequence[Dict[str, Any]]]) -> None:
        self._cols = [list(c) for c in cols]
        self.configure(width=len(self._cols) * (self._cell + self._gap))
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        if not self._cols:
            return
        p = t.p
        base = p["card_alt"] if not t.dark else p["card_alt"]
        shades = [base, p["primary_soft"], p["mint_soft"], p["mint"]]
        if t.dark:
            shades = [base, "#20344F", "#1E4B42", p["mint"]]
        for ci, col in enumerate(self._cols):
            for ri, cell in enumerate(col):
                x = ci * (self._cell + self._gap)
                y = ri * (self._cell + self._gap)
                if cell.get("future"):
                    fill, outline = "", p["line"]
                else:
                    fill, outline = shades[min(3, cell.get("level", 0))], ""
                round_rect(self, x, y, x + self._cell, y + self._cell,
                           self._cell * 0.28, fill or p["card"], outline, 1)


# --------------------------------------------------------------------------
# 开关
# --------------------------------------------------------------------------
class Toggle(tk.Canvas):
    def __init__(self, master: tk.Misc, value: bool = True,
                 command: Optional[Callable[[bool], None]] = None,
                 w: int = 44, h: int = 24, bg: Optional[str] = None) -> None:
        super().__init__(master, width=w, height=h, bg=bg or master.cget("bg"),
                         highlightthickness=0, bd=0, cursor="hand2")
        self._on = bool(value)
        self._command = command
        self._tw, self._th = w, h
        self.bind("<Button-1>", self._click)
        self._draw()

    def _click(self, _e=None) -> None:
        self._on = not self._on
        self._draw()
        if self._command:
            self._command(self._on)

    def set(self, value: bool) -> None:
        self._on = bool(value)
        self._draw()

    def get(self) -> bool:
        return self._on

    def _draw(self) -> None:
        self.delete("all")
        p = t.p
        w, h = self._tw, self._th
        round_rect(self, 0, 0, w, h, h / 2, p["primary"] if self._on else p["line"])
        r = h / 2 - 2
        cx = w - h / 2 if self._on else h / 2
        self.create_oval(cx - r, h / 2 - r, cx + r, h / 2 + r,
                         fill="#FFFFFF" if self._on else p["muted"], outline="")


# --------------------------------------------------------------------------
# 侧栏项
# --------------------------------------------------------------------------
class NavItem(tk.Canvas):
    def __init__(self, master: tk.Misc, icon: str, text: str,
                 command: Optional[Callable] = None, width: int = 188, height: int = 42,
                 bg: Optional[str] = None) -> None:
        super().__init__(master, width=width, height=height,
                         bg=bg or master.cget("bg"), highlightthickness=0, bd=0,
                         cursor="hand2")
        self._icon, self._text = icon, text
        self._command = command
        self._active = False
        self._hover = False
        self.bind("<Button-1>", lambda e: command and command())
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self._draw()

    def _enter(self, _e=None) -> None:
        self._hover = True
        self._draw()

    def _leave(self, _e=None) -> None:
        self._hover = False
        self._draw()

    def set_active(self, flag: bool) -> None:
        self._active = bool(flag)
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        p = t.p
        w, h = int(self.cget("width")), int(self.cget("height"))
        pad = max(4, int(round(h * 0.11)))
        if self._active:
            round_rect(self, pad, 2, w - pad, h - 2, int(round(h * 0.26)),
                       p["primary_soft"])
        elif self._hover:
            round_rect(self, pad, 2, w - pad, h - 2, int(round(h * 0.26)),
                       p["card_alt"])
        color = p["primary"] if self._active else p["muted"]
        size = t.px(h * 0.40)
        icon_x = int(round(h * 0.62))
        draw_icon(self, self._icon, icon_x, h / 2, size, color, 1.7)
        # h 已经按字号倍率放大过，字号要先除回去再交给 t.f()，否则会被放大两次
        font_size = h * 0.235 / max(0.5, t.ui)
        self.create_text(icon_x + size + t.px(6), h / 2, text=self._text, anchor="w",
                         font=t.f(font_size, "bold" if self._active else "normal"),
                         fill=color)


# --------------------------------------------------------------------------
# 统一提醒弹窗
# --------------------------------------------------------------------------
class Toast(tk.Toplevel):
    """喝水与日程共用同一个弹窗：多件事合并成一张卡，不做连环弹窗。"""

    WIDTH = 356          # 基准宽度，实际按字号倍率放大（见 __init__）

    def __init__(self, master: tk.Misc, events: List[Any], quote: str = "",
                 on_drink: Optional[Callable] = None, on_snooze: Optional[Callable] = None,
                 on_task: Optional[Callable] = None, on_close: Optional[Callable] = None,
                 notice: bool = False) -> None:
        super().__init__(master)
        self.events = events
        self._on_close = on_close
        # 字号变大后卡片要跟着变宽，否则正文挤成一条一条
        self.WIDTH = t.grow(self.WIDTH)
        self.overrideredirect(True)
        self.configure(bg=t.p["line"])
        try:
            self.attributes("-topmost", True)
            self.attributes("-alpha", 0.99)
        except Exception:
            pass

        body = tk.Frame(self, bg=t.p["card"])
        body.pack(fill="both", expand=True, padx=1, pady=1)
        # 撑住宽度，等布局按最终宽度算完再量高度，否则底部按钮会被压掉一截
        tk.Frame(body, bg=t.p["card"], width=self.WIDTH - 2, height=1).pack()

        head = tk.Frame(body, bg=t.p["card"])
        head.pack(fill="x", padx=t.px(16), pady=(t.px(13), 0))
        kind = events[0].kind if events else "water"
        accent = t.p["primary"] if kind == "water" else t.p["amber"]
        icon = tk.Canvas(head, width=t.px(30), height=t.px(30), bg=t.p["card"],
                         highlightthickness=0)
        icon.pack(side="left")
        round_rect(icon, 0, 0, t.px(30), t.px(30), t.px(15), t.p["primary_soft"] if kind == "water"
                   else t.p["amber_soft"])
        draw_icon(icon, "drop" if kind == "water" else "bell", t.px(15), t.px(15),
                  t.px(15), accent, 1.7)

        titles = "、".join(dict.fromkeys(e.title for e in events)) or "提醒"
        tk.Label(head, text=titles, bg=t.p["card"], fg=t.p["text"],
                 font=t.f(11.5, "bold"), anchor="w", justify="left",
                 wraplength=self.WIDTH - t.px(96)).pack(side="left", padx=(t.px(9), 0))

        close = tk.Canvas(head, width=t.px(22), height=t.px(22), bg=t.p["card"],
                          highlightthickness=0, cursor="hand2")
        close.pack(side="right")
        draw_icon(close, "close", t.px(11), t.px(11), t.px(9), t.p["faint"], 1.6)
        close.bind("<Button-1>", lambda e: self.close())

        for ev in events:
            line = tk.Frame(body, bg=t.p["card"])
            line.pack(fill="x", padx=t.px(16), pady=(t.px(7), 0))
            tk.Label(line, text="·", bg=t.p["card"], fg=t.p["faint"],
                     font=t.f(10)).pack(side="left", anchor="n")
            tk.Label(line, text=ev.body, bg=t.p["card"], fg=t.p["muted"], font=t.f(9.5),
                     anchor="w", justify="left", wraplength=self.WIDTH - t.px(60)
                     ).pack(side="left", fill="x", padx=(t.px(4), 0))

        if quote:
            box = tk.Frame(body, bg=t.p["card_alt"])
            box.pack(fill="x", padx=t.px(14), pady=(t.px(9), 0))
            tk.Label(box, text=quote, bg=t.p["card_alt"], fg=t.p["text"], font=t.f(9.5),
                     anchor="w", justify="left", wraplength=self.WIDTH - t.px(44),
                     padx=t.px(10), pady=t.px(8)).pack(fill="x")

        row = tk.Frame(body, bg=t.p["card"])
        row.pack(fill="x", padx=t.px(14), pady=(t.px(11), t.px(12)))
        has_task = any(e.kind == "task" for e in events)
        if notice:
            # 热键反馈这类"说完就完"的提示，不摆操作按钮，免得点错
            Pill(row, "知道了", command=lambda: self._act(on_close), kind="primary",
                 size=9.5, padx=14, pady=5, bg=t.p["card"]).pack(side="right")
        elif kind == "water":
            Pill(row, "喝了一杯", command=lambda: self._act(on_drink), kind="primary",
                 size=9.5, padx=10, pady=5, bg=t.p["card"]).pack(side="left")
            Pill(row, "稍后 10 分钟", command=lambda: self._act(on_snooze), kind="ghost",
                 size=9.5, padx=9, pady=5, bg=t.p["card"]).pack(side="left", padx=t.px(6))
        if has_task and not notice:
            Pill(row, "打开日程", command=lambda: self._act(on_task),
                 kind="primary" if kind != "water" else "ghost",
                 size=9.5, padx=10, pady=5, bg=t.p["card"]).pack(side="left")
        if not has_task and not notice:
            Pill(row, "知道了", command=lambda: self._act(on_close), kind="ghost",
                 size=9.5, padx=10, pady=5, bg=t.p["card"]).pack(side="right")

        # 内容高度要等窗口宽度定下来才准，量一次不够就再补一次，避免底部按钮被压掉
        w = self.WIDTH
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        h = body.winfo_reqheight() + 2
        for _ in range(3):
            self.geometry("{}x{}+{}+{}".format(w, h, sw - w - t.px(22), sh - h - t.px(60)))
            self.update_idletasks()
            need = body.winfo_reqheight() + 2
            if need <= h:
                break
            h = need
        self.geometry("{}x{}+{}+{}".format(w, h, sw - w - t.px(22), sh - h - t.px(60)))
        self._timer = self.after(30000, self.close)
        self.bind("<Enter>", lambda e: self.after_cancel(self._timer) if self._timer else None)
        self.lift()

    def _act(self, fn: Optional[Callable]) -> None:
        if fn:
            try:
                fn()
            except Exception:
                pass
        self.close()

    def close(self) -> None:
        if self._timer:
            try:
                self.after_cancel(self._timer)
            except Exception:
                pass
            self._timer = None
        if self._on_close:
            try:
                self._on_close()
            except Exception:
                pass
        try:
            self.destroy()
        except Exception:
            pass
