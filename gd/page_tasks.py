# -*- coding: utf-8 -*-
"""page_tasks.py —— 日程表

逻辑沿用「日程表」那条线：rules.py 负责分区推导，datepicker.py 负责选时间，
parser.py 负责截图识别。这里只做界面和"确认后入库"。
"""

from __future__ import annotations

import threading
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox
from typing import Any, Dict, List, Optional

from . import datepicker, parser, rules
from .page_base import BasePage, Card, card_title, chip, page_title
from .theme import t
from .widgets import Pill, draw_icon, image, round_rect


def new_id(items: List[Dict[str, Any]]) -> str:
    day = datetime.now().strftime("%Y%m%d")
    used = set()
    for it in items:
        iid = str(it.get("id") or "")
        if iid.startswith(day + "-"):
            try:
                used.add(int(iid.split("-", 1)[1]))
            except ValueError:
                pass
    n = 1
    while n in used:
        n += 1
    return "{}-{:04d}".format(day, n)


class TasksPage(BasePage):
    title = "日程"
    subtitle = "手动录入、截图识别，到点跟喝水提醒一起弹"

    def __init__(self, app, master) -> None:
        self._open = {"someday": False, "done": False}
        self._busy = False
        super().__init__(app, master)

    # ------------------------------------------------------------------
    def build(self) -> None:
        wrap = tk.Frame(self.body, bg=t.p["bg"])
        wrap.pack(fill="both", expand=True, padx=2, pady=(2, 18))

        head = tk.Frame(wrap, bg=t.p["bg"])
        head.pack(fill="x")
        page_title(head, "日程表", "没有截止时间也能先记下来，之后补时间").pack(side="left")
        Pill(head, "新增", command=self.add_item, kind="primary", size=9.5,
             padx=14, pady=7, icon="plus", bg=t.p["bg"]).pack(side="right")
        self.btn_scan = Pill(head, "截图识别", command=self.scan_image, kind="ghost",
                             size=9.5, padx=12, pady=7, bg=t.p["bg"])
        self.btn_scan.pack(side="right", padx=(0, 8))

        now = datetime.now()
        parts = rules.split(self.store.tasks, now)
        stats = tk.Frame(wrap, bg=t.p["bg"])
        stats.pack(fill="x", pady=(12, 0))
        for text, tone in (
                ("待设时间 {}".format(len(parts[rules.B_NODUE])), "warn" if parts[rules.B_NODUE] else "primary"),
                ("进行中 {}".format(len(parts[rules.B_LIVE])), "primary"),
                ("已过期 {}".format(len(parts[rules.B_EXPIRED])), "over" if parts[rules.B_EXPIRED] else "primary"),
                ("不急 {}".format(len(parts[rules.B_SOMEDAY])), "primary"),
                ("已完成 {}".format(len(parts[rules.B_DONE])), "ok" if parts[rules.B_DONE] else "primary")):
            chip(stats, text, tone, bg=t.p["bg"]).pack(side="left", padx=(0, 6))

        card = Card(wrap, pad=16)
        card.pack(fill="both", expand=True, pady=(12, 0))
        body = card.body
        self._render(body, parts, now)

    def _render(self, parent: tk.Misc, parts: Dict[str, Any], now: datetime) -> None:
        empty = not self.store.tasks
        if empty:
            from .page_base import empty_state
            empty_state(parent, "schedule", "还没有任何日程",
                        "点右上角「新增」记一条；也可以把课表、通知截图丢进来，"
                        "让模型整理成待办再逐条确认",
                        ("新增第一条", self.add_item)).pack(fill="both", expand=True,
                                                           pady=(18, 10))
            return

        if parts[rules.B_NODUE]:
            self._section(parent, "待设时间", "先记下来，之后补截止时间", parts[rules.B_NODUE],
                          now, "warn")
        for label, group in rules.group_timeline(parts["timeline"], now):
            self._section(parent, label, "{} 条".format(len(group)), group, now,
                          "over" if label == "已过期" else "primary")
        if parts[rules.B_SOMEDAY]:
            self._section(parent, "不急", "{} 条 · 不参与排序".format(len(parts[rules.B_SOMEDAY])),
                          parts[rules.B_SOMEDAY], now, "primary", key="someday")
        if parts[rules.B_DONE]:
            self._section(parent, "已完成", "{} 条".format(len(parts[rules.B_DONE])),
                          parts[rules.B_DONE], now, "ok", key="done")

    def _section(self, parent: tk.Misc, title: str, note: str, items: List[Dict[str, Any]],
                 now: datetime, tone: str, key: str = "") -> None:
        box = tk.Frame(parent, bg=t.p["card"])
        box.pack(fill="x", pady=(4, 0))
        head = tk.Frame(box, bg=t.p["card"])
        head.pack(fill="x", pady=(6, 0))
        foldable = bool(key)
        opened = self._open.get(key)
        if foldable:
            arrow = tk.Label(head, text="▼" if opened else "▶", bg=t.p["card"],
                             fg=t.tone(tone), font=t.f(6.5), cursor="hand2")
            arrow.pack(side="left", padx=(0, 5))
            arrow.bind("<Button-1>", lambda e, k=key: self._toggle(k))
        label = tk.Label(head, text=title, bg=t.p["card"], fg=t.tone(tone),
                         font=t.f(9.5, "bold"), anchor="w",
                         cursor="hand2" if foldable else "")
        label.pack(side="left")
        tk.Label(head, text=note, bg=t.p["card"], fg=t.p["faint"], font=t.f(8.5),
                 anchor="w").pack(side="left", padx=(8, 0))
        if foldable:
            label.bind("<Button-1>", lambda e, k=key: self._toggle(k))

        if foldable and not opened:
            return
        tk.Frame(box, bg=t.p["line"], height=1).pack(fill="x", pady=(6, 0))
        for item in items:
            self._row(box, item, now)

    def _toggle(self, key: str) -> None:
        self._open[key] = not self._open.get(key)
        self.refresh()

    # ------------------------------------------------------------------
    def _row(self, parent: tk.Misc, item: Dict[str, Any], now: datetime) -> None:
        done = item.get("status") == rules.STATUS_DONE
        someday = item.get("status") == rules.STATUS_SOMEDAY
        due = rules.parse_dt(item.get("due"))
        late = due is not None and due <= now and not done and not someday

        row = tk.Frame(parent, bg=t.p["card"])
        row.pack(fill="x", pady=(9, 0))

        check = tk.Canvas(row, width=18, height=18, bg=t.p["card"], highlightthickness=0,
                          cursor="hand2")
        check.pack(side="left", pady=(1, 0))
        if done:
            round_rect(check, 1, 1, 17, 17, 8, t.p["mint"])
            draw_icon(check, "check", 9, 9, 9, "#FFFFFF", 1.8)
        else:
            round_rect(check, 1, 1, 17, 17, 8, "", t.p["danger"] if late else t.p["line"], 1)
        check.bind("<Button-1>", lambda e, i=item: self._toggle_done(i))

        text = tk.Frame(row, bg=t.p["card"])
        text.pack(side="left", fill="x", expand=True, padx=(9, 6))
        title = str(item.get("title") or "（无标题）")
        tk.Label(text, text=title, bg=t.p["card"],
                 fg=t.p["faint"] if done else t.p["text"],
                 font=t.f(10, "normal"), anchor="w", justify="left", wraplength=t.grow(460),
                 ).pack(anchor="w")
        meta_bits = []
        if due:
            meta_bits.append(rules.due_display(item))
            if not done:
                meta_bits.append(rules.remaining_text(item, now))
        elif item.get("due_hint"):
            meta_bits.append("原文：" + str(item.get("due_hint")))
        else:
            meta_bits.append("未设时间")
        if item.get("notes"):
            meta_bits.append(str(item.get("notes"))[:40])
        tk.Label(text, text=" · ".join(meta_bits), bg=t.p["card"],
                 fg=t.p["danger"] if late else t.p["faint"], font=t.f(8.5), anchor="w",
                 justify="left", wraplength=t.grow(460)).pack(anchor="w", pady=(1, 0))

        tools = tk.Frame(row, bg=t.p["card"])
        tools.pack(side="right")
        for icon_name, tip, cmd in (
                ("edit", "编辑", lambda i=item: self.edit_item(i)),
                ("bell" if not someday else "check", "标记不急" if not someday else "恢复",
                 lambda i=item: self._toggle_someday(i)),
                ("trash", "删除", lambda i=item: self._delete(i))):
            cv = tk.Canvas(tools, width=22, height=22, bg=t.p["card"],
                           highlightthickness=0, cursor="hand2")
            cv.pack(side="left", padx=(2, 0))
            draw_icon(cv, icon_name, 11, 11, 11, t.p["faint"], 1.5)
            cv.bind("<Button-1>", lambda e, c=cmd: c())

    # ------------------------------------------------------------------
    def _find(self, item: Dict[str, Any]) -> Optional[int]:
        for i, it in enumerate(self.store.tasks):
            if it.get("id") == item.get("id"):
                return i
        return None

    def _toggle_done(self, item: Dict[str, Any]) -> None:
        idx = self._find(item)
        if idx is None:
            return
        if item.get("status") == rules.STATUS_DONE:
            self.store.tasks[idx] = rules.uncomplete(item, datetime.now())
        else:
            self.store.tasks[idx] = rules.complete(item, datetime.now())
        self.app.save()
        self.refresh()

    def _toggle_someday(self, item: Dict[str, Any]) -> None:
        idx = self._find(item)
        if idx is None:
            return
        now = datetime.now()
        if item.get("status") == rules.STATUS_SOMEDAY:
            self.store.tasks[idx] = rules.restore(item, now)
        else:
            self.store.tasks[idx] = rules.set_someday(item, now)
            self._open["someday"] = True     # 展开「不急」，让这一步看得见
        self.app.save()
        self.refresh()

    def _delete(self, item: Dict[str, Any]) -> None:
        if not messagebox.askyesno("删除日程",
                                   "删除「{}」？".format(item.get("title")), parent=self):
            return
        idx = self._find(item)
        if idx is not None:
            self.store.tasks.pop(idx)
        self.app.save()
        self.refresh()

    # ------------------------------------------------------------------
    def add_item(self) -> None:
        dlg = ItemDialog(self, None)
        self.wait_window(dlg)
        if dlg.result:
            self._insert(dlg.result)

    def edit_item(self, item: Dict[str, Any]) -> None:
        dlg = ItemDialog(self, item)
        self.wait_window(dlg)
        if not dlg.result:
            return
        self._apply_edit(item, dlg.result)

    def _apply_edit(self, item: Dict[str, Any], data: Dict[str, Any]) -> None:
        """把对话框的返回值写到条目上。

        只认明确列出来的几个字段：以前是 `merged.update(dlg.result)`，对话框
        返回的是布尔 `someday`，整包 update 只给条目加了个没人读的键，
        `status` 一点没动——勾了「不急」等于白勾，反过来也取消不掉。
        """
        idx = self._find(item)
        if idx is None:
            return
        merged = dict(item)
        for key in ("title", "due", "due_hint", "notes"):
            merged[key] = data.get(key)
        status = data.get("status") or item.get("status") or rules.STATUS_PENDING
        merged["status"] = status
        if status != rules.STATUS_DONE:
            merged["completed_at"] = None    # 从已完成改成别的状态，完成时间得清掉
        merged.pop("someday", None)          # 顺带清掉旧版本写进来的野键
        merged["updated_at"] = rules.to_iso(datetime.now())
        self.store.tasks[idx] = merged
        self.app.save()
        if status == rules.STATUS_SOMEDAY:
            self._open["someday"] = True     # 展开「不急」，否则条目像凭空消失了
        self.refresh()

    def _insert(self, data: Dict[str, Any]) -> None:
        now = datetime.now()
        item = {
            "id": new_id(self.store.tasks),
            "title": data["title"],
            "due": data.get("due"),
            "due_hint": data.get("due_hint"),
            "notes": data.get("notes") or "",
            "status": data.get("status") or rules.STATUS_PENDING,
            "created_at": rules.to_iso(now),
            "updated_at": rules.to_iso(now),
            "completed_at": None,
            "source": data.get("source") or "手动",
        }
        self.store.tasks.append(item)
        self.app.save()

    # ------------------------------------------------------------------
    def scan_image(self) -> None:
        cfg = self.store.ai
        if not all((cfg.get("base_url"), cfg.get("model"), cfg.get("api_key"))):
            messagebox.showinfo(
                "还没有配 AI 接口",
                "截图识别需要多模态模型。\n\n"
                "到「设置 · AI 接口」填一次接口地址、模型名和 API Key 即可，"
                "全程序只有这一处配置，填完喝水提醒那边也能直接生成鼓励语。",
                parent=self)
            self.app.goto("settings")
            return
        if self._busy:
            return
        path = filedialog.askopenfilename(
            title="选择课表 / 通知截图",
            filetypes=[("图片", "*.png *.jpg *.jpeg *.webp *.bmp"), ("全部文件", "*.*")],
            parent=self)
        if not path:
            return
        self._busy = True
        self.btn_scan.set_text("识别中…")
        self.btn_scan.set_enabled(False)

        box: Dict[str, Any] = {}

        def work() -> None:
            try:
                drafts = parser.parse_image(path, dict(cfg))
                box["result"] = (drafts, None)
            except parser.ParseError as exc:
                box["result"] = ([], str(exc))
            except Exception as exc:                      # 兜底，别让线程静默死掉
                box["result"] = ([], "{}: {}".format(type(exc).__name__, exc))

        def poll() -> None:
            if "result" not in box:
                self.after(250, poll)
                return
            drafts, err = box["result"]
            self._parsed(drafts, err)

        threading.Thread(target=work, daemon=True).start()
        self.after(250, poll)

    def _parsed(self, drafts: List[Dict[str, Any]], err: Optional[str]) -> None:
        self._busy = False
        self.btn_scan.set_text("截图识别")
        self.btn_scan.set_enabled(True)
        if err:
            messagebox.showerror("识别失败", err, parent=self)
            return
        if not drafts:
            messagebox.showinfo("没有识别到日程",
                                "图里没有找到明确的时间或待办，可以手动新增一条。", parent=self)
            return
        dlg = DraftDialog(self, drafts)
        self.wait_window(dlg)
        if not dlg.chosen:
            return
        for draft in dlg.chosen:
            self._insert(draft)
        self.app.save()
        self.app.flash = "已加入 {} 条日程".format(len(dlg.chosen))
        self.refresh()

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        self.rebuild()


