# -*- coding: utf-8 -*-
"""page_today.py —— 今日总览

这一页要回答四个问题：喝了几杯、还差几杯、今天有什么事、下次什么时候提醒。
原来这四件事分散在四个程序/四个页面里，现在一屏给完。
"""

from __future__ import annotations

import tkinter as tk
from datetime import datetime

from . import content, rules, water
from .page_base import BasePage, Card, card_title, chip, empty_state, page_title, stat
from .theme import t
from .widgets import BarChart, Pill, Ring, image

WEEK_CN = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")


def greeting(now: datetime) -> str:
    h = now.hour
    if 5 <= h < 11:
        return "早上好"
    if 11 <= h < 13:
        return "中午好"
    if 13 <= h < 18:
        return "下午好"
    if 18 <= h < 23:
        return "晚上好"
    return "夜深了"


class TodayPage(BasePage):
    title = "今日"
    subtitle = "一屏看完今天要做什么、喝到哪儿了"

    def build(self) -> None:
        now = datetime.now()
        wrap = tk.Frame(self.body, bg=t.p["bg"])
        wrap.pack(fill="both", expand=True, padx=2, pady=(2, 18))

        # ---------------- 标题 ----------------
        head = tk.Frame(wrap, bg=t.p["bg"])
        head.pack(fill="x")
        title = page_title(head, "{}{}".format(greeting(now), "，今天也要好好喝水"),
                           "{} 月 {} 日 · {}".format(now.month, now.day, WEEK_CN[now.weekday()]))
        title.pack(side="left")
        Pill(head, "记录一杯", command=lambda: self.app.add_cup("water"),
             kind="primary", size=9.5, padx=14, pady=7, icon="plus",
             bg=t.p["bg"]).pack(side="right")

        # ---------------- 主卡：饮水进度 ----------------
        self._hero(wrap)

        # ---------------- 提示语 ----------------
        if self.app.flash:
            bar = tk.Frame(wrap, bg=t.p["mint_soft"])
            bar.pack(fill="x", pady=(10, 0))
            tk.Label(bar, text=self.app.flash, bg=t.p["mint_soft"], fg=t.p["mint"],
                     font=t.f(9.5), anchor="w", justify="left", wraplength=t.grow(760),
                     padx=12, pady=7).pack(fill="x")

        # ---------------- 两列 ----------------
        row = tk.Frame(wrap, bg=t.p["bg"])
        row.pack(fill="both", expand=True, pady=(12, 0))
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, minsize=t.px(320))
        # 行本身也要能长高，否则窗口放大后卡片还是停在原来那点高度，
        # 多出来的空间全变成 row 里的一块空白。
        row.rowconfigure(0, weight=1)
        self._agenda(row)
        self._reminder(row)

        # ---------------- 本周 ----------------
        self._week(wrap)

    # ------------------------------------------------------------------
    def _hero(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=18)
        card.pack(fill="x", pady=(14, 0))
        body = card.body
        w = self.store.water
        key = water.today_key()
        done = water.cups(w, key)
        goal = max(1, int(w.get("goal", 8)))
        sugar = water.sugar(w, key)
        limit = float(w.get("sugar_limit", 25.0))

        left = tk.Frame(body, bg=t.p["card"])
        left.pack(side="left")
        ring = Ring(left, size=t.grow(150), thickness=t.grow(12), bg=t.p["card"])
        ring.pack()
        ring.set(done, goal)

        mid = tk.Frame(body, bg=t.p["card"])
        mid.pack(side="left", fill="both", expand=True, padx=(20, 8), pady=(6, 0))
        remain = max(0, goal - done)
        if remain:
            headline = "还差 {} 杯就达标".format(remain)
            eta = self._eta(remain)
            interval = int(self.store.remind.get("water_interval", 45))
            sub = ("按 {} 分钟一杯的节奏，{} 左右能喝完".format(interval, eta) if eta
                   else "按现在的节奏今天喝不完，能喝多少算多少")
        else:
            headline = "今天的 {} 杯已经喝够了".format(goal)
            sub = "达标之后就别硬灌了，明天继续保持"
        tk.Label(mid, text=headline, bg=t.p["card"], fg=t.p["text"], font=t.f(15, "bold"),
                 anchor="w").pack(anchor="w")

        chips = tk.Frame(mid, bg=t.p["card"])
        chips.pack(anchor="w", pady=(8, 0))
        chip(chips, "白水 {} 杯".format(water.cups(w, key) - water.drink_count(w, key)),
             "primary", bg=t.p["card"]).pack(side="left")
        drinks = water.drink_count(w, key)
        if drinks:
            chip(chips, "饮料 {} 杯".format(drinks), "warn",
                 bg=t.p["card"]).pack(side="left", padx=(6, 0))
        verdict = water.sugar_verdict(sugar, limit)
        chip(chips, "糖 {:.0f}/{:.0f}g".format(sugar, limit), verdict["tone"],
             bg=t.p["card"]).pack(side="left", padx=(6, 0))

        tk.Label(mid, text="{} · {}".format(sub, "已喝约 {} ml".format(water.ml(w, key))),
                 bg=t.p["card"], fg=t.p["muted"], font=t.f(9), anchor="w",
                 justify="left", wraplength=t.grow(420)).pack(anchor="w", pady=(8, 0))

        btns = tk.Frame(mid, bg=t.p["card"])
        btns.pack(anchor="w", pady=(12, 0))
        Pill(btns, "一杯水 300ml", command=lambda: self.app.add_cup("water"),
             kind="primary", size=9.5, padx=13, pady=6, icon="cup",
             bg=t.p["card"]).pack(side="left")
        Pill(btns, "含糖饮料", command=self._add_drink, kind="soft",
             size=9.5, padx=13, pady=6, bg=t.p["card"]).pack(side="left", padx=(8, 0))
        Pill(btns, "撤销", command=self.app.undo_cup, kind="plain",
             size=9.5, padx=10, pady=6, bg=t.p["card"]).pack(side="left", padx=(4, 0))

        # 右侧：状态贴纸 + 连续天数
        right = tk.Frame(body, bg=t.p["card"])
        right.pack(side="right", fill="y")
        streak = water.streak(w, goal)
        mood = "celebrate" if done >= goal else ("cheer" if done >= goal * 0.5 else
                                                 ("happy" if done else "tired"))
        img = image("mood/{}.png".format(mood), t.grow(78))
        if img:
            tk.Label(right, image=img, bg=t.p["card"]).pack()
        tk.Label(right, text="连续 {} 天".format(streak), bg=t.p["card"], fg=t.p["text"],
                 font=t.f(10.5, "bold")).pack(pady=(2, 0))
        tk.Label(right, text="达标", bg=t.p["card"], fg=t.p["muted"],
                 font=t.f(8.5)).pack()

    def _eta(self, remain: int):
        from datetime import timedelta
        interval = max(5, int(self.store.remind.get("water_interval", 45)))
        now = datetime.now()
        target = now + timedelta(minutes=interval * remain)
        if target.date() != now.date() or target.hour >= 23:
            return None
        return target.strftime("%H:%M")

    def _add_drink(self) -> None:
        dlg = DrinkDialog(self, t)
        self.wait_window(dlg)
        if dlg.result:
            sugar, name, ml = dlg.result
            self.app.add_cup("drink", sugar, name, ml)

    # ------------------------------------------------------------------
    def _agenda(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=16)
        card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        body = card.body
        now = datetime.now()
        parts = rules.split(self.store.tasks, now)
        today_due = [i for i in (parts["active"] + parts["expired"])
                     if (rules.parse_dt(i.get("due")) or now).date() == now.date()]
        no_due = parts[rules.B_NODUE]
        show = today_due + no_due
        show.sort(key=lambda i: rules.parse_dt(i.get("due")) or datetime.max)

        top = tk.Frame(body, bg=t.p["card"])
        top.pack(fill="x")
        card_title(top, "今日日程", "{} 条待办".format(len(show)) if show else "",
                   ).pack(side="left")
        Pill(top, "全部日程", command=lambda: self.app.goto("tasks"), kind="plain",
             size=9, padx=8, pady=4, bg=t.p["card"]).pack(side="right")

        if not show:
            empty_state(body, "schedule", "今天没有安排",
                        "作业、考试、交材料都能记进来，到点会跟喝水提醒一起弹",
                        ("去添加一条", lambda: self.app.goto("tasks"))).pack(
                fill="both", expand=True, pady=(10, 2))
            return

        for item in show[:5]:
            self._task_line(body, item, now)

        if len(show) > 5:
            tk.Label(body, text="还有 {} 条…".format(len(show) - 5), bg=t.p["card"],
                     fg=t.p["muted"], font=t.f(8.5), anchor="w").pack(fill="x", pady=(4, 0))

    def _task_line(self, parent: tk.Misc, item: dict, now: datetime) -> None:
        due = rules.parse_dt(item.get("due"))
        late = due is not None and due <= now
        line = tk.Frame(parent, bg=t.p["card"])
        line.pack(fill="x", pady=(8, 0))
        dot = tk.Canvas(line, width=16, height=16, bg=t.p["card"], highlightthickness=0,
                        cursor="hand2")
        dot.pack(side="left", pady=(2, 0))
        from .widgets import round_rect
        round_rect(dot, 1, 1, 15, 15, 7, "", t.p["danger"] if late else t.p["line"], 1)
        dot.bind("<Button-1>", lambda e, i=item: self._complete(i))

        text = tk.Frame(line, bg=t.p["card"])
        text.pack(side="left", fill="x", expand=True, padx=(8, 0))
        tk.Label(text, text=str(item.get("title") or ""), bg=t.p["card"], fg=t.p["text"],
                 font=t.f(9.8), anchor="w", justify="left", wraplength=t.grow(330)).pack(anchor="w")
        meta = rules.due_display(item) or "未设时间"
        if due:
            meta += " · " + rules.remaining_text(item, now)
        tk.Label(text, text=meta, bg=t.p["card"],
                 fg=t.p["danger"] if late else t.p["muted"], font=t.f(8.5),
                 anchor="w").pack(anchor="w")

    def _complete(self, item: dict) -> None:
        from . import rules as r
        for i, it in enumerate(self.store.tasks):
            if it.get("id") == item.get("id"):
                self.store.tasks[i] = r.complete(it, datetime.now())
                break
        self.app.flash = "已完成：{}".format(item.get("title"))
        self.app.save()
        self.app.refresh()

    # ------------------------------------------------------------------
    def _reminder(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=16)
        card.grid(row=0, column=1, sticky="nsew")
        body = card.body
        card_title(body, "提醒").pack(fill="x")

        nxt = self.app.engine.next_reminder()
        if nxt is None:
            tk.Label(body, text="暂无待提醒的事", bg=t.p["card"], fg=t.p["muted"],
                     font=t.f(9.5), anchor="w").pack(fill="x", pady=(10, 0))
        else:
            when, kind, label = nxt
            delta = when - datetime.now()
            minutes = int(delta.total_seconds() // 60)
            big = "{} 分钟后".format(max(1, minutes)) if 0 < minutes < 60 else when.strftime("%H:%M")
            tk.Label(body, text=big, bg=t.p["card"], fg=t.p["text"],
                     font=t.f(22, "bold"), anchor="w").pack(fill="x", pady=(8, 0))
            tk.Label(body, text="{} · {}".format(when.strftime("%H:%M"), label),
                     bg=t.p["card"], fg=t.p["muted"], font=t.f(9), anchor="w").pack(fill="x")

        sep_line = tk.Frame(body, bg=t.p["line"], height=1)
        sep_line.pack(fill="x", pady=(13, 11))

        role = self.store.companion.get("role", "shuijing")
        avatar = image("role/{}.png".format(role), t.px(34))
        quote = tk.Frame(body, bg=t.p["card"])
        quote.pack(fill="x")
        if avatar:
            tk.Label(quote, image=avatar, bg=t.p["card"]).pack(side="left", anchor="n")
        box = tk.Frame(quote, bg=t.p["card"])
        box.pack(side="left", fill="x", expand=True, padx=(8, 0))
        tk.Label(box, text=content.role_name(role), bg=t.p["card"], fg=t.p["muted"],
                 font=t.f(8.5), anchor="w").pack(anchor="w")
        tk.Label(box, text=content.clean(self.store.companion.get("last_line") or "")
                 or content.pick(
            role, content.scene_for(self.store.tasks)),
            bg=t.p["card"], fg=t.p["text"], font=t.f(9.3), anchor="w", justify="left",
            wraplength=t.grow(240)).pack(anchor="w", pady=(2, 0))

        Pill(body, "换一句", command=self._next_line, kind="ghost", size=8.8,
             padx=10, pady=4, bg=t.p["card"]).pack(anchor="w", pady=(10, 0))

        cfg = self.store.remind
        # 卡片被拉高时把脚注留在卡片底部，别让整块空白堆在下面
        tk.Frame(body, bg=t.p["card"], height=1).pack(fill="both", expand=True)
        tk.Frame(body, bg=t.p["line"], height=1).pack(fill="x", pady=(10, 8))
        foot = tk.Frame(body, bg=t.p["card"])
        foot.pack(fill="x")
        if cfg.get("enabled", True):
            note = "静默 {}–{}".format(cfg.get("quiet_from", "23:00"),
                                       cfg.get("quiet_to", "07:00"))
            if int(cfg.get("advance_min", 15) or 0):
                note += " · 提前 {} 分钟".format(cfg.get("advance_min"))
        else:
            note = "提醒已关闭"
        tk.Label(foot, text=note, bg=t.p["card"], fg=t.p["faint"], font=t.f(8.4),
                 anchor="w").pack(side="left")
        link = tk.Label(foot, text="提醒设置", bg=t.p["card"], fg=t.p["primary"],
                        font=t.f(8.4), cursor="hand2")
        link.pack(side="right")
        link.bind("<Button-1>", lambda e: self.app.goto("settings"))

    def _next_line(self) -> None:
        self.store.companion["last_line"] = self.app.say()
        self.app.save()
        self.app.refresh()

    # ------------------------------------------------------------------
    def _week(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=16)
        card.pack(fill="x", pady=(12, 0))
        body = card.body
        w = self.store.water
        goal = max(1, int(w.get("goal", 8)))
        card_title(body, "本周饮水", "目标 {} 杯/天".format(goal)).pack(fill="x")
        chart = BarChart(body, height=t.grow(124), bg=t.p["card"])
        chart.pack(fill="x", pady=(8, 0))
        chart.set(water.week_trend(w), goal)

        stats = tk.Frame(body, bg=t.p["card"])
        stats.pack(fill="x", pady=(10, 0))
        total, days = water.month_total(w)
        for i, (value, label, tone) in enumerate((
                (str(water.streak(w, goal)), "连续达标", "mint"),
                (str(water.best_streak(w, goal)), "最长记录", "primary"),
                ("{} 杯".format(total), "本月累计", "primary"),
                ("{} 天".format(days), "本月达标", "mint"))):
            box = stat(stats, value, label, tone)
            box.pack(side="left", expand=True, fill="x")

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        self.rebuild()


# --------------------------------------------------------------------------
class DrinkDialog(tk.Toplevel):
    """记一杯饮料：糖分是唯一必须问的数字，其余给默认值。"""

    PRESETS = (("奶茶", 33.0, 500), ("可乐 / 汽水", 35.0, 330),
               ("果汁", 20.0, 300), ("咖啡（加糖）", 12.0, 350))

    def __init__(self, master: tk.Misc, theme) -> None:
        super().__init__(master)
        self.result = None
        self.title("记录一杯饮料")
        self.configure(bg=t.p["card"], padx=18, pady=14)
        self.resizable(False, False)
        self.transient(master)

        tk.Label(self, text="喝了什么", bg=t.p["card"], fg=t.p["muted"], font=t.f(9),
                 anchor="w").pack(fill="x", pady=(0, 4))
        self.v_name = tk.StringVar(value="奶茶")
        entry = tk.Entry(self, textvariable=self.v_name, font=t.f(10), width=26,
                         bg=t.p["card_alt"], fg=t.p["text"], relief="flat", bd=0,
                         insertbackground=t.p["text"], highlightthickness=1,
                         highlightbackground=t.p["line"], highlightcolor=t.p["primary"])
        entry.pack(fill="x", ipady=5)
        entry.focus_set()

        preset = tk.Frame(self, bg=t.p["card"])
        preset.pack(fill="x", pady=(8, 0))
        for name, sugar, ml in self.PRESETS:
            Pill(preset, name, command=lambda n=name, s=sugar, m=ml: self._fill(n, s, m),
                 kind="ghost", size=8.6, padx=8, pady=4, bg=t.p["card"]).pack(
                side="left", padx=(0, 5))

        row = tk.Frame(self, bg=t.p["card"])
        row.pack(fill="x", pady=(12, 0))
        tk.Label(row, text="糖分 (g)", bg=t.p["card"], fg=t.p["muted"], font=t.f(9)
                 ).pack(side="left")
        self.v_sugar = tk.StringVar(value="33")
        tk.Entry(row, textvariable=self.v_sugar, width=6, font=t.f(10),
                 bg=t.p["card_alt"], fg=t.p["text"], relief="flat", bd=0,
                 insertbackground=t.p["text"], highlightthickness=1,
                         highlightbackground=t.p["line"], highlightcolor=t.p["primary"], justify="center").pack(side="left", padx=(6, 14))
        tk.Label(row, text="容量 (ml)", bg=t.p["card"], fg=t.p["muted"], font=t.f(9)
                 ).pack(side="left")
        self.v_ml = tk.StringVar(value="500")
        tk.Entry(row, textvariable=self.v_ml, width=6, font=t.f(10),
                 bg=t.p["card_alt"], fg=t.p["text"], relief="flat", bd=0,
                 insertbackground=t.p["text"], highlightthickness=1,
                         highlightbackground=t.p["line"], highlightcolor=t.p["primary"], justify="center").pack(side="left", padx=(6, 0))

        btns = tk.Frame(self, bg=t.p["card"])
        btns.pack(fill="x", pady=(16, 0))
        Pill(btns, "记下这一杯", command=self._ok, kind="primary", size=9.5,
             padx=14, pady=6, bg=t.p["card"]).pack(side="right")
        Pill(btns, "取消", command=self.destroy, kind="ghost", size=9.5,
             padx=12, pady=6, bg=t.p["card"]).pack(side="right", padx=(0, 8))

        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        self.geometry("+{}+{}".format((self.winfo_screenwidth() - w) // 2,
                                      (self.winfo_screenheight() - h) // 3))

    def _fill(self, name: str, sugar: float, ml: int) -> None:
        self.v_name.set(name)
        self.v_sugar.set(str(sugar))
        self.v_ml.set(str(ml))

    def _ok(self) -> None:
        name = self.v_name.get().strip() or "饮料"
        try:
            sugar = max(0.0, float(self.v_sugar.get()))
        except ValueError:
            sugar = 0.0
        try:
            ml = max(100, min(1200, int(float(self.v_ml.get()))))
        except ValueError:
            ml = 300
        self.result = (sugar, name, ml)
        self.destroy()
