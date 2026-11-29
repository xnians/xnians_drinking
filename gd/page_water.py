# -*- coding: utf-8 -*-
"""page_water.py —— 喝水打卡与统计

把原来"喝水提醒"和"打卡陪伴"两页的重叠部分合成一页：
杯数只有一个来源，人设只影响话术，不再各记一套数。
"""

from __future__ import annotations

import threading
import tkinter as tk
from datetime import datetime
from typing import Any, Dict

from . import ai, content, parser, quotes, water
from .page_base import BasePage, Card, card_title, chip
from .theme import t
from .widgets import BarChart, Heatmap, Pill, Ring, Stepper, image, round_rect


class WaterPage(BasePage):
    title = "喝水"
    subtitle = "一条记录一杯，白水和饮料都算，糖分单独统计"

    def build(self) -> None:
        wrap = tk.Frame(self.body, bg=t.p["bg"])
        wrap.pack(fill="both", expand=True, padx=2, pady=(2, 18))

        w = self.store.water
        goal = max(1, int(w.get("goal", 8)))
        head = tk.Frame(wrap, bg=t.p["bg"])
        head.pack(fill="x")
        # 标题自己搭而不是用 page_title()：改目标时只换副标题这一行字，不重建页面
        title_box = tk.Frame(head, bg=t.p["bg"])
        title_box.pack(side="left")
        tk.Label(title_box, text="喝水打卡", bg=t.p["bg"], fg=t.p["text"],
                 font=t.f(17, "bold"), anchor="w").pack(anchor="w")
        self.lb_sub = tk.Label(title_box, text=self._sub_text(goal), bg=t.p["bg"],
                               fg=t.p["muted"], font=t.f(9.5), anchor="w")
        self.lb_sub.pack(anchor="w", pady=(3, 0))
        Pill(head, "撤销上一杯", command=self.app.undo_cup, kind="ghost", size=9,
             padx=12, pady=6, bg=t.p["bg"]).pack(side="right")

        self._punch(wrap)
        self._sugar(wrap)
        self._chart(wrap)
        self._heat(wrap)
        self._companion(wrap)

    # ------------------------------------------------------------------
    def _punch(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=18)
        card.pack(fill="x", pady=(14, 0))
        body = card.body
        w = self.store.water
        key = water.today_key()
        done = water.cups(w, key)
        goal = max(1, int(w.get("goal", 8)))

        top = tk.Frame(body, bg=t.p["card"])
        top.pack(fill="x")

        left = tk.Frame(top, bg=t.p["card"])
        left.pack(side="left")
        ring = Ring(left, size=t.grow(158), thickness=t.grow(13), bg=t.p["card"])
        ring.pack()
        ring.set(done, goal)
        self.ring = ring

        info = tk.Frame(top, bg=t.p["card"])
        info.pack(side="left", fill="both", expand=True, padx=(22, 0), pady=(4, 0))
        # 这几行字都留引用：刷新时只改文字，不再整页重建
        self.lb_cups = tk.Label(info, text="今天喝了 {} 杯".format(done), bg=t.p["card"],
                                fg=t.p["text"], font=t.f(16, "bold"), anchor="w")
        self.lb_cups.pack(anchor="w")
        self.lb_ml = tk.Label(
            info, text="约 {} ml · 糖 {:.0f} g".format(water.ml(w, key), water.sugar(w, key)),
            bg=t.p["card"], fg=t.p["muted"], font=t.f(9.5), anchor="w")
        self.lb_ml.pack(anchor="w", pady=(3, 0))

        # 打卡反馈单独放一个盒子：有话说才 pack 那行字，位置不会跑到按钮下面
        self._flash_box = tk.Frame(info, bg=t.p["card"])
        self._flash_box.pack(anchor="w")
        self.lb_flash = tk.Label(self._flash_box, text="", bg=t.p["card"], fg=t.p["mint"],
                                 font=t.f(9.5), anchor="w", justify="left",
                                 wraplength=t.grow(430))
        if self.app.flash:
            self.lb_flash.configure(text=self.app.flash)
            self.lb_flash.pack(anchor="w", pady=(7, 0))

        btns = tk.Frame(info, bg=t.p["card"])
        btns.pack(anchor="w", pady=(12, 0))
        Pill(btns, "一杯水", command=lambda: self.app.add_cup("water"), kind="primary",
             size=10, padx=16, pady=8, icon="cup", bg=t.p["card"]).pack(side="left")
        Pill(btns, "饮料 / 咖啡", command=self._ask_drink, kind="soft", size=10,
             padx=14, pady=8, bg=t.p["card"]).pack(side="left", padx=(9, 0))

        goal_row = tk.Frame(info, bg=t.p["card"])
        goal_row.pack(anchor="w", pady=(13, 0))
        tk.Label(goal_row, text="每日目标", bg=t.p["card"], fg=t.p["muted"],
                 font=t.f(9)).pack(side="left", padx=(0, 8))
        # 数字可以直接打字改；两颗按钮留作微调
        self.sp_goal = Stepper(goal_row, goal, water.GOAL_MIN, water.GOAL_MAX,
                               step=1, on_set=self._apply_goal)
        self.sp_goal.pack(side="left")
        tk.Label(goal_row, text="杯", bg=t.p["card"], fg=t.p["faint"],
                 font=t.f(8.5)).pack(side="left", padx=(5, 0))

        # 今日时间线
        line = tk.Frame(body, bg=t.p["card"])
        line.pack(fill="x", pady=(16, 0))
        tk.Label(line, text="今天的记录", bg=t.p["card"], fg=t.p["muted"], font=t.f(8.5),
                 anchor="w").pack(anchor="w")
        self._log_box = tk.Frame(line, bg=t.p["card"])
        self._log_box.pack(fill="x", pady=(4, 0))
        self._sync_log()

    @staticmethod
    def _sub_text(goal: int) -> str:
        return "目标 {} 杯 · 每杯约 {} ml".format(goal, water.ML_PER_CUP)

    # ------------------------------------------------------------------
    # 原地刷新：refresh() 只改文字和图形，不销毁控件
    # ------------------------------------------------------------------
    def _sync_punch(self) -> None:
        w = self.store.water
        key = water.today_key()
        try:
            self.lb_cups.configure(text="今天喝了 {} 杯".format(water.cups(w, key)))
            self.lb_ml.configure(text="约 {} ml · 糖 {:.0f} g".format(
                water.ml(w, key), water.sugar(w, key)))
            flash = self.app.flash or ""
            if flash:
                self.lb_flash.configure(text=flash)
                if not self.lb_flash.winfo_ismapped():
                    self.lb_flash.pack(anchor="w", pady=(7, 0))
            elif self.lb_flash.winfo_ismapped():
                self.lb_flash.pack_forget()
            self.sp_goal.set(max(1, int(w.get("goal", 8))))
        except (tk.TclError, KeyError):
            pass

    def _sync_log(self) -> None:
        """「今天的记录」这一排 chip 是会被增删的，重建它；页面上别的都不动。"""
        box = self._log_box
        for child in box.winfo_children():
            child.destroy()
        entries = water.entries(self.store.water, water.today_key())
        if not entries:
            tk.Label(box, text="还没有记录，点「一杯水」开始", bg=t.p["card"],
                     fg=t.p["faint"], font=t.f(9), anchor="w").pack(anchor="w", pady=(1, 0))
            return
        row = tk.Frame(box, bg=t.p["card"])
        row.pack(fill="x")
        for i, item in enumerate(entries):
            if i and i % 8 == 0:
                row = tk.Frame(box, bg=t.p["card"])
                row.pack(fill="x", pady=(5, 0))
            sugar = float(item.get("sugar") or 0)
            label = str(item.get("t") or "")
            if sugar > 0:
                label += " · {:.0f}g".format(sugar)
            chip(row, label, "warn" if sugar > 0 else "primary",
                 bg=t.p["card"]).pack(side="left", padx=(0, 5))

    def _apply_goal(self, value: int) -> None:
        """改目标：只动跟目标有关的几处，整页不重建。"""
        value = max(water.GOAL_MIN, min(water.GOAL_MAX, int(value)))
        self.store.water["goal"] = value
        self.app.save()
        self._sync_goal()

    def _sync_goal(self) -> None:
        w = self.store.water
        key = water.today_key()
        goal = max(1, int(w.get("goal", 8)))
        try:
            self.lb_sub.configure(text=self._sub_text(goal))
            self.sp_goal.set(goal)
            self.ring.set(water.cups(w, key), goal)
            data = water.week_trend(w)
            self.chart.set(data, goal)
            self._stat_vals["total"].configure(text=str(sum(d["cups"] for d in data)))
            self._stat_vals["met"].configure(text=str(sum(1 for d in data if d["met"])))
            streak = str(water.streak(w, goal))
            self._stat_vals["streak"].configure(text=streak)
            self.lb_streak.configure(text=self._streak_text(streak))
        except (tk.TclError, KeyError):
            pass                    # 页面正在被销毁时它会抛 TclError，不用管

    def _streak_text(self, streak: str) -> str:
        role = self.store.companion.get("role", "shuijing")
        return "{} · 已连续 {} 天".format(content.role_name(role), streak)

    def _ask_drink(self) -> None:
        from .page_today import DrinkDialog
        dlg = DrinkDialog(self, t)
        self.wait_window(dlg)
        if dlg.result:
            sugar, name, ml = dlg.result
            self.app.add_cup("drink", sugar, name, ml)

    # ------------------------------------------------------------------
    def _sugar(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=16)
        card.pack(fill="x", pady=(12, 0))
        body = card.body
        w = self.store.water
        key = water.today_key()
        total = water.sugar(w, key)
        limit = float(w.get("sugar_limit", 25.0))
        verdict = water.sugar_verdict(total, limit)
        self._sugar_state = (total, limit, verdict["tone"])

        top = tk.Frame(body, bg=t.p["card"])
        top.pack(fill="x")
        # 标题、上限说明、结论文案都留引用，刷新时改字不重建
        tk.Label(top, text="添加糖", bg=t.p["card"], fg=t.p["text"],
                 font=t.f(11, "bold"), anchor="w").pack(side="left")
        self.lb_sugar_note = tk.Label(top, text="上限 {:.0f} g/天".format(limit),
                                      bg=t.p["card"], fg=t.p["muted"], font=t.f(9),
                                      anchor="w")
        self.lb_sugar_note.pack(side="left", padx=(8, 0))
        self._sugar_chip_box = tk.Frame(top, bg=t.p["card"])
        self._sugar_chip_box.pack(side="right")

        self.bar_sugar = tk.Canvas(body, height=10, bg=t.p["card"], highlightthickness=0, bd=0)
        self.bar_sugar.pack(fill="x", pady=(10, 0))
        self.bar_sugar.bind("<Configure>", lambda e: self._redraw_sugar())

        self.lb_sugar_text = tk.Label(body, text="", bg=t.p["card"], fg=t.p["muted"],
                                      font=t.f(9), anchor="w")
        self.lb_sugar_text.pack(fill="x", pady=(9, 0))
        self._sync_sugar()

    def _sync_sugar(self) -> None:
        w = self.store.water
        key = water.today_key()
        total = water.sugar(w, key)
        limit = float(w.get("sugar_limit", 25.0))
        verdict = water.sugar_verdict(total, limit)
        self._sugar_state = (total, limit, verdict["tone"])
        try:
            self.lb_sugar_note.configure(text="上限 {:.0f} g/天".format(limit))
            self.lb_sugar_text.configure(text=verdict["text"])
            for child in self._sugar_chip_box.winfo_children():
                child.destroy()
            chip(self._sugar_chip_box, verdict["tag"], verdict["tone"],
                 bg=t.p["card"]).pack(side="right")
            self._redraw_sugar()
        except (tk.TclError, KeyError):
            pass

    def _redraw_sugar(self) -> None:
        total, limit, tone = getattr(self, "_sugar_state", (0.0, 25.0, "primary"))
        self._draw_sugar(self.bar_sugar, total, limit, tone)

    @staticmethod
    def _draw_sugar(cv: tk.Canvas, total: float, limit: float, tone: str) -> None:
        cv.delete("all")
        w = cv.winfo_width() or 300
        h = 10
        round_rect(cv, 0, 0, w, h, h / 2, t.p["line"])
        ratio = min(1.0, total / limit) if limit else 0
        if ratio > 0:
            round_rect(cv, 0, 0, max(h, w * ratio), h, h / 2, t.tone(tone))

    # ------------------------------------------------------------------
    def _chart(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=16)
        card.pack(fill="x", pady=(12, 0))
        body = card.body
        w = self.store.water
        goal = max(1, int(w.get("goal", 8)))
        card_title(body, "最近七天", "柱高 = 杯数，灰线 = 目标").pack(fill="x")
        chart = BarChart(body, height=t.grow(132), bg=t.p["card"])
        chart.pack(fill="x", pady=(6, 0))
        data = water.week_trend(w)
        chart.set(data, goal)
        self.chart = chart

        stats = tk.Frame(body, bg=t.p["card"])
        stats.pack(fill="x", pady=(6, 0))
        # 三个数字各留一个引用：改目标时只换文字，不重画这排统计
        self._stat_vals: Dict[str, tk.Label] = {}
        for key, label, tone in (("total", "本周杯数", "primary"),
                                 ("met", "达标天数", "mint"),
                                 ("streak", "连续达标", "mint")):
            cell = tk.Frame(stats, bg=t.p["card"])
            cell.pack(side="left", expand=True, fill="x")
            lb = tk.Label(cell, text="0", bg=t.p["card"], fg=t.tone(tone),
                          font=t.f(19, "bold"), anchor="w")
            lb.pack(anchor="w")
            tk.Label(cell, text=label, bg=t.p["card"], fg=t.p["muted"], font=t.f(8.5),
                     anchor="w").pack(anchor="w", pady=(1, 0))
            self._stat_vals[key] = lb
        self._stat_vals["total"].configure(text=str(sum(d["cups"] for d in data)))
        self._stat_vals["met"].configure(text=str(sum(1 for d in data if d["met"])))
        self._stat_vals["streak"].configure(text=str(water.streak(w, goal)))

    # ------------------------------------------------------------------
    def _heat(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=16)
        card.pack(fill="x", pady=(12, 0))
        body = card.body
        card_title(body, "近三个月", "每格一天，颜色越深喝得越够").pack(fill="x")
        hm = Heatmap(body, cell=13, gap=4, bg=t.p["card"])
        hm.pack(anchor="w", pady=(10, 0))
        hm.set(water.heatmap(self.store.water, 13))
        self.hm = hm

        legend = tk.Frame(body, bg=t.p["card"])
        legend.pack(anchor="w", pady=(8, 0))
        tk.Label(legend, text="少", bg=t.p["card"], fg=t.p["faint"], font=t.f(8)
                 ).pack(side="left")
        shades = ([t.p["card_alt"], t.p["primary_soft"], t.p["mint_soft"], t.p["mint"]]
                  if not t.dark else [t.p["card_alt"], "#20344F", "#1E4B42", t.p["mint"]])
        for color in shades:
            cv = tk.Canvas(legend, width=11, height=11, bg=t.p["card"],
                           highlightthickness=0, bd=0)
            cv.pack(side="left", padx=2)
            round_rect(cv, 0, 0, 11, 11, 3, color)
        tk.Label(legend, text="多", bg=t.p["card"], fg=t.p["faint"], font=t.f(8)
                 ).pack(side="left", padx=(2, 0))

    # ------------------------------------------------------------------
    def _companion(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=16)
        card.pack(fill="x", pady=(12, 0))
        body = card.body
        role = self.store.companion.get("role", "shuijing")
        goal = max(1, int(self.store.water.get("goal", 8)))
        streak = water.streak(self.store.water, goal)

        top = tk.Frame(body, bg=t.p["card"])
        top.pack(fill="x")
        card_title(top, "打卡陪伴", "三个人设换着来，话术全部来自文案库"
                   ).pack(side="left")
        Pill(top, "换一句", command=self._next_line, kind="ghost", size=8.8,
             padx=10, pady=4, bg=t.p["card"]).pack(side="right")
        self.btn_ai = Pill(top, "AI 写一句", command=self._ai_line, kind="soft",
                           size=8.8, padx=10, pady=4, bg=t.p["card"])
        self.btn_ai.pack(side="right", padx=(0, 6))

        roles = tk.Frame(body, bg=t.p["card"])
        roles.pack(fill="x", pady=(10, 0))
        self._role_widgets: Dict[str, list] = {}
        for key, info in quotes.ROLES.items():
            self._role_card(roles, key, info, key == role)

        line = tk.Frame(body, bg=t.p["card_alt"])
        line.pack(fill="x", pady=(12, 0))
        avatar = image("role/{}.png".format(role), 38)
        self._avatar_img = avatar          # 留住引用，否则图会被回收成空白
        self.lb_avatar = tk.Label(line, bg=t.p["card_alt"])
        if avatar:
            self.lb_avatar.configure(image=avatar)
        # 位置固定在图这一侧：换人设时只换图，不能重排，否则会跑到文字后面
        self.lb_avatar.pack(side="left", padx=(10, 8), pady=8)
        textbox = tk.Frame(line, bg=t.p["card_alt"])
        textbox.pack(side="left", fill="x", expand=True, pady=8, padx=(0, 10))
        self.lb_streak = tk.Label(textbox, text=self._streak_text(str(streak)),
                                  bg=t.p["card_alt"], fg=t.p["muted"], font=t.f(8.5),
                                  anchor="w")
        self.lb_streak.pack(anchor="w")
        self.lb_quote = tk.Label(
            textbox,
            text=content.clean(self.store.companion.get("last_line") or "")
            or content.pick(role, content.scene_for(self.store.tasks)),
            bg=t.p["card_alt"], fg=t.p["text"], font=t.f(9.5), anchor="w", justify="left",
            wraplength=t.grow(560))
        self.lb_quote.pack(anchor="w", pady=(2, 0))

    def _role_card(self, parent: tk.Misc, key: str, info: dict, active: bool) -> None:
        box = tk.Frame(parent, bg=t.p["card_alt"], highlightthickness=1, cursor="hand2",
                       highlightbackground=t.p["line"], highlightcolor=t.p["line"])
        box.pack(side="left", padx=(0, 9))
        avatar = image("role/{}.png".format(key), 46)
        if avatar:
            tk.Label(box, image=avatar, bg=t.p["card_alt"]).pack(side="left", padx=(9, 7),
                                                                 pady=8)
        txt = tk.Frame(box, bg=t.p["card_alt"])
        txt.pack(side="left", padx=(0, 12), pady=8)
        tk.Label(txt, text=info["name"], bg=t.p["card_alt"], fg=t.p["text"],
                 font=t.f(9.5, "bold"), anchor="w").pack(anchor="w")
        tk.Label(txt, text=info["tag"], bg=t.p["card_alt"], fg=t.p["muted"],
                 font=t.f(8), anchor="w").pack(anchor="w")
        # 换人设时只改这几块的颜色，不重建卡片
        self._role_widgets[key] = [box, txt, *txt.winfo_children()]
        for widget in (box, txt, *txt.winfo_children()):
            widget.bind("<Button-1>", lambda e, k=key: self.app.set_role(k))
        self._paint_role(key, active)

    def _paint_role(self, key: str, active: bool) -> None:
        widgets = self._role_widgets.get(key) or []
        if not widgets:
            return
        bg = t.p["primary_soft"] if active else t.p["card_alt"]
        edge = t.p["primary"] if active else t.p["line"]
        try:
            for widget in widgets:
                widget.configure(bg=bg)
            widgets[0].configure(highlightbackground=edge, highlightcolor=edge)
        except tk.TclError:
            pass

    def _sync_companion(self) -> None:
        role = self.store.companion.get("role", "shuijing")
        goal = max(1, int(self.store.water.get("goal", 8)))
        streak = str(water.streak(self.store.water, goal))
        try:
            self.lb_streak.configure(text=self._streak_text(streak))
            for key in (self._role_widgets or {}):
                self._paint_role(key, key == role)
            avatar = image("role/{}.png".format(role), 38)
            if avatar:
                self._avatar_img = avatar
                self.lb_avatar.configure(image=avatar)
        except (tk.TclError, KeyError):
            pass
        self._show_line()

    def _next_line(self) -> None:
        self.store.companion["last_line"] = self.app.say()
        self.app.save()
        self._show_line()

    def _show_line(self) -> None:
        """换一句只换这句话，不整页重建——否则每点一下都像刷新了一次。"""
        line = content.clean(self.store.companion.get("last_line") or "")
        if not line:
            role = self.store.companion.get("role", "shuijing")
            line = content.pick(role, content.scene_for(self.store.tasks))
        try:
            self.lb_quote.configure(text=line)
        except tk.TclError:
            pass

    # ------------------------------------------------------------------
    def _ai_line(self) -> None:
        """让模型按当前人设、结合今天的真实数据写一句。没有配 Key 就引导去设置。"""
        from tkinter import messagebox

        cfg = dict(self.store.ai)
        if not ai.ready(cfg):
            if messagebox.askyesno("还没有配 AI 接口",
                                   "AI 写一句需要接口地址、模型名和 API Key。\n"
                                   "现在去「设置 · AI 接口」填一下？", parent=self):
                self.app.goto("settings")
            return

        role = self.store.companion.get("role", "shuijing")
        w = self.store.water
        key = water.today_key()
        self.btn_ai.set_text("生成中…")
        self.btn_ai.set_enabled(False)
        box: Dict[str, Any] = {}
        args = (cfg, role, water.cups(w, key), max(1, int(w.get("goal", 8))),
                water.sugar(w, key), float(w.get("sugar_limit", 25)),
                content.scene_label(content.scene_for(self.store.tasks)))

        def work() -> None:
            try:
                box["line"] = ai.encourage(*args)
            except parser.ParseError as exc:
                box["error"] = str(exc)
            except Exception as exc:
                box["error"] = "{}: {}".format(type(exc).__name__, exc)

        def poll() -> None:
            if not box:
                self.after(250, poll)
                return
            if box.get("error"):
                self.btn_ai.set_text("AI 写一句")
                self.btn_ai.set_enabled(True)
                messagebox.showerror("生成失败", box["error"], parent=self)
                return
            self.store.companion["last_line"] = box["line"]
            self.app.save()
            self.btn_ai.set_text("AI 写一句")
            self.btn_ai.set_enabled(True)
            self._show_line()

        threading.Thread(target=work, daemon=True).start()
        self.after(250, poll)

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        """原地更新，不再 rebuild()。

        以前这里是 `self.rebuild()`：每弹一次提醒、每记一杯水，整页控件全部销毁重建。
        代价有两个——正在打字的「每日目标」步进器被销毁，焦点丢给一个已经不存在的
        控件，人就卡在"输入状态"里退不出来；界面也会原地闪一下。现在只改动数字、
        图形和那排 chip，输入框一直是同一个对象。
        """
        self._sync_punch()
        self._sync_log()
        self._sync_sugar()
        self._sync_goal()
        try:
            self.hm.set(water.heatmap(self.store.water, 13))
        except tk.TclError:
            pass
        self._sync_companion()