# --------------------------------------------------------------------------
class ItemDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, item: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(master)
        datepicker.set_theme(t.p)
        self.result: Optional[Dict[str, Any]] = None
        self._item = dict(item or {})
        self.title("编辑日程" if item else "新增日程")
        self.configure(bg=t.p["card"], padx=20, pady=16)
        self.resizable(False, False)
        self.transient(master)

        self.v_title = tk.StringVar(value=self._item.get("title", ""))
        self.v_hint = tk.StringVar(value=self._item.get("due_hint") or "")
        self.v_notes = tk.StringVar(value=self._item.get("notes") or "")
        self.v_someday = tk.BooleanVar(value=self._item.get("status") == rules.STATUS_SOMEDAY)
        self.v_nodue = tk.BooleanVar(value=bool(item) and not self._item.get("due"))

        self._label("标题")
        entry = tk.Entry(self, textvariable=self.v_title, font=t.f(11), width=36,
                         bg=t.p["card_alt"], fg=t.p["text"], relief="flat", bd=0,
                         insertbackground=t.p["text"], highlightthickness=1,
                         highlightbackground=t.p["line"], highlightcolor=t.p["primary"])
        entry.pack(fill="x", ipady=6)
        entry.focus_set()

        self._label("截止时间")
        line = tk.Frame(self, bg=t.p["card"])
        line.pack(fill="x")
        self.f_due = datepicker.DueField(line, value=rules.parse_dt(self._item.get("due")),
                                         bg=t.p["card"])
        self.f_due.pack(side="left")
        self._check(line, "不设时间", self.v_nodue, self._toggle_due)

        tk.Label(self, text="点一下选日期和时间；不选也能存，先落到「待设时间」区",
                 bg=t.p["card"], fg=t.p["faint"], font=t.f(8.5), anchor="w",
                 justify="left", wraplength=t.grow(420)).pack(anchor="w", pady=(4, 8))

        if self._item.get("due_hint"):
            self._label("图上原文")
            tk.Entry(self, textvariable=self.v_hint, font=t.f(9), width=36,
                     bg=t.p["card_alt"], fg=t.p["muted"], relief="flat", bd=0,
                     insertbackground=t.p["text"], highlightthickness=1,
                         highlightbackground=t.p["line"], highlightcolor=t.p["primary"]).pack(fill="x", ipady=5)

        self._label("备注")
        tk.Entry(self, textvariable=self.v_notes, font=t.f(10), width=36,
                 bg=t.p["card_alt"], fg=t.p["text"], relief="flat", bd=0,
                 insertbackground=t.p["text"], highlightthickness=1,
                         highlightbackground=t.p["line"], highlightcolor=t.p["primary"]).pack(fill="x", ipady=6)

        self._check(self, "标记为「不急」，不参与时间排序", self.v_someday)

        btns = tk.Frame(self, bg=t.p["card"])
        btns.pack(fill="x", pady=(14, 0))
        Pill(btns, "保存", command=self._save, kind="primary", size=10, padx=18, pady=7,
             bg=t.p["card"]).pack(side="right")
        Pill(btns, "取消", command=self.destroy, kind="ghost", size=10, padx=14, pady=7,
             bg=t.p["card"]).pack(side="right", padx=(0, 8))

        self._toggle_due()
        self.bind("<Return>", lambda e: self._save())
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        self.geometry("{}x{}+{}+{}".format(w, h, (self.winfo_screenwidth() - w) // 2,
                                           (self.winfo_screenheight() - h) // 3))

    def _label(self, text: str) -> None:
        tk.Label(self, text=text, bg=t.p["card"], fg=t.p["muted"], font=t.f(8.8),
                 anchor="w").pack(anchor="w", pady=(8, 3))

    def _check(self, parent: tk.Misc, text: str, var: tk.BooleanVar,
               command=None) -> None:
        cb = tk.Checkbutton(parent, text=text, variable=var, font=t.f(9),
                            bg=t.p["card"], fg=t.p["muted"], activebackground=t.p["card"],
                            activeforeground=t.p["text"], selectcolor=t.p["card_alt"],
                            bd=0, highlightthickness=0, cursor="hand2",
                            command=command)
        if parent is self:                       # 单独一行
            cb.pack(anchor="w", pady=(8, 0))
        else:                                    # 跟日期控件同一行
            cb.pack(side="left", padx=(8, 0))

    def _toggle_due(self) -> None:
        self.f_due.set_enabled(not self.v_nodue.get())

    def _save(self) -> None:
        title = self.v_title.get().strip()
        if not title:
            messagebox.showwarning("还差一点", "标题不能为空。", parent=self)
            return
        due = None if self.v_nodue.get() else self.f_due.get()
        self.result = {
            "title": title,
            "due": rules.to_iso(due),
            "due_hint": self.v_hint.get().strip() or None,
            "notes": self.v_notes.get().strip(),
            "status": rules.apply_someday(self._item.get("status"),
                                          bool(self.v_someday.get())),
        }
        self.destroy()


# --------------------------------------------------------------------------
class DraftDialog(tk.Toplevel):
    """识别结果逐条确认——模型给的日期不一定对，必须让人过一眼。"""

    def __init__(self, master: tk.Misc, drafts: List[Dict[str, Any]]) -> None:
        super().__init__(master)
        self.chosen: List[Dict[str, Any]] = []
        self._items: List[Dict[str, Any]] = list(drafts)
        self.title("确认识别结果")
        self.configure(bg=t.p["card"], padx=18, pady=14)
        self.transient(master)

        tk.Label(self, text="识别到 {} 条，确认后才会写进日程".format(len(drafts)),
                 bg=t.p["card"], fg=t.p["text"], font=t.f(11, "bold"), anchor="w"
                 ).pack(fill="x")
        tk.Label(self, text="低置信度的条目建议先改一下时间再保存",
                 bg=t.p["card"], fg=t.p["muted"], font=t.f(8.8), anchor="w"
                 ).pack(fill="x", pady=(2, 10))

        self.vars: List[tk.BooleanVar] = []
        for draft in drafts:
            row = tk.Frame(self, bg=t.p["card_alt"])
            row.pack(fill="x", pady=(0, 6))
            var = tk.BooleanVar(value=draft.get("confidence", 0) >= 0.4)
            self.vars.append(var)
            tk.Checkbutton(row, variable=var, bg=t.p["card_alt"],
                           activebackground=t.p["card_alt"], selectcolor=t.p["card"],
                           bd=0, highlightthickness=0).pack(side="left", padx=(6, 0))
            box = tk.Frame(row, bg=t.p["card_alt"])
            box.pack(side="left", fill="x", expand=True, padx=(4, 10), pady=7)
            tk.Label(box, text=str(draft.get("title") or ""), bg=t.p["card_alt"],
                     fg=t.p["text"], font=t.f(9.8, "bold"), anchor="w",
                     justify="left", wraplength=t.grow(380)).pack(anchor="w")
            bits = []
            if draft.get("due"):
                bits.append(str(draft["due"]).replace("T", " ")[:16])
            elif draft.get("due_hint"):
                bits.append("原文：" + str(draft["due_hint"]))
            else:
                bits.append("未识别到时间")
            bits.append("把握 {:.0%}".format(float(draft.get("confidence") or 0)))
            tk.Label(box, text=" · ".join(bits), bg=t.p["card_alt"], fg=t.p["muted"],
                     font=t.f(8.5), anchor="w").pack(anchor="w", pady=(2, 0))

        btns = tk.Frame(self, bg=t.p["card"])
        btns.pack(fill="x", pady=(10, 0))
        Pill(btns, "全部加入", command=self._ok, kind="primary", size=9.5, padx=14, pady=6,
             bg=t.p["card"]).pack(side="right")
        Pill(btns, "取消", command=self.destroy, kind="ghost", size=9.5, padx=12, pady=6,
             bg=t.p["card"]).pack(side="right", padx=(0, 8))

        self.update_idletasks()
        w, h = max(440, self.winfo_reqwidth()), self.winfo_reqheight()
        self.geometry("{}x{}+{}+{}".format(w, h, (self.winfo_screenwidth() - w) // 2,
                                           (self.winfo_screenheight() - h) // 3))
        self.bind("<Escape>", lambda e: self.destroy())

    def _ok(self) -> None:
        self.chosen = [d for d, v in zip(self._items, self.vars) if v.get()]
        self.destroy()
