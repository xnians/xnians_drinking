# -*- coding: utf-8 -*-
"""page_base.py —— 页面骨架与常用小组件

四个页面长得像一家人靠的就是这里：同样的卡片边距、同样的标题层级、同样的空状态。
"""

from __future__ import annotations

import tkinter as tk
from typing import Optional

from .theme import t
from .widgets import Pill, ScrollFrame, image


class Card(tk.Frame):
    """白底 + 1px 描边的卡片。tkinter 没有圆角容器，靠描边和留白做出层次。

    highlightcolor 必须显式设成和 highlightbackground 一样的颜色：Tk 的规矩是
    "焦点落在容器内部的控件上时，容器的描边改用 highlightcolor 画"。默认值是
    SystemWindowFrame（#646464 的深灰），于是点一下卡片里的输入框，整张卡片
    就被框上一圈洗不掉的深色边——看着像黑色，也像选不掉的选中框。
    """

    def __init__(self, master: tk.Misc, pad: int = 16, bg: Optional[str] = None,
                 outer: Optional[str] = None) -> None:
        super().__init__(master, bg=bg or t.p["card"],
                         highlightbackground=t.p["line"],
                         highlightcolor=t.p["line"],
                         highlightthickness=1, bd=0, takefocus=0)
        if outer is not None:
            self.configure(bg=outer)
        self.body = tk.Frame(self, bg=bg or t.p["card"])
        self.body.pack(fill="both", expand=True, padx=pad, pady=pad)


def page_title(parent: tk.Misc, title: str, sub: str = "") -> tk.Frame:
    box = tk.Frame(parent, bg=t.p["bg"])
    tk.Label(box, text=title, bg=t.p["bg"], fg=t.p["text"], font=t.f(17, "bold"),
             anchor="w").pack(anchor="w")
    if sub:
        tk.Label(box, text=sub, bg=t.p["bg"], fg=t.p["muted"], font=t.f(9.5),
                 anchor="w").pack(anchor="w", pady=(3, 0))
    return box


def card_title(parent: tk.Misc, text: str, note: str = "") -> tk.Frame:
    row = tk.Frame(parent, bg=parent.cget("bg"))
    tk.Label(row, text=text, bg=row.cget("bg"), fg=t.p["text"], font=t.f(11, "bold"),
             anchor="w").pack(side="left")
    if note:
        tk.Label(row, text=note, bg=row.cget("bg"), fg=t.p["muted"], font=t.f(9),
                 anchor="w").pack(side="left", padx=(8, 0))
    return row


def sep(parent: tk.Misc, pady: int = 0) -> tk.Frame:
    line = tk.Frame(parent, bg=t.p["line"], height=1)
    line.pack(fill="x", pady=pady)
    return line


def chip(parent: tk.Misc, text: str, tone: str = "primary", bg: Optional[str] = None) -> tk.Canvas:
    """小标签：达标 / 还差 2 杯 这类状态。"""
    from .widgets import round_rect
    from tkinter import font as tkfont
    f = tkfont.Font(font=t.f(8.5, "bold"))
    w, h = f.measure(text) + 16, f.metrics("linespace") + 6
    cv = tk.Canvas(parent, width=w, height=h, bg=bg or parent.cget("bg"),
                   highlightthickness=0, bd=0)
    round_rect(cv, 0, 0, w, h, h / 2, t.tone_soft(tone))
    cv.create_text(w / 2, h / 2, text=text, font=t.f(8.5, "bold"), fill=t.tone(tone))
    return cv


def stat(parent: tk.Misc, value: str, label: str, tone: str = "primary") -> tk.Frame:
    box = tk.Frame(parent, bg=parent.cget("bg"))
    tk.Label(box, text=value, bg=box.cget("bg"), fg=t.tone(tone), font=t.f(19, "bold"),
             anchor="w").pack(anchor="w")
    tk.Label(box, text=label, bg=box.cget("bg"), fg=t.p["muted"], font=t.f(8.5),
             anchor="w").pack(anchor="w", pady=(1, 0))
    return box


def empty_state(parent: tk.Misc, art: str, title: str, note: str = "",
                action: Optional[tuple] = None) -> tk.Frame:
    """空状态。上下各留一个可伸展的空白，卡片被拉高时内容居中而不是吊在顶上。"""
    box = tk.Frame(parent, bg=parent.cget("bg"))
    bg = box.cget("bg")
    tk.Frame(box, bg=bg, height=1).pack(fill="both", expand=True)
    inner = tk.Frame(box, bg=bg)
    inner.pack()
    img = image("hero/" + art + ".png", 84)
    if img:
        tk.Label(inner, image=img, bg=bg).pack(pady=(4, 6))
    tk.Label(inner, text=title, bg=bg, fg=t.p["text"], font=t.f(10, "bold")).pack()
    if note:
        tk.Label(inner, text=note, bg=bg, fg=t.p["muted"], font=t.f(9),
                 wraplength=t.grow(280), justify="center").pack(pady=(3, 0))
    if action:
        text, cmd = action
        Pill(inner, text, command=cmd, kind="soft", size=9, padx=12, pady=5,
             bg=bg).pack(pady=(9, 2))
    tk.Frame(box, bg=bg, height=1).pack(fill="both", expand=True)
    return box


class BasePage(tk.Frame):
    """所有页面的父类：一个可滚动容器 + build()/refresh() 两个钩子。"""

    title = ""
    subtitle = ""

    def __init__(self, app, master: tk.Misc) -> None:
        super().__init__(master, bg=t.p["bg"])
        self.app = app
        self.store = app.store
        self.scroll = ScrollFrame(self)
        self.scroll.pack(fill="both", expand=True)
        self.body = self.scroll.body
        self.build()
        self.scroll.refit()

    # 子类实现
    def build(self) -> None:          # 首次搭建
        pass

    def refresh(self) -> None:        # 数据变了重画
        pass

    def rebuild(self) -> None:
        for child in self.body.winfo_children():
            child.destroy()
        self.build()
        # 页面内容重建后重新量一次高度：body 高度被锁在视口高时，内容变多不会
        # 触发 <Configure>，不补这一下滚动区就会停在旧高度上。
        self.scroll.refit()

    # 常用组合
    def section(self, parent: tk.Misc, title: str, sub: str = "") -> tk.Frame:
        box = tk.Frame(parent, bg=t.p["bg"])
        page_title(box, title, sub).pack(fill="x")
        return box
