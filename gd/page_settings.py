# -*- coding: utf-8 -*-
"""page_settings.py —— 设置

整合的重点之一就在这一页：AI 接口原来有两个入口（日程表顶栏、联网助手页），
现在全程序只有这里一处；提醒参数原来分属两个程序，现在统一成一组。
"""

from __future__ import annotations

import copy
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Any, Dict, Optional

from . import ai, autostart, hotkey, parser, water
from .page_base import BasePage, Card, card_title, chip, page_title
from .paths import BASE_DIR, DATA_FILE
from .store import DEFAULT
from .theme import t
from .widgets import Pill, Stepper, Toggle


def _is_hm(text: str) -> bool:
    try:
        hh, mm = str(text).replace("：", ":").split(":")[:2]
        return 0 <= int(hh) < 24 and 0 <= int(mm) < 60
    except (ValueError, TypeError):
        return False



class SettingsPage(BasePage):
    title = "设置"
    subtitle = "提醒、目标、启动与快捷键、AI 接口、数据"

    def build(self) -> None:
        wrap = tk.Frame(self.body, bg=t.p["bg"])
        wrap.pack(fill="both", expand=True, padx=2, pady=(2, 18))

        head = tk.Frame(wrap, bg=t.p["bg"])
        head.pack(fill="x")
        page_title(head, "设置", "改完立刻生效，不需要重启").pack(side="left")
        self.lb_state = tk.Label(head, text="", bg=t.p["bg"], fg=t.p["mint"], font=t.f(9))
        self.lb_state.pack(side="right")

        self._remind(wrap)
        self._goal(wrap)
        self._shell(wrap)
        self._ai(wrap)
        self._look(wrap)
        self._data(wrap)

    # ------------------------------------------------------------------
    def _commit(self, note: str = "已保存") -> None:
        self._collect()
        self.store.save()
        self.lb_state.configure(text=note)
        # 连着点几下时把上一次的"过两秒清空"取消掉，否则先点的那个会提前把提示抹掉
        job = getattr(self, "_state_job", None)
        if job:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        self._state_job = self.after(2200, lambda: self.lb_state.configure(text=""))
        self._refresh_advice()

    def _collect(self) -> None:
        """把所有输入框的值收回 store。任何一项读失败都保留原值，不写坏数据。"""
        fields: Dict[str, Any] = getattr(self, "_fields", {})

        def text(key: str) -> Optional[str]:
            entry = fields.get(key)
            if entry is None:
                return None
            try:
                return entry._var.get().strip()  # type: ignore[attr-defined]
            except Exception:
                return None

        value = text("quiet_from")
        if value and _is_hm(value):
            self.store.remind["quiet_from"] = value
        value = text("quiet_to")
        if value and _is_hm(value):
            self.store.remind["quiet_to"] = value
        value = text("sugar_limit")
        try:
            if value:
                self.store.water["sugar_limit"] = max(5.0, min(120.0, float(value)))
        except ValueError:
            pass
        value = text("weight")
        try:
            if value:
                self.store.ui.setdefault("profile", {})["weight"] = max(
                    30.0, min(200.0, float(value)))
        except ValueError:
            pass
        for key in ("base_url", "model", "api_key"):
            value = text(key)
            if value is not None:
                self.store.ai[key] = value

    def _remind(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=18)
        card.pack(fill="x", pady=(14, 0))
        body = card.body
        cfg = self.store.remind
        card_title(body, "提醒", "喝水与日程共用一套策略").pack(fill="x")
        tk.Label(body, text="两类提醒走同一个计时循环、同一个弹窗，撞在一起时合并成一条；"
                            "静默时段对两者同时生效。",
                 bg=t.p["card"], fg=t.p["muted"], font=t.f(9), anchor="w",
                 justify="left", wraplength=t.grow(680)).pack(fill="x", pady=(4, 10))

        self._switch_row(body, "开启提醒", bool(cfg.get("enabled", True)), self._set_enabled,
                         "关掉之后不会再弹任何提醒，记录和统计照常")
        self._switch_row(body, "提示音", bool(cfg.get("sound", True)), self._set_sound,
                         "弹窗时响一声，静音环境可以关掉")

        row = tk.Frame(body, bg=t.p["card"])
        row.pack(fill="x", pady=(12, 0))
        self.sp_interval = self._stepper(
            row, "喝水间隔", int(cfg.get("water_interval", 45)), "分钟",
            1, 240, 5, self._set_interval)
        self.sp_snooze = self._stepper(
            row, "稍后再说", int(cfg.get("snooze_min", 10)), "分钟",
            1, 60, 5, self._set_snooze, left_pad=46)

        row2 = tk.Frame(body, bg=t.p["card"])
        row2.pack(fill="x", pady=(14, 0))
        tk.Label(row2, text="静默时段", bg=t.p["card"], fg=t.p["muted"], font=t.f(9)
                 ).pack(side="left")
        self.v_quiet_from = self._entry(row2, cfg.get("quiet_from", "23:00"), 7,
                                        "quiet_from")
        tk.Label(row2, text="到", bg=t.p["card"], fg=t.p["muted"], font=t.f(9)
                 ).pack(side="left", padx=5)
        self.v_quiet_to = self._entry(row2, cfg.get("quiet_to", "07:00"), 7,
                                      "quiet_to")
        tk.Label(row2, text="（这段时间不弹窗）", bg=t.p["card"], fg=t.p["faint"],
                 font=t.f(8.5)).pack(side="left", padx=(8, 0))

        row3 = tk.Frame(body, bg=t.p["card"])
        row3.pack(fill="x", pady=(14, 0))
        self.sp_advance = self._stepper(
            row3, "日程提前", int(cfg.get("advance_min", 15)), "分钟",
            0, 120, 5, self._set_advance)
        tk.Label(row3, text="0 = 准点 · 上课提醒在「课表 · 学期与作息」里单独设",
                 bg=t.p["card"], fg=t.p["faint"], font=t.f(8.3)
                 ).pack(side="left", padx=(10, 0))

        Pill(body, "重置提醒状态", command=self._reset_fired, kind="ghost", size=8.6,
             padx=10, pady=4, bg=t.p["card"]).pack(anchor="w", pady=(12, 0))

    def _switch_row(self, parent: tk.Misc, label: str, value: bool, command,
                    hint: str = "") -> Toggle:
        row = tk.Frame(parent, bg=t.p["card"])
        row.pack(fill="x", pady=(3, 0))
        box = tk.Frame(row, bg=t.p["card"])
        box.pack(side="left", fill="x", expand=True)
        tk.Label(box, text=label, bg=t.p["card"], fg=t.p["text"], font=t.f(9.8),
                 anchor="w").pack(anchor="w")
        if hint:
            tk.Label(box, text=hint, bg=t.p["card"], fg=t.p["faint"], font=t.f(8.3),
                     anchor="w").pack(anchor="w")
        toggle = Toggle(row, value=value, command=command, bg=t.p["card"])
        toggle.pack(side="right", pady=(6, 0))
        return toggle

    def _stepper(self, parent: tk.Misc, label: str, value: int, unit: str,
                 lo: int, hi: int, step: int, on_set, left_pad: int = 0,
                 width: int = 3) -> Stepper:
        """标签 + 可打字步进器 + 单位。数字直接改，不用一格格点。"""
        box = tk.Frame(parent, bg=t.p["card"])
        box.pack(side="left", padx=(left_pad, 0))
        if label:
            tk.Label(box, text=label, bg=t.p["card"], fg=t.p["muted"],
                     font=t.f(9)).pack(side="left", padx=(0, 8))
        sp = Stepper(box, value, lo, hi, step=step, on_set=on_set, width=width)
        sp.pack(side="left")
        if unit:
            tk.Label(box, text=unit, bg=t.p["card"], fg=t.p["faint"],
                     font=t.f(8.5)).pack(side="left", padx=(5, 0))
        return sp

    def _entry(self, parent: tk.Misc, value: str, width: int = 8,
               key: str = "") -> tk.Entry:
        var = tk.StringVar(value=str(value))
        entry = tk.Entry(parent, textvariable=var, width=width, font=t.f(9.5),
                         bg=t.p["card_alt"], fg=t.p["text"], relief="flat", bd=0,
                         insertbackground=t.p["text"], highlightthickness=1,
                         highlightbackground=t.p["line"], highlightcolor=t.p["primary"], justify="center")
        entry.pack(side="left", ipady=4, padx=(6, 0))
        entry._var = var  # type: ignore[attr-defined]
        if key:
            if not hasattr(self, "_fields"):
                self._fields = {}
            self._fields[key] = entry
        entry.bind("<Return>", lambda e: self._commit_entry())
        entry.bind("<FocusOut>", lambda e: self._commit())
        return entry

    def _commit_entry(self) -> str:
        """回车＝确认并退出编辑，和步进器保持一致。"""
        self._commit()
        try:
            self.winfo_toplevel().focus_set()
        except tk.TclError:
            pass
        return "break"

    # ---- 提醒相关回调 ----
    def _set_enabled(self, flag: bool) -> None:
        self.store.remind["enabled"] = flag
        self._commit("提醒已开启" if flag else "提醒已关闭")

    def _set_sound(self, flag: bool) -> None:
        self.store.remind["sound"] = flag
        self._commit()

    def _set_interval(self, value: int) -> None:
        self.store.remind["water_interval"] = int(value)
        # 把间隔调小后 due 可能已经是过去时，这里重新计时，避免"改完设置立刻弹一次"
        self.app.engine.rearm_if_due()
        self._commit("喝水间隔 {} 分钟".format(value))
        self.app._update_status()           # 侧栏「下次提醒」跟着变

    def _set_snooze(self, value: int) -> None:
        self.store.remind["snooze_min"] = int(value)
        self._commit("稍后再说 {} 分钟".format(value))

    def _set_advance(self, minutes: int) -> None:
        self.store.remind["advance_min"] = int(minutes)
        self._commit("日程提前 {} 分钟".format(minutes) if minutes else "日程准点提醒")
        self.app._update_status()

    def _reset_fired(self) -> None:
        self.store.remind["fired"] = {}
        self.store.remind["last_water_at"] = ""
        self.store.remind["snooze_until"] = ""
        self._commit("提醒状态已重置")

    # ------------------------------------------------------------------
    def _goal(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=18)
        card.pack(fill="x", pady=(12, 0))
        body = card.body
        w = self.store.water
        card_title(body, "饮水目标", "杯数、糖上限").pack(fill="x")

        row = tk.Frame(body, bg=t.p["card"])
        row.pack(fill="x", pady=(10, 0))
        self.sp_goal = self._stepper(
            row, "目标", int(w.get("goal", 8)), "杯/天",
            water.GOAL_MIN, water.GOAL_MAX, 1, self._set_goal)
        row2 = tk.Frame(body, bg=t.p["card"])
        row2.pack(fill="x", pady=(12, 0))
        tk.Label(row2, text="每日添加糖上限", bg=t.p["card"], fg=t.p["muted"], font=t.f(9)
                 ).pack(side="left")
        self.v_sugar_limit = self._entry(
            row2, "{:g}".format(float(w.get("sugar_limit", 25))), 7, "sugar_limit")
        tk.Label(row2, text="克（WHO 建议 25g 以内）", bg=t.p["card"], fg=t.p["faint"],
                 font=t.f(8.5)).pack(side="left", padx=(7, 0))

        tk.Frame(body, bg=t.p["line"], height=1).pack(fill="x", pady=(14, 12))
        self._profile_block(body)

    # ---- 身体情况 → 建议饮水量（公式算数，AI 做判断） ----
    def _profile_block(self, parent: tk.Misc) -> None:
        prof = water.normalize_profile(self.store.ui.get("profile") or {})
        card_title(parent, "按身体情况估算",
                   "体重 × 30 ml，再按活动量、气温、状态加量").pack(fill="x")

        row = tk.Frame(parent, bg=t.p["card"])
        row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text="性别", bg=t.p["card"], fg=t.p["muted"], font=t.f(9)
                 ).pack(side="left")
        # 每组的按钮都留个引用：改完只换选中态，不用整页重建
        self._prof_pills: Dict[str, Dict[str, Pill]] = {}
        self._profile_pills(row, "sex", [(k, lb) for k, lb, _f in water.SEX], prof)
        tk.Label(row, text="体重", bg=t.p["card"], fg=t.p["muted"], font=t.f(9)
                 ).pack(side="left", padx=(18, 0))
        self.v_weight = self._entry(row, "{:g}".format(prof["weight"]), 6, "weight")
        tk.Label(row, text="kg", bg=t.p["card"], fg=t.p["faint"], font=t.f(8.5)
                 ).pack(side="left", padx=(5, 0))

        for title, table, key in (("活动量", water.ACTIVITY, "activity"),
                                  ("气温", water.CLIMATE, "climate"),
                                  ("状态", water.BODY, "body")):
            line = tk.Frame(parent, bg=t.p["card"])
            line.pack(fill="x", pady=(9, 0))
            tk.Label(line, text=title, bg=t.p["card"], fg=t.p["muted"], font=t.f(9)
                     ).pack(side="left")
            self._profile_pills(line, key, [(v, lb) for v, lb, _d in table], prof)

        advice = water.suggest_goal(prof)
        self.lb_detail = tk.Label(parent, text=water.advice_text(advice), bg=t.p["card"],
                                  fg=t.p["muted"], font=t.f(8.8), anchor="w",
                                  justify="left", wraplength=t.grow(720))
        self.lb_detail.pack(fill="x", pady=(12, 0))

        acts = tk.Frame(parent, bg=t.p["card"])
        acts.pack(fill="x", pady=(10, 0))
        self.btn_apply = Pill(acts, "用估算结果设为目标 {} 杯".format(advice["cups"]),
                              command=self._apply_advice, kind="soft", size=8.8,
                              padx=12, pady=5, bg=t.p["card"])
        self.btn_apply.pack(side="left")
        Pill(acts, "让 AI 看看", command=self._ask_ai, kind="ghost", size=8.8, padx=12,
             pady=5, bg=t.p["card"]).pack(side="left", padx=(8, 0))
        self.lb_ai_hint = tk.Label(acts, text="", bg=t.p["card"], fg=t.p["muted"],
                                   font=t.f(8.6), anchor="w")
        self.lb_ai_hint.pack(side="left", padx=(10, 0))
        if not ai.ready(self.store.ai):
            self.lb_ai_hint.configure(text="AI 需要先在下面「AI 接口」里配置")

        self._ai_box = tk.Frame(parent, bg=t.p["card"])
        self._ai_box.pack(fill="x")
        self._render_ai()

        tk.Label(parent, text="口径：体重 × 30 ml，并以《中国居民膳食指南(2022)》温和气候"
                              "低活动量成年男 1700 ml、女 1500 ml 兜底。估算仅供日常参考，"
                              "不构成医疗建议；肾病、心血管疾病、孕期等情况请遵医嘱。",
                 bg=t.p["card"], fg=t.p["faint"], font=t.f(8.2), anchor="w",
                 justify="left", wraplength=t.grow(720)).pack(fill="x", pady=(10, 0))

    def _profile_pills(self, parent: tk.Misc, key: str, options, prof: Dict[str, Any]) -> None:
        """一组单选小按钮。选中的那颗留 soft 底色，改选时只换这两颗的样式。"""
        group: Dict[str, Pill] = {}
        for value, label in options:
            active = prof.get(key) == value
            pill = Pill(parent, label, command=lambda v=value: self._set_profile(key, v),
                        kind="soft" if active else "ghost", size=8.4, padx=9, pady=3,
                        bg=t.p["card"])
            pill.pack(side="left", padx=(5, 0))
            group[value] = pill
        self._prof_pills[key] = group

    def _render_ai(self) -> None:
        """AI 结论区。结果存在 app 上，重建界面后还能看到上一次的结论。"""
        box = self._ai_box
        for child in box.winfo_children():
            child.destroy()
        data = getattr(self.app, "ai_advice", None) or {}
        if not data:
            return
        frame = tk.Frame(box, bg=t.p["card_alt"])
        frame.pack(fill="x", pady=(10, 0))
        top = tk.Frame(frame, bg=t.p["card_alt"])
        top.pack(fill="x", padx=t.px(12), pady=(t.px(10), 0))
        tk.Label(top, text="AI 建议 {} 杯/天".format(data.get("cups", "")), bg=t.p["card_alt"],
                 fg=t.p["primary"], font=t.f(10, "bold"), anchor="w").pack(side="left")
        if data.get("note"):
            tk.Label(top, text="（{}）".format(data["note"]), bg=t.p["card_alt"],
                     fg=t.p["amber"], font=t.f(8.2), anchor="w").pack(side="left",
                                                                   padx=(6, 0))
        tk.Label(frame, text=data.get("text", ""), bg=t.p["card_alt"], fg=t.p["text"],
                 font=t.f(9.2), anchor="w", justify="left", wraplength=t.grow(700),
                 padx=t.px(12), pady=t.px(6)).pack(fill="x")
        foot = tk.Frame(frame, bg=t.p["card_alt"])
        foot.pack(fill="x", padx=t.px(12), pady=(0, t.px(10)))
        Pill(foot, "采用 AI 的 {} 杯".format(data.get("cups", "")),
             command=lambda: self._apply_goal(int(data.get("cups") or 8)),
             kind="primary", size=8.6, padx=11, pady=4, bg=t.p["card_alt"]).pack(side="left")
        Pill(foot, "忽略", command=self._drop_ai, kind="plain", size=8.6, padx=9, pady=4,
             bg=t.p["card_alt"]).pack(side="left", padx=(6, 0))

    def _drop_ai(self) -> None:
        self.app.ai_advice = {}
        self._render_ai()

    def _set_goal(self, value: int) -> None:
        cups = max(water.GOAL_MIN, min(water.GOAL_MAX, int(value)))
        self.store.water["goal"] = cups
        self._commit("目标已设为 {} 杯".format(cups))

    def _apply_goal(self, cups: int) -> None:
        cups = max(water.GOAL_MIN, min(water.GOAL_MAX, int(cups)))
        self.store.water["goal"] = cups
        self.store.ui.setdefault("profile", {})["applied"] = True
        if getattr(self, "sp_goal", None) is not None:
            self.sp_goal.set(cups)          # 上面的步进器当场跟着变
        self._commit("目标已设为 {} 杯".format(cups))

    def _profile(self) -> Dict[str, Any]:
        prof = self.store.ui.setdefault("profile", {})
        entry = getattr(self, "_fields", {}).get("weight")
        try:
            if entry is not None:
                prof["weight"] = max(30.0, min(200.0, float(entry._var.get())))
        except Exception:
            pass
        return water.normalize_profile(prof)

    def _set_profile(self, key: str, value: str) -> None:
        prof = self._profile()
        if prof.get(key) == value:
            return
        prof[key] = value
        self.store.ui["profile"] = prof
        # 换了身体情况，上一次的 AI 结论就过期了
        self.app.ai_advice = {}
        self.store.save()
        for candidate, pill in self._prof_pills.get(key, {}).items():
            pill.set_kind("soft" if candidate == value else "ghost")
        self._render_ai()
        self._refresh_advice()
        self.lb_state.configure(text="已按身体情况重算")

    def _refresh_advice(self) -> None:
        """体重、性别这些一变，下面的估算文字和「设为 N 杯」按钮要跟着变。"""
        if getattr(self, "lb_detail", None) is None:
            return
        advice = water.suggest_goal(self.store.ui.get("profile") or {})
        self.lb_detail.configure(text=water.advice_text(advice))
        if getattr(self, "btn_apply", None) is not None:
            self.btn_apply.set_text("用估算结果设为目标 {} 杯".format(advice["cups"]))

    def _apply_advice(self) -> None:
        advice = water.suggest_goal(self.store.ui.get("profile") or {})
        self._apply_goal(int(advice["cups"]))

    def _ask_ai(self) -> None:
        """把估算结果交给模型判断一次，结论显示在下面（不阻塞界面）。"""
        prof = self._profile()
        self.store.ui["profile"] = prof
        self.store.save()
        cfg = dict(self.store.ai)
        if not ai.ready(cfg):
            self.lb_ai_hint.configure(text="先在下面「AI 接口」里填好三项", fg=t.p["danger"])
            return
        advice = water.suggest_goal(prof)
        self.lb_ai_hint.configure(text="正在问…（几秒）", fg=t.p["muted"])
        box: Dict[str, Any] = {}

        def work() -> None:
            try:
                box["ok"] = ai.advise_goal(cfg, advice)
            except Exception as exc:                    # noqa: BLE001
                box["err"] = exc

        def poll() -> None:
            if "ok" not in box and "err" not in box:
                self.after(250, poll)
                return
            if "err" in box:
                self.lb_ai_hint.configure(text="AI 没回上来：{}".format(box["err"]),
                                          fg=t.p["danger"])
                return
            self.lb_ai_hint.configure(text="", fg=t.p["muted"])
            self.app.ai_advice = dict(box["ok"], advice=advice)
            self._render_ai()

        threading.Thread(target=work, daemon=True).start()
        self.after(250, poll)

    # ------------------------------------------------------------------
    def _shell(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=18)
        card.pack(fill="x", pady=(12, 0))
        body = card.body
        card_title(body, "启动与快捷键", "开机自启、全局热键").pack(fill="x")

        self.tg_autostart = self._switch_row(
            body, "开机自启动", autostart.is_enabled(), self._set_autostart,
            "登录 Windows 后自动打开；只是往「启动」文件夹放一个脚本，"
            "不需要管理员权限，也不写注册表")
        on = bool(self.store.shell.get("hotkey", True))
        self.tg_hotkey = self._switch_row(body, "全局快捷键", on, self._set_hotkey,
                                           "窗口最小化、焦点在别的软件上时也能用")

        line = tk.Frame(body, bg=t.p["card"])
        line.pack(fill="x", pady=(6, 0))
        self.lb_hotkey_state = tk.Label(line, text="", bg=t.p["card"], font=t.f(8.4),
                                        anchor="w")
        self.lb_hotkey_state.pack(side="left")
        self.lb_hotkey_desc = tk.Label(body, text="", bg=t.p["card"], fg=t.p["muted"],
                                       font=t.f(8.6), anchor="w", justify="left",
                                       wraplength=t.grow(720))
        self.lb_hotkey_desc.pack(fill="x", pady=(4, 0))
        # 冲突提示只在真被占用时才写字，不从布局里加删控件——加删会带着下面内容跳一下
        self.lb_hotkey_warn = tk.Label(body, text="", bg=t.p["card"], fg=t.p["amber"],
                                       font=t.f(8.2), anchor="w", justify="left",
                                       wraplength=t.grow(720))
        self.lb_hotkey_warn.pack(fill="x", pady=(4, 0))
        self._sync_hotkey_ui()

        tk.Frame(body, bg=t.p["line"], height=1).pack(fill="x", pady=(12, 10))
        tk.Label(body, text="窗口内快捷键", bg=t.p["card"], fg=t.p["muted"], font=t.f(8.8),
                 anchor="w").pack(fill="x")
        keys = (("Ctrl+1~6", "切换六个页面"),
                ("Ctrl+N", "新建一条日程"),
                ("F5", "刷新当前页"),
                ("Esc", "关掉提醒弹窗"))
        grid = tk.Frame(body, bg=t.p["card"])
        grid.pack(fill="x", pady=(6, 0))
        for i, (key, desc) in enumerate(keys):
            col, row_i = divmod(i, 2)
            cell = tk.Frame(grid, bg=t.p["card"])
            cell.grid(row=row_i, column=col, sticky="w", padx=(0, 26), pady=2)
            chip(cell, key, "primary", bg=t.p["card"]).pack(side="left")
            tk.Label(cell, text=desc, bg=t.p["card"], fg=t.p["muted"], font=t.f(8.6),
                     anchor="w").pack(side="left", padx=(7, 0))

        tk.Label(body, text="全局热键靠系统注册，如果提示「没注册上」，多半是输入法或"
                            "截图工具抢了同一组键；关掉冲突的程序后重新打开开关即可。",
                 bg=t.p["card"], fg=t.p["faint"], font=t.f(8.2), anchor="w",
                 justify="left", wraplength=t.grow(720)).pack(fill="x", pady=(10, 0))

    def _set_autostart(self, flag: bool) -> None:
        ok, msg = autostart.set_enabled(flag)
        real = autostart.is_enabled()
        self.store.shell["autostart"] = real
        self.store.save()
        if self.tg_autostart.get() != real:
            self.tg_autostart.set(real)      # 没写成功就把开关拨回去，别让人以为生效了
        if not ok:
            messagebox.showerror("开机自启动", msg, parent=self)
        self.lb_state.configure(text="开机自启动已{}".format("开启" if real else "关闭"))

    def _set_hotkey(self, flag: bool) -> None:
        self.store.shell["hotkey"] = bool(flag)
        self.store.save()
        if flag:
            ok = self.app.start_hotkeys()
            if not ok:
                messagebox.showwarning("全局快捷键",
                                       "注册失败：{}".format(self.app.hotkey_info()),
                                       parent=self)
        else:
            self.app.stop_hotkeys()
        self._sync_hotkey_ui()
        self.lb_state.configure(text="全局快捷键已{}".format("开启" if flag else "关闭"))

    def _sync_hotkey_ui(self) -> None:
        """按当前注册情况刷新三行字，不动布局。"""
        on = bool(self.store.shell.get("hotkey", True))
        info = self.app.hotkey_info() if on else "未启用"
        good = on and info not in ("未启用", "注册失败")
        self.lb_hotkey_state.configure(text="热键状态：" + info,
                                       fg=t.p["mint"] if good else t.p["faint"])
        self.lb_hotkey_desc.configure(text=hotkey.describe(self.app.hotkey_labels()))
        if on and "占用" in info:
            self.lb_hotkey_warn.configure(
                text="首选键位被别的软件抢了，已经自动换成上面这组；"
                     "想换回来先关掉占用它的程序再重启本程序。")
        else:
            self.lb_hotkey_warn.configure(text="")


    # ------------------------------------------------------------------
    def _ai(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=18)
        card.pack(fill="x", pady=(12, 0))
        body = card.body
        cfg = self.store.ai
        card_title(body, "AI 接口", "全程序唯一一处配置").pack(fill="x")
        tk.Label(body, text="只在两个地方用到：截图/课表识别成日程、AI 生成一句鼓励语。"
                            "不填也能用，所有离线功能不受影响。",
                 bg=t.p["card"], fg=t.p["muted"], font=t.f(9), anchor="w",
                 justify="left", wraplength=t.grow(680)).pack(fill="x", pady=(4, 10))

        self.v_base = self._ai_field(body, "接口地址", cfg.get("base_url", ""))
        self.v_model = self._ai_field(body, "模型名", cfg.get("model", ""))
        self.v_key = self._ai_field(body, "API Key", cfg.get("api_key", ""), secret=True)

        tk.Label(body, text="兼容 OpenAI Chat Completions 协议；识别图片需要多模态模型"
                            "（qwen3-vl-plus / qwen-vl-max / glm-4.6v 之类）。"
                            "Key 只存在本机 data.json，不会上传到任何第三方。",
                 bg=t.p["card"], fg=t.p["faint"], font=t.f(8.3), anchor="w",
                 justify="left", wraplength=t.grow(680)).pack(fill="x", pady=(8, 0))

        row = tk.Frame(body, bg=t.p["card"])
        row.pack(fill="x", pady=(11, 0))
        Pill(row, "测试连接", command=self._test_ai, kind="soft", size=9, padx=12, pady=5,
             bg=t.p["card"]).pack(side="left")
        self.lb_ai = tk.Label(row, text="", bg=t.p["card"], fg=t.p["muted"], font=t.f(8.6),
                              anchor="w", justify="left", wraplength=t.grow(520))
        self.lb_ai.pack(side="left", padx=(10, 0))

    def _ai_field(self, parent: tk.Misc, label: str, value: str, secret: bool = False) -> tk.Entry:
        row = tk.Frame(parent, bg=t.p["card"])
        row.pack(fill="x", pady=(4, 0))
        tk.Label(row, text=label, bg=t.p["card"], fg=t.p["muted"], font=t.f(9), width=8,
                 anchor="w").pack(side="left")
        var = tk.StringVar(value=str(value or ""))
        entry = tk.Entry(row, textvariable=var, font=t.f(9.5), bg=t.p["card_alt"],
                         fg=t.p["text"], relief="flat", bd=0, insertbackground=t.p["text"], highlightthickness=1,
                         highlightbackground=t.p["line"], highlightcolor=t.p["primary"],
                         show="•" if secret else "")
        entry.pack(side="left", fill="x", expand=True, ipady=5, padx=(6, 0))
        entry._var = var  # type: ignore[attr-defined]
        if not hasattr(self, "_fields"):
            self._fields = {}
        self._fields[{"接口地址": "base_url", "模型名": "model", "API Key": "api_key"}.get(label, label)] = entry
        entry.bind("<Return>", lambda e: self._save_ai())
        entry.bind("<FocusOut>", lambda e: self._save_ai())
        if secret:
            show_btn = tk.Label(row, text="显示", bg=t.p["card"], fg=t.p["primary"],
                                font=t.f(8.5), cursor="hand2")
            show_btn.pack(side="left", padx=(7, 0))

            def toggle(_e=None) -> None:
                if entry.cget("show"):
                    entry.configure(show="")
                    show_btn.configure(text="隐藏")
                else:
                    entry.configure(show="•")
                    show_btn.configure(text="显示")
            show_btn.bind("<Button-1>", toggle)
        return entry

    def _save_ai(self) -> None:
        self._commit("AI 配置已保存")

    def _test_ai(self) -> None:
        self._save_ai()
        cfg = dict(self.store.ai)
        if not all((cfg.get("base_url"), cfg.get("model"), cfg.get("api_key"))):
            self.lb_ai.configure(text="三项都要填才能测试", fg=t.p["danger"])
            return
        self.lb_ai.configure(text="正在测试…", fg=t.p["muted"])
        box: Dict[str, Any] = {}

        def work() -> None:
            box["result"] = parser.test_connection(cfg)

        def poll() -> None:
            # tkinter 控件只能在主线程动，工作线程只负责把结果放进 box
            if "result" not in box:
                self.after(200, poll)
                return
            ok, msg, cost = box["result"]
            self.lb_ai.configure(text="{}（{:.1f}s）".format(msg, cost),
                                 fg=t.p["mint"] if ok else t.p["danger"])

        threading.Thread(target=work, daemon=True).start()
        self.after(200, poll)

    # ------------------------------------------------------------------
    def _look(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=18)
        card.pack(fill="x", pady=(12, 0))
        body = card.body
        card_title(body, "外观", "浅色 / 深色").pack(fill="x")
        row = tk.Frame(body, bg=t.p["card"])
        row.pack(fill="x", pady=(10, 0))
        for name, label in (("light", "浅色"), ("dark", "深色")):
            active = t.name == name
            Pill(row, label, command=lambda n=name: self._set_theme(n),
                 kind="soft" if active else "ghost", size=9, padx=16, pady=6,
                 bg=t.p["card"]).pack(side="left", padx=(0, 8))

    def _set_theme(self, name: str) -> None:
        if name == t.name:
            return
        self.app.toggle_theme()

    # ------------------------------------------------------------------
    def _data(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=18)
        card.pack(fill="x", pady=(12, 0))
        body = card.body
        card_title(body, "数据", "全部存在本机，一个 JSON 文件").pack(fill="x")
        tk.Label(body, text=str(DATA_FILE), bg=t.p["card"], fg=t.p["muted"],
                 font=t.f(8.6), anchor="w", wraplength=t.grow(680)).pack(fill="x", pady=(6, 10))

        row = tk.Frame(body, bg=t.p["card"])
        row.pack(fill="x")
        Pill(row, "导出备份", command=self._export, kind="soft", size=9, padx=12, pady=5,
             bg=t.p["card"]).pack(side="left")
        Pill(row, "导入数据", command=self._import, kind="ghost", size=9, padx=12, pady=5,
             bg=t.p["card"]).pack(side="left", padx=(8, 0))
        Pill(row, "打开文件夹", command=self._open_dir, kind="ghost", size=9, padx=12,
             pady=5, bg=t.p["card"]).pack(side="left", padx=(8, 0))
        Pill(row, "清空全部数据", command=self._wipe, kind="danger", size=9, padx=12,
             pady=5, bg=t.p["card"]).pack(side="right")

        tk.Label(body, text="删掉 data.json 也能恢复初始状态；导入会覆盖当前全部数据。",
                 bg=t.p["card"], fg=t.p["faint"], font=t.f(8.3), anchor="w"
                 ).pack(fill="x", pady=(10, 0))

    def _export(self) -> None:
        path = filedialog.asksaveasfilename(
            title="导出数据", defaultextension=".json",
            initialfile="咕咚校园-备份.json",
            filetypes=[("JSON", "*.json")], parent=self)
        if not path:
            return
        if self.store.export_to(path):
            self._commit("已导出")
        else:
            messagebox.showerror("导出失败", "写文件失败了，换个位置试试。", parent=self)

    def _import(self) -> None:
        path = filedialog.askopenfilename(title="导入数据",
                                          filetypes=[("JSON", "*.json")], parent=self)
        if not path:
            return
        if not messagebox.askyesno("导入数据", "会用备份文件覆盖当前全部数据，确定吗？",
                                   parent=self):
            return
        if self.store.import_from(path):
            self._commit("已导入")
            self.app._rebuild_all()
        else:
            messagebox.showerror("导入失败", "这个文件不是有效的备份。", parent=self)

    def _open_dir(self) -> None:
        try:
            os.startfile(str(BASE_DIR))     # noqa: S606  Windows 专用，打开资源管理器
        except Exception:
            messagebox.showinfo("数据位置", str(BASE_DIR), parent=self)

    def _wipe(self) -> None:
        if not messagebox.askyesno("清空数据", "所有饮水记录和日程都会被删除，且无法恢复。\n"
                                               "建议先导出备份。确定清空？", parent=self):
            return
        self.store.data = copy.deepcopy(DEFAULT)
        self.store.save()
        self.app._rebuild_all()
