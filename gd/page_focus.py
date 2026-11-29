# -*- coding: utf-8 -*-
"""page_focus.py —— 专注（番茄钟）

页面只负责显示，计时状态在 App.focus 上（见 focus.py 开头说明为什么）。
主循环每秒调一次 on_tick()，只重画环和按钮，不重建整页——每秒重建一次
界面会闪，而且焦点会丢。

一个刻意的联动：专注进行中，喝水提醒不会弹（见 App._tick），攒到这一轮
结束再一起说。番茄钟最怕的就是切出去回消息，水也该等一等。
"""

from __future__ import annotations

import tkinter as tk
from datetime import date, datetime, timedelta
from typing import Any, Dict, List

from . import focus, rules
from .page_base import BasePage, Card, card_title, page_title, stat
from .theme import t
from .widgets import BarChart, Pill, Stepper, TimerRing


class FocusPage(BasePage):
    title = "专注"
    subtitle = "番茄钟；专注期间喝水提醒会攒着，结束一起补"

    def build(self) -> None:
        wrap = tk.Frame(self.body, bg=t.p["bg"])
        wrap.pack(fill="both", expand=True, padx=2, pady=(2, 18))

        head = tk.Frame(wrap, bg=t.p["bg"])
        head.pack(fill="x")
        st = self.app.focus
        page_title(head, "专注", "{} · 结束后自动记一轮，并切到休息".format(
            "专注期间免打扰" if st.get("running") else "准备好了就开始")).pack(side="left")

        self._timer(wrap)
        self._today(wrap)
        self._week(wrap)

    # ------------------------------------------------------------------ 计时
    def _timer(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=20)
        card.pack(fill="x", pady=(14, 0))
        body = card.body
        st = self.app.focus

        top = tk.Frame(body, bg=t.p["card"])
        top.pack(fill="x")
        left = tk.Frame(top, bg=t.p["card"])
        left.pack(side="left")
        self.ring = TimerRing(left, size=t.grow(206), thickness=t.grow(14), bg=t.p["card"])
        self.ring.pack()
        self.ring.set(st["left"], st["total"], focus.MODE_TONE.get(st["mode"], "primary"),
                      focus.MODE_TEXT.get(st["mode"], "专注"), bool(st["running"]))

        right = tk.Frame(top, bg=t.p["card"])
        right.pack(side="left", fill="both", expand=True, padx=(28, 0))

        tk.Label(right, text="模式", bg=t.p["card"], fg=t.p["muted"], font=t.f(8.8),
                 anchor="w").pack(anchor="w")
        modes = tk.Frame(right, bg=t.p["card"])
        modes.pack(fill="x", pady=(5, 0))
        self._mode_pills: Dict[str, Pill] = {}
        for key, label, _mins, _tone in focus.MODES:
            pill = Pill(modes, "{} {}′".format(label, focus.minutes(self.store, key)),
                        command=lambda k=key: self._switch(k),
                        kind="primary" if key == st["mode"] else "ghost",
                        size=9, padx=12, pady=5, bg=t.p["card"])
            pill.pack(side="left", padx=(0, 6))
            self._mode_pills[key] = pill

        tk.Label(right, text="这一轮做什么", bg=t.p["card"], fg=t.p["muted"], font=t.f(8.8),
                 anchor="w").pack(anchor="w", pady=(14, 0))
        tasks = tk.Frame(right, bg=t.p["card"])
        tasks.pack(fill="x", pady=(5, 0))
        self._task_pills: List[tuple] = []
        pending = [it for it in self.store.tasks
                   if it.get("status") == rules.STATUS_PENDING][:3]
        if not pending:
            tk.Label(tasks, text="日程表里还没有待办，先去「日程」加一条", bg=t.p["card"],
                     fg=t.p["faint"], font=t.f(8.6), anchor="w").pack(anchor="w")
        else:
            for item in pending:
                chosen = st.get("task_id") == item.get("id")
                text = str(item.get("title") or "")
                pill = Pill(tasks, text[:12] + ("…" if len(text) > 12 else ""),
                            command=lambda k=item.get("id"): self._pick_task(k),
                            kind="soft" if chosen else "ghost",
                            size=8.6, padx=10, pady=4, bg=t.p["card"])
                pill.pack(side="left", padx=(0, 6))
                self._task_pills.append((item.get("id"), pill))
            if st.get("task_id"):
                Pill(tasks, "不关联", command=lambda: self._pick_task(""), kind="ghost",
                     size=8.4, padx=8, pady=4, bg=t.p["card"]).pack(side="left")

        row = tk.Frame(right, bg=t.p["card"])
        row.pack(fill="x", pady=(18, 0))
        self.btn = Pill(row, self._btn_text(), command=self._toggle,
                        kind="primary" if not st["running"] else "soft",
                        size=11, padx=20, pady=8, width=t.px(126), bg=t.p["card"])
        self.btn.pack(side="left")
        Pill(row, "重置", command=self._reset, kind="ghost", size=9.5, padx=12, pady=7,
             bg=t.p["card"]).pack(side="left", padx=(8, 0))
        self.lb_state = tk.Label(right, text=self._state_text(), bg=t.p["card"],
                                 fg=t.p["faint"], font=t.f(8.4), anchor="w")
        self.lb_state.pack(anchor="w", pady=(8, 0))

        tk.Label(body, text="专注 25 分钟 → 短休 5 分钟，每 4 轮换成 15 分钟长休。"
                            "这几分钟里喝水提醒先攒着，结束会一起提示",
                 bg=t.p["card"], fg=t.p["faint"], font=t.f(8.3), anchor="w", justify="left",
                 wraplength=t.grow(760)).pack(fill="x", pady=(12, 0))

    def _btn_text(self) -> str:
        st = self.app.focus
        if st["running"]:
            return "暂停"
        return "继续" if st["left"] < st["total"] else "开始"

    def _state_text(self) -> str:
        st = self.app.focus
        task = st.get("task") or ""
        if st["running"]:
            return "正在专注 · {} 结束后自动记账{}".format(
                focus.clock_text(st), "· {}".format(task) if task else "")
        if st["left"] < st["total"]:
            return "已暂停 · 还剩 {}".format(focus.clock_text(st))
        return "全程 {} 分钟，中途可以暂停".format(st["total"] // 60)

    # ---- 交互 ----
    def _toggle(self) -> None:
        st = self.app.focus
        if st["running"]:
            focus.pause(st)
        else:
            focus.start(st)
        self.on_tick()

    def _reset(self) -> None:
        focus.reset(self.app.focus, self.store)
        self.on_tick()

    def _switch(self, mode: str) -> None:
        st = self.app.focus
        focus.switch(st, self.store, mode)
        for key, pill in self._mode_pills.items():
            pill.set_kind("primary" if key == mode else "ghost")
        self.on_tick()

    def _pick_task(self, task_id: str) -> None:
        st = self.app.focus
        if task_id and task_id == st.get("task_id"):
            task_id = ""
        st["task_id"] = task_id or ""
        item = next((it for it in self.store.tasks if it.get("id") == task_id), None)
        st["task"] = str(item.get("title") or "") if item else ""
        self.store.save()
        self.rebuild()          # 只有换任务才重建：要让选中态换到另一颗 pill 上

    # ---- 每秒调用 ----
    def on_tick(self) -> None:
        try:
            st = self.app.focus
            self.ring.set(st["left"], st["total"],
                          focus.MODE_TONE.get(st["mode"], "primary"),
                          focus.MODE_TEXT.get(st["mode"], "专注"), bool(st["running"]))
            self.btn.set_text(self._btn_text())
            self.btn.set_kind("primary" if not st["running"] else "soft")
            self.lb_state.configure(text=self._state_text())
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ 今天
    def _today(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=18)
        card.pack(fill="x", pady=(12, 0))
        body = card.body
        rounds, mins = focus.day_stats(self.store)
        card_title(body, "今天", "只记专注，休息不入账").pack(fill="x")

        row = tk.Frame(body, bg=t.p["card"])
        row.pack(fill="x", pady=(10, 0))
        stat(row, str(rounds), "完成轮数", "primary").pack(side="left", padx=(0, t.px(38)))
        stat(row, str(mins), "专注分钟", "mint").pack(side="left", padx=(0, t.px(38)))
        stat(row, str(focus.streak(self.store)), "连续天数", "amber").pack(side="left")

        tk.Frame(body, bg=t.p["line"], height=1).pack(fill="x", pady=(14, 10))
        card_title(body, "时长", "改完立刻生效，正在走的那一轮不受影响").pack(fill="x")
        cfg = self.store.focus
        line = tk.Frame(body, bg=t.p["card"])
        line.pack(fill="x", pady=(10, 0))
        self._cfg_stepper(line, "专注", "work", int(cfg.get("work", 25)), 1, 180, "分钟", 0)
        self._cfg_stepper(line, "短休", "short", int(cfg.get("short", 5)), 1, 60, "分钟", 16)
        self._cfg_stepper(line, "长休", "long", int(cfg.get("long", 15)), 1, 120, "分钟", 16)
        self._cfg_stepper(line, "每", "rounds", int(cfg.get("rounds", 4)), 1, 12, "轮长休", 16)

    def _cfg_stepper(self, parent: tk.Misc, label: str, key: str, value: int,
                     lo: int, hi: int, unit: str, left_pad: int) -> None:
        box = tk.Frame(parent, bg=t.p["card"])
        box.pack(side="left", padx=(left_pad, 0))
        tk.Label(box, text=label, bg=t.p["card"], fg=t.p["muted"],
                 font=t.f(9)).pack(side="left")
        holder = tk.Frame(box, bg=t.p["card"])
        holder.pack(side="left", padx=(6, 4))
        sp = Stepper(holder, value, lo, hi,
                     on_set=lambda v, k=key, lo_=lo, hi_=hi: self._bump(k, v, lo_, hi_))
        sp.pack()
        if not hasattr(self, "_sp_cfg"):
            self._sp_cfg = {}
        self._sp_cfg[key] = sp
        tk.Label(box, text=unit, bg=t.p["card"], fg=t.p["faint"],
                 font=t.f(8.3)).pack(side="left")

    def _bump(self, key: str, value: int, lo: int, hi: int) -> None:
        cfg = self.store.focus
        value = max(lo, min(hi, int(value)))
        if cfg.get(key) == value:
            return
        cfg[key] = value
        self.store.save()
        st = self.app.focus
        if not st["running"] and key == st["mode"]:
            total = focus.minutes(self.store, key) * 60
            st["total"] = total
            st["left"] = total
        self._sync_config()

    def _week_target(self) -> int:
        return focus.minutes(self.store, "work") * focus.rounds_before_long(self.store)

    def _week_note(self) -> str:
        return "虚线是每日目标 {} 分钟（{} 轮）".format(
            self._week_target(), focus.rounds_before_long(self.store))

    def _sync_config(self) -> None:
        """改时长只换按钮上的数字、环和目标线，不重建整页——重建会闪一下并丢掉焦点。"""
        try:
            for key, pill in self._mode_pills.items():
                pill.set_text("{} {}′".format(focus.MODE_TEXT.get(key, key),
                                              focus.minutes(self.store, key)))
            self.on_tick()
            self.lb_week_note.configure(text=self._week_note())
            self._week_chart.set(focus.week_series(self.store), self._week_target())
        except (tk.TclError, AttributeError):
            pass

    # ------------------------------------------------------------------ 近 7 天
    def _week(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=18)
        card.pack(fill="x", pady=(12, 0))
        body = card.body
        target = self._week_target()
        head = tk.Frame(body, bg=t.p["card"])
        head.pack(fill="x")
        tk.Label(head, text="近 7 天", bg=t.p["card"], fg=t.p["text"],
                 font=t.f(11, "bold"), anchor="w").pack(side="left")
        self.lb_week_note = tk.Label(head, text=self._week_note(), bg=t.p["card"],
                                     fg=t.p["muted"], font=t.f(9), anchor="w")
        self.lb_week_note.pack(side="left", padx=(8, 0))

        chart = BarChart(body, height=t.grow(118), bg=t.p["card"])
        chart.pack(fill="x", pady=(10, 0))
        chart.set(focus.week_series(self.store), target)
        self._week_chart = chart

        rows = focus.recent(self.store, 6)
        if not rows:
            tk.Label(body, text="还没有记录。完成一轮专注就会出现在这里。",
                     bg=t.p["card"], fg=t.p["faint"], font=t.f(8.8), anchor="w").pack(
                fill="x", pady=(10, 0))
            return
        tk.Frame(body, bg=t.p["line"], height=1).pack(fill="x", pady=(12, 8))
        for day, entry in rows:
            line = tk.Frame(body, bg=t.p["card"])
            line.pack(fill="x", pady=2)
            tk.Label(line, text=self._day_text(day), bg=t.p["card"], fg=t.p["muted"],
                     font=t.f(8.6), width=6, anchor="w").pack(side="left")
            tk.Label(line, text=str(entry.get("t") or ""), bg=t.p["card"], fg=t.p["faint"],
                     font=t.f(8.6), width=5, anchor="w").pack(side="left")
            tk.Label(line, text="{} 分钟".format(entry.get("min") or 0), bg=t.p["card"],
                     fg=t.p["primary"], font=t.f(8.8, "bold"), width=6,
                     anchor="w").pack(side="left")
            tk.Label(line, text=str(entry.get("task") or "未关联任务"), bg=t.p["card"],
                     fg=t.p["text"], font=t.f(8.8), anchor="w").pack(side="left")

    @staticmethod
    def _day_text(day: str) -> str:
        try:
            got = date.fromisoformat(day)
        except ValueError:
            return day
        today = date.today()
        if got == today:
            return "今天"
        if got == today - timedelta(days=1):
            return "昨天"
        return got.strftime("%m-%d")

    def refresh(self) -> None:
        self.rebuild()
