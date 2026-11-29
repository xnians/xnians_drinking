# -*- coding: utf-8 -*-
"""page_course.py —— 课表

三块内容：
    今天    今天要上的课，带"正在上 / 下课了 / 还有几分钟"
    周课表  七列 × 节次的自绘网格，点空格加课、点色块改课
    学期    第 1 周的周一、总周数、作息表

导入有三条路：截一张课表图让多模态模型认（「识图导入」）、选 WakeUp 课程表的
JSON（格式见 course.py 顶部）、以及点格子手动加。前两条都要过一遍确认框——
模型和别人的导出都可能错，课表错一节就是走错教室。

教务系统常常只给"能看不能导"的网页，所以识图才是主路径；JSON 那条留着，
既能从别的同学那儿拿课表，也能把自己这份原样导回去。
"""

from __future__ import annotations

import json
import threading
import tkinter as tk
from datetime import date, datetime
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any, Dict, List, Optional

from . import course, parser
from .page_base import BasePage, Card, card_title, page_title
from .theme import t
from .widgets import Pill, ScrollFrame, Stepper, round_rect

# 课程块配色：同一门课永远是同一个颜色，扫一眼就能分出是哪门。
# 深色主题单独一组，浅底深字在深色卡片上会糊成一片。
_L_BG = ("#E9F1FE", "#E3F6F0", "#FDF2E0", "#EDE9FE", "#FDEBEA", "#E7F5FA", "#F1EFF7", "#EAF2E6")
_L_FG = ("#2563EB", "#1E9A78", "#B9771F", "#6D5BD0", "#C2403D", "#2B87A8", "#6C5CE7", "#4C7A3F")
_D_BG = ("#1C2B41", "#15322B", "#332818", "#262243", "#372224", "#16303A", "#26243C", "#1F2E24")
_D_FG = ("#8FB8FF", "#5FD8B4", "#E9B863", "#A99BF0", "#F0908E", "#6FC3DE", "#A79BEE", "#8FBF7A")


def course_color(name: str) -> tuple:
    idx = 0
    for ch in str(name or "?"):
        idx = (idx * 131 + ord(ch)) % 9973
    idx %= 8
    return (_D_BG[idx], _D_FG[idx]) if t.dark else (_L_BG[idx], _L_FG[idx])


class CoursePage(BasePage):
    title = "课表"
    subtitle = "周课表、下节课倒计时，能把课直接塞进日程提醒"

    def build(self) -> None:
        wrap = tk.Frame(self.body, bg=t.p["bg"])
        wrap.pack(fill="both", expand=True, padx=2, pady=(2, 18))
        self._busy = False

        data = self.store.course
        # 第一次打开就把"本周一"定成第 1 周，否则周次永远停在第 1 周，单双周都不生效
        if not data.get("semester_start"):
            data["semester_start"] = course.semester_start(data).isoformat()
            self.store.save()

        week = course.week_no(data)
        head = tk.Frame(wrap, bg=t.p["bg"])
        head.pack(fill="x")
        page_title(head, "课表", "第 {} 周 · 共 {} 周 · {}".format(
            week, course.total_weeks(data), data.get("table_name") or "我的课表")
        ).pack(side="left")
        Pill(head, "添加课程", command=self.add_item, kind="primary", size=9,
             padx=14, pady=6, bg=t.p["bg"]).pack(side="right")
        Pill(head, "导入文件", command=self.import_file, kind="ghost", size=9,
             padx=12, pady=6, bg=t.p["bg"]).pack(side="right", padx=(0, 8))
        self.btn_scan = Pill(head, "识图导入", command=self.scan_image, kind="soft", size=9,
                            padx=12, pady=6, bg=t.p["bg"])
        self.btn_scan.pack(side="right", padx=(0, 8))

        self._today(wrap, data)
        self._board(wrap)
        self._terms(wrap, data)

    # ------------------------------------------------------------------ 今天
    def _today(self, parent: tk.Misc, data: Dict[str, Any]) -> None:
        card = Card(parent, pad=18)
        card.pack(fill="x", pady=(14, 0))
        body = card.body
        now = datetime.now()
        today = now.date()
        items = course.day_items(data, today)
        cur, nxt = course.current_next(data, now)

        row = tk.Frame(body, bg=t.p["card"])
        row.pack(fill="x")
        note = "第 {} 周".format(course.week_no(data, today))
        if items:
            note += " · {} 门课".format(len(items))
        card_title(row, "今天 · {}".format(course.DAYS[today.weekday()]), note).pack(side="left")

        if cur is not None:
            left_min = self._left_minutes(cur, data, now)
            hint = "正在上《{}》".format(cur.get("name")) + (
                " · 还有 {} 分钟".format(left_min) if left_min > 0 else "")
            tone = t.p["mint"]
        elif nxt is not None:
            wait = self._wait_minutes(nxt, data, now)
            hint = "下节课《{}》· 还有 {}".format(
                nxt.get("name"),
                "{} 分钟".format(wait) if wait < 60 else "{} 小时 {} 分".format(wait // 60, wait % 60))
            tone = t.p["primary"]
        else:
            hint, tone = ("今天的课上完了" if items else ""), t.p["faint"]
        if hint:
            tk.Label(row, text=hint, bg=t.p["card"], fg=tone,
                     font=t.f(9.2, "bold")).pack(side="right")

        if not items:
            box = tk.Frame(body, bg=t.p["card"])
            box.pack(fill="x", pady=(12, 2))
            tk.Label(box, text="没课的一天，适合把欠下的任务清一清。"
                               "要加课点右上角「添加课程」；有课表截图就点「识图导入」，"
                               "WakeUp 导出的文件走「导入文件」。",
                     bg=t.p["card"], fg=t.p["muted"], font=t.f(9), anchor="w",
                     justify="left", wraplength=t.grow(700)).pack(fill="x")
            return

        slots = course.slots_of(data)
        now_min = now.hour * 60 + now.minute
        for item in items:
            start, end, s_hm, e_hm = course.item_span(item, slots)
            line = tk.Frame(body, bg=t.p["card"])
            line.pack(fill="x", pady=(11, 0))

            # 时间列不要固定宽度：字体跟着 ui 放大后会不够，"11:30" 会被挤成 1px
            col = tk.Frame(line, bg=t.p["card"])
            col.pack(side="left")
            tk.Label(col, text=s_hm, bg=t.p["card"], fg=t.p["text"],
                     font=t.f(9.6, "bold"), anchor="w").pack(anchor="w")
            tk.Label(col, text=e_hm, bg=t.p["card"], fg=t.p["faint"],
                     font=t.f(8.2), anchor="w").pack(anchor="w")

            bg, fg = course_color(item.get("name"))
            tk.Frame(line, bg=fg, width=3).pack(side="left", fill="y", padx=(6, 10))

            mid = tk.Frame(line, bg=t.p["card"])
            mid.pack(side="left", fill="x", expand=True)
            tk.Label(mid, text=item.get("name"), bg=t.p["card"], fg=t.p["text"],
                     font=t.f(10.6, "bold"), anchor="w").pack(anchor="w")
            bits = ["第 {}–{} 节".format(item.get("start"), item.get("end"))]
            for key in ("room", "teacher"):
                if item.get(key):
                    bits.append(str(item[key]))
            tk.Label(mid, text=" · ".join(bits), bg=t.p["card"], fg=t.p["muted"],
                     font=t.f(8.6), anchor="w").pack(anchor="w")

            if end <= now_min:
                label, tone = "已下课", t.p["faint"]
            elif start <= now_min:
                label, tone = "上课中", t.p["mint"]
            else:
                label, tone = "待上", t.p["primary"]
            tk.Label(line, text=label, bg=t.p["card"], fg=tone,
                     font=t.f(8.8, "bold")).pack(side="right", padx=(10, 0))

    @staticmethod
    def _left_minutes(item: Dict[str, Any], data: Dict[str, Any], now: datetime) -> int:
        _s, end, _sh, _eh = course.item_span(item, course.slots_of(data))
        return max(0, end - (now.hour * 60 + now.minute))

    @staticmethod
    def _wait_minutes(item: Dict[str, Any], data: Dict[str, Any], now: datetime) -> int:
        start, _e, _s, _h = course.item_span(item, course.slots_of(data))
        return max(0, start - (now.hour * 60 + now.minute))

    # ---------------------------------------------------------------- 周课表
    def _board(self, parent: tk.Misc) -> None:
        card = Card(parent, pad=14)
        card.pack(fill="x", pady=(12, 0))
        card_title(card.body, "周课表", "点空白格加课，点课程块改").pack(fill="x")
        self.board = WeekBoard(card.body, self)
        self.board.pack(fill="x", pady=(8, 0))

    # ---------------------------------------------------------------- 学期
    def _terms(self, parent: tk.Misc, data: Dict[str, Any]) -> None:
        card = Card(parent, pad=18)
        card.pack(fill="x", pady=(12, 0))
        body = card.body
        card_title(body, "学期与作息", "第 1 周的周一决定「现在是第几周」").pack(fill="x")

        row = tk.Frame(body, bg=t.p["card"])
        row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text="第 1 周周一", bg=t.p["card"], fg=t.p["muted"],
                 font=t.f(9)).pack(side="left")
        self.v_start = tk.StringVar(value=str(data.get("semester_start") or ""))
        entry = tk.Entry(row, textvariable=self.v_start, width=12, font=t.f(9.5),
                         bg=t.p["card_alt"], fg=t.p["text"], relief="flat", bd=0,
                         insertbackground=t.p["text"], highlightthickness=1,
                         highlightbackground=t.p["line"], highlightcolor=t.p["primary"],
                         justify="center")
        entry.pack(side="left", ipady=4, padx=(8, 10))
        entry.bind("<Return>", lambda e: self._save_terms())

        tk.Label(row, text="总周数", bg=t.p["card"], fg=t.p["muted"],
                 font=t.f(9)).pack(side="left", padx=(4, 0))
        self._weeks = course.total_weeks(data)
        self.lb_weeks = tk.Label(row, text=str(self._weeks), bg=t.p["card"], fg=t.p["text"],
                                 font=t.f(10, "bold"), width=3)
        Pill(row, "−", command=lambda: self._step_weeks(-1), kind="ghost", size=9,
             padx=7, pady=2, bg=t.p["card"]).pack(side="left", padx=(6, 2))
        self.lb_weeks.pack(side="left")
        Pill(row, "+", command=lambda: self._step_weeks(1), kind="ghost", size=9,
             padx=7, pady=2, bg=t.p["card"]).pack(side="left", padx=(2, 4))
        tk.Label(row, text="周", bg=t.p["card"], fg=t.p["faint"],
                 font=t.f(8.5)).pack(side="left")

        Pill(row, "保存", command=self._save_terms, kind="soft", size=9, padx=12, pady=4,
             bg=t.p["card"]).pack(side="left", padx=(14, 0))

        row2 = tk.Frame(body, bg=t.p["card"])
        row2.pack(fill="x", pady=(12, 0))
        Pill(row2, "编辑作息", command=self.edit_slots, kind="ghost", size=9, padx=12, pady=4,
             bg=t.p["card"]).pack(side="left")
        Pill(row2, "导出课表", command=self.export_file, kind="ghost", size=9, padx=12, pady=4,
             bg=t.p["card"]).pack(side="left", padx=(8, 0))
        if data.get("items"):
            Pill(row2, "清空课表", command=self.clear_all, kind="ghost", size=9, padx=12,
                 pady=4, bg=t.p["card"]).pack(side="left", padx=(8, 0))
        tk.Label(row2, text="作息改了之后所有课程跟着变，不用逐门改",
                 bg=t.p["card"], fg=t.p["faint"], font=t.f(8.3)).pack(side="left", padx=(12, 0))

        # 上课提醒：直接读课表，不往日程表里塞几十条"上课"
        row3 = tk.Frame(body, bg=t.p["card"])
        row3.pack(fill="x", pady=(11, 0))
        rcfg = data.get("remind") or {}
        on = bool(rcfg.get("enabled", True))
        tk.Label(row3, text="上课提醒", bg=t.p["card"], fg=t.p["text"],
                 font=t.f(9, "bold")).pack(side="left")
        self.pill_remind = Pill(row3, "已开启" if on else "已关闭",
                                command=self.toggle_course_remind,
                                kind="primary" if on else "ghost", size=8.6, padx=10,
                                pady=3, bg=t.p["card"])
        self.pill_remind.pack(side="left", padx=(8, 12))
        tk.Label(row3, text="提前", bg=t.p["card"], fg=t.p["muted"],
                 font=t.f(9)).pack(side="left")
        self.sp_advance = Stepper(row3, max(5, int(rcfg.get("advance_min", 30) or 30)),
                                  5, 120, self._step_advance, step=5)
        self.sp_advance.pack(side="left", padx=(6, 4))
        tk.Label(row3, text="分钟", bg=t.p["card"], fg=t.p["muted"],
                 font=t.f(9)).pack(side="left")
        tk.Label(row3, text="到点前弹一次，不用逐门加进日程",
                 bg=t.p["card"], fg=t.p["faint"], font=t.f(8.3)).pack(side="left", padx=(12, 0))

    def toggle_course_remind(self) -> None:
        cfg = self.store.course.setdefault("remind", {})
        on = not bool(cfg.get("enabled", True))
        cfg["enabled"] = on
        self.store.save()
        # 只换这颗按钮的样式，不重建整页：重建会闪、还会把滚动位置弹回顶部
        self.pill_remind.set_text("已开启" if on else "已关闭")
        self.pill_remind.set_kind("primary" if on else "ghost")
        self.app.flash = ("上课提醒已开启，每节课提前 {} 分钟".format(cfg.get("advance_min", 30))
                          if on else "上课提醒已关闭")

    def _step_advance(self, delta: int) -> None:
        cfg = self.store.course.setdefault("remind", {})
        value = max(5, min(120, int(cfg.get("advance_min", 30) or 30) + delta))
        cfg["advance_min"] = value
        self.store.save()
        self.sp_advance.set(value)
        self.app.flash = "上课前 {} 分钟提醒".format(value)

    def _step_weeks(self, delta: int) -> None:
        self._weeks = max(1, min(30, self._weeks + delta))
        self.lb_weeks.configure(text=str(self._weeks))
        self.store.course["total_weeks"] = self._weeks
        self.store.save()
        self.refresh()

    def _save_terms(self) -> None:
        text = self.v_start.get().strip()
        self.store.course["total_weeks"] = self._weeks
        if text:
            got = course._parse_date(text)
            if got is None:
                messagebox.showwarning("日期看不懂",
                                       "写成 2026-09-07 这样，或者留空用本周一。", parent=self)
                return
            self.store.course["semester_start"] = got.isoformat()
        else:
            self.store.course["semester_start"] = ""
        self.store.save()
        self.app.flash = "学期设置已保存"
        self.refresh()

    # ---------------------------------------------------------------- 操作
    def edit_slots(self) -> None:
        dlg = SlotDialog(self, course.slots_of(self.store.course))
        self.wait_window(dlg)
        if dlg.result:
            self.store.course["slots"] = dlg.result
            self.store.save()
            self.app.flash = "作息表已更新"
            self.refresh()

    def add_item(self, day: int = 0, start: int = 1) -> None:
        dlg = CourseDialog(self, self.store.course,
                           day=day or date.today().isoweekday(), start=start)
        self.wait_window(dlg)
        if dlg.remove:
            return
        if dlg.result is None:
            return
        items = self.store.course["items"]
        dlg.result["id"] = course.new_id(items)
        items.append(dlg.result)
        self.store.save()
        self.app.flash = "已加课：{}".format(dlg.result["name"])
        self.refresh()
        if dlg.to_task:
            self._to_task(dlg.result)

    def edit_item(self, item: Dict[str, Any]) -> None:
        dlg = CourseDialog(self, self.store.course, item=item)
        self.wait_window(dlg)
        items = self.store.course["items"]
        idx = next((i for i, it in enumerate(items) if it.get("id") == item.get("id")), None)
        if dlg.remove:
            if idx is not None:
                items.pop(idx)
                self.store.save()
                self.app.flash = "已删除：{}".format(item.get("name"))
                self.refresh()
            return
        if dlg.result is None or idx is None:
            return
        merged = dict(items[idx])
        merged.update(dlg.result)
        items[idx] = merged
        self.store.save()
        self.refresh()
        if dlg.to_task:
            self._to_task(merged)

    def _to_task(self, item: Dict[str, Any]) -> None:
        draft = course.to_task(item, self.store.course)
        if draft is None:
            self.app.flash = "这门课已经结课了"
            self.refresh()
            return
        for existing in self.store.tasks:
            if (existing.get("title") == draft["title"]
                    and str(existing.get("due") or "")[:16] == draft["due"]):
                self.app.flash = "这条上课日程已经在日程表里了"
                self.refresh()
                return
        now = datetime.now()
        self.store.tasks.append({
            "id": "k-{}-{:04d}".format(now.strftime("%Y%m%d"), len(self.store.tasks) + 1),
            "title": draft["title"],
            "due": draft["due"],
            "due_hint": draft.get("due_hint"),
            "notes": draft.get("notes") or "",
            "status": "pending",
            "created_at": now.strftime("%Y-%m-%dT%H:%M:%S"),
            "updated_at": now.strftime("%Y-%m-%dT%H:%M:%S"),
            "completed_at": None,
            "source": "课表",
        })
        self.store.save()
        self.app.flash = "已加入日程 · {} 会提前提醒".format(draft["due"][5:])
        self.refresh()

    # ---------------------------------------------------------------- 导入导出
    def scan_image(self) -> None:
        """截图 → 多模态模型 → 确认 → 入库。

        走后台线程：识别一张课表要十几秒，主线程卡住的话窗口会变成"未响应"，
        用户以为崩了就关掉。轮询的写法和日程页的截图识别保持一致。
        """
        cfg = self.store.ai
        if not all((cfg.get("base_url"), cfg.get("model"), cfg.get("api_key"))):
            messagebox.showinfo(
                "还没有配 AI 接口",
                "识图导入需要多模态模型。\n\n"
                "到「设置 · AI 接口」填一次接口地址、模型名和 API Key（全程序只有这一处），"
                "填完点「测试连接」，确认它真能读图再回来。",
                parent=self)
            self.app.goto("settings")
            return
        if self._busy:
            return
        path = filedialog.askopenfilename(
            title="选择课表截图",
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
                rows = parser.parse_json_image(path, dict(cfg), course.SCHEDULE_PROMPT)
                box["result"] = (rows, None)
            except parser.ParseError as exc:
                box["result"] = ([], str(exc))
            except Exception as exc:                 # 兜底，别让线程静默死掉
                box["result"] = ([], "{}: {}".format(type(exc).__name__, exc))

        def poll() -> None:
            try:
                if not self.winfo_exists():      # 识别途中窗口被重建，别往死控件上写
                    return
                if "result" not in box:
                    self.after(250, poll)
                    return
            except tk.TclError:
                return
            rows, err = box["result"]
            self._scanned(rows, err)

        threading.Thread(target=work, daemon=True).start()
        self.after(250, poll)

    def _scanned(self, rows: List[Dict[str, Any]], err: Optional[str]) -> None:
        self._busy = False
        self.btn_scan.set_text("识图导入")
        self.btn_scan.set_enabled(True)
        if err:
            messagebox.showerror("识别失败", err, parent=self)
            return
        try:
            items = course.from_model(rows)
        except Exception as exc:
            messagebox.showerror("识别失败", "结果看不懂：{}".format(exc), parent=self)
            return
        if not items:
            messagebox.showinfo(
                "没有识别到课程",
                "图里没找到课程格子。换一张更清楚的整屏截图（别只截一半），"
                "或者直接在周课表上点格子手动加。", parent=self)
            return
        dlg = CourseScanDialog(self, items)
        self.wait_window(dlg)
        if not dlg.chosen:
            return
        added, updated = self._merge(dlg.chosen)
        self.app.flash = "识图导入：新增 {} 门，更新 {} 门".format(added, updated)
        self.refresh()

    def _merge(self, items: List[Dict[str, Any]]) -> tuple:
        """按「课程名 + 星期 + 起止节」去重后写入，返回 (新增, 更新)。

        ident 规则和 WakeUp 导入共用一份：同一个格子重复识别不会变成两条课。
        """
        bucket = self.store.course["items"]
        added = updated = 0
        for item in items:
            # confidence 只服务于确认对话框，不该落到 data.json 里
            item = {k: v for k, v in item.items() if k != "confidence"}
            same = next((x for x in bucket
                         if x.get("name") == item["name"] and x.get("day") == item["day"]
                         and x.get("start") == item["start"] and x.get("end") == item["end"]),
                        None)
            if same is not None:
                same.update({k: v for k, v in item.items() if k != "id"})
                updated += 1
            else:
                item["id"] = course.new_id(bucket)
                bucket.append(item)
                added += 1
        self.store.save()
        return added, updated

    def import_file(self) -> None:
        path = filedialog.askopenfilename(
            title="选择 WakeUp 课程表导出",
            filetypes=[("课表 JSON", "*.json *.wakeup_schedule"), ("全部文件", "*.*")],
            parent=self)
        if not path:
            return
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
            items, meta = course.parse_wakeup(raw)
        except (OSError, ValueError) as exc:
            messagebox.showerror("导入失败", "{}".format(exc), parent=self)
            return

        target = self.store.course
        if meta.get("table_name"):
            target["table_name"] = str(meta["table_name"])[:20]
        if meta.get("semester_start") and course._parse_date(meta["semester_start"]):
            target["semester_start"] = course._parse_date(meta["semester_start"]).isoformat()
        if meta.get("total_weeks"):
            try:
                target["total_weeks"] = max(1, min(30, int(meta["total_weeks"])))
            except (TypeError, ValueError):
                pass

        added, updated = self._merge(items)
        self.app.flash = "导入完成：新增 {} 门，更新 {} 门".format(added, updated)
        self.refresh()

    def export_file(self) -> None:
        rows = course.export_wakeup(self.store.course)
        if not rows:
            messagebox.showinfo("还没有课", "先添加或导入几门课再导出。", parent=self)
            return
        path = filedialog.asksaveasfilename(
            title="导出课程表", defaultextension=".json",
            initialfile="wakeup-课表.json", filetypes=[("课表 JSON", "*.json")], parent=self)
        if not path:
            return
        try:
            Path(path).write_text(json.dumps(rows, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("导出失败", "{}".format(exc), parent=self)
            return
        self.app.flash = "已导出 {} 条课程记录".format(len(rows))
        self.refresh()

    def clear_all(self) -> None:
        if not messagebox.askyesno("清空课表", "所有课程都会删掉，作息和学期设置保留。继续？",
                                   parent=self):
            return
        self.store.course["items"] = []
        self.store.save()
        self.refresh()

    def refresh(self) -> None:
        self.rebuild()


# --------------------------------------------------------------------------
class WeekBoard(tk.Canvas):
    """七列 × 节次的自绘网格。整块重画而不是增量更新——一周最多几十门课，
    重画一次几毫秒，省得维护一堆 item id。"""

    def __init__(self, master: tk.Misc, page: CoursePage) -> None:
        super().__init__(master, height=t.grow(360), bg=t.p["card"],
                         highlightthickness=0, bd=0)
        self.page = page
        self._blocks: List[tuple] = []
        self._geom = (0, 0, 0, 0)          # left, col_w, head_h, row_h
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", self._click)

    def redraw(self) -> None:
        self.delete("all")
        self._blocks = []
        data = self.page.store.course
        slots = course.slots_of(data)
        width = self.winfo_width()
        if width < 80:
            return
        p = t.p
        left = t.px(34)
        head_h = t.px(30)
        row_h = t.grow(38)
        rows = len(slots)
        height = head_h + rows * row_h + t.px(6)
        if abs(int(self.cget("height")) - height) > 2:
            self.configure(height=height)
        col_w = (width - left) / 7.0
        self._geom = (left, col_w, head_h, row_h)

        today = date.today().isoweekday()
        week = course.week_no(data)

        # 今天那一列先铺一层淡底，免得课程块撞在一起看不出是哪天
        round_rect(self, left + (today - 1) * col_w + 1, head_h,
                   left + today * col_w - 1, height - t.px(6), t.px(8),
                   p["primary_soft"])

        for i in range(7):
            cx = left + col_w * (i + 0.5)
            is_today = i + 1 == today
            self.create_text(cx, head_h / 2, text=course.DAYS[i],
                             font=t.f(9 if is_today else 8.8, "bold" if is_today else "normal"),
                             fill=p["primary"] if is_today else p["muted"])

        for r in range(rows):
            y = head_h + r * row_h
            self.create_line(left, y, width, y, fill=p["line"])
            self.create_text(left / 2, y + row_h / 2, text=str(slots[r]["node"]),
                             font=t.f(7.6), fill=p["faint"])
        for i in range(8):
            x = left + i * col_w
            if i:
                self.create_line(x, head_h, x, height - t.px(6), fill=p["line"], dash=(1, 4))
            else:
                self.create_line(x, head_h, x, height - t.px(6), fill=p["line"])
        self.create_line(left, height - t.px(6), width, height - t.px(6), fill=p["line"])

        for item in data.get("items") or []:
            if not course.active(item, week):
                continue
            day = int(item.get("day") or 0)
            if not 1 <= day <= 7:
                continue
            first = int(item.get("start") or 1)
            last = int(item.get("end") or first)
            x1 = left + (day - 1) * col_w + 3
            x2 = left + day * col_w - 3
            y1 = head_h + (first - 1) * row_h + 3
            y2 = head_h + last * row_h - 3
            bg, fg = course_color(item.get("name"))
            round_rect(self, x1, y1, x2, y2, t.px(7), bg)

            name = str(item.get("name") or "")
            one_slot = last - first == 0
            if one_slot and len(name) > 7:
                name = name[:6] + "…"
            self.create_text(x1 + 7, y1 + 6, text=name, anchor="nw", width=x2 - x1 - 12,
                             font=t.f(8.4, "bold"), fill=fg)
            room = str(item.get("room") or "")
            if room and (y2 - y1) > row_h * 0.9:
                self.create_text(x1 + 7, y2 - 5, text=room, anchor="sw",
                                 width=x2 - x1 - 12, font=t.f(7.4), fill=fg)
            self._blocks.append((x1, y1, x2, y2, item))

    def _click(self, event) -> None:
        for x1, y1, x2, y2, item in self._blocks:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                self.page.edit_item(item)
                return
        left, col_w, head_h, row_h = self._geom
        if not col_w or event.x < left or event.y < head_h:
            return
        day = int((event.x - left) // col_w) + 1
        node = int((event.y - head_h) // row_h) + 1
        slots = course.slots_of(self.page.store.course)
        self.page.add_item(day=min(7, day), start=min(len(slots), max(1, node)))


# --------------------------------------------------------------------------
class CourseDialog(tk.Toplevel):
    """加课 / 改课。周次接受 "1-16"、"1,3,5"、"1-16单" 三种写法。"""

    def __init__(self, master: tk.Misc, data: Dict[str, Any],
                 item: Optional[Dict[str, Any]] = None, day: int = 1, start: int = 1) -> None:
        super().__init__(master)
        self.result: Optional[Dict[str, Any]] = None
        self.remove = False
        self.to_task = False
        self._item = dict(item or {})
        self._slots = course.slots_of(data)
        self._day = int(self._item.get("day") or day)
        self._start = int(self._item.get("start") or start)
        self._end = int(self._item.get("end") or self._start)

        self.title("编辑课程" if item else "添加课程")
        self.configure(bg=t.p["card"], padx=20, pady=16)
        self.resizable(False, False)
        self.transient(master)

        self.v_name = tk.StringVar(value=str(self._item.get("name") or ""))
        self.v_teacher = tk.StringVar(value=str(self._item.get("teacher") or ""))
        self.v_room = tk.StringVar(value=str(self._item.get("room") or ""))
        weeks = self._item.get("weeks") or list(range(1, 17))
        self.v_weeks = tk.StringVar(value=course_weeks_text(weeks))

        self._label("课程名")
        entry = self._entry(self.v_name)
        entry.focus_set()

        self._label("星期")
        row = tk.Frame(self, bg=t.p["card"])
        row.pack(fill="x")
        self._day_pills = []
        for i, label in enumerate(course.DAY_SHORT):
            pill = Pill(row, "周" + label, command=lambda d=i + 1: self._set_day(d),
                        kind="primary" if i + 1 == self._day else "ghost",
                        size=8.4, padx=8, pady=4, bg=t.p["card"])
            pill.pack(side="left", padx=(0, 4))
            self._day_pills.append(pill)

        self._label("节次")
        row2 = tk.Frame(self, bg=t.p["card"])
        row2.pack(fill="x")
        tk.Label(row2, text="从", bg=t.p["card"], fg=t.p["muted"],
                 font=t.f(9)).pack(side="left")
        self._sp_start = Stepper(row2, self._start, 1, len(self._slots), self._set_start)
        self._sp_start.pack(side="left", padx=(6, 12))
        tk.Label(row2, text="到", bg=t.p["card"], fg=t.p["muted"],
                 font=t.f(9)).pack(side="left")
        self._sp_end = Stepper(row2, self._end, self._start, len(self._slots), self._set_end)
        self._sp_end.pack(side="left", padx=(6, 0))
        self.lb_time = tk.Label(row2, text="", bg=t.p["card"], fg=t.p["faint"], font=t.f(8.4))
        self.lb_time.pack(side="left", padx=(10, 0))
        self._sync_time()

        self._label("周次")
        self._entry(self.v_weeks)
        tk.Label(self, text="支持 1-16 / 1,3,5 / 1-16单 / 1-16双；留空表示每周都上",
                 bg=t.p["card"], fg=t.p["faint"], font=t.f(8.3), anchor="w").pack(
            anchor="w", pady=(4, 0))

        self._label("教室")
        self._entry(self.v_room)
        self._label("老师")
        self._entry(self.v_teacher)

        btns = tk.Frame(self, bg=t.p["card"])
        btns.pack(fill="x", pady=(16, 0))
        Pill(btns, "保存", command=self._save, kind="primary", size=10, padx=18, pady=7,
             bg=t.p["card"]).pack(side="right")
        Pill(btns, "取消", command=self.destroy, kind="ghost", size=10, padx=14, pady=7,
             bg=t.p["card"]).pack(side="right", padx=(0, 8))
        if item:
            Pill(btns, "删除", command=self._delete, kind="ghost", size=10, padx=12, pady=7,
                 bg=t.p["card"]).pack(side="left")

        opts = tk.Frame(self, bg=t.p["card"])
        opts.pack(fill="x", pady=(10, 0))
        Pill(opts, "顺便加进日程，上课前提醒", command=self._save_task, kind="soft", size=8.8,
             padx=12, pady=5, bg=t.p["card"]).pack(side="left")

        self.bind("<Return>", lambda e: self._save())
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        self.geometry("{}x{}+{}+{}".format(
            max(w, t.px(380)), h,
            (self.winfo_screenwidth() - max(w, t.px(380))) // 2,
            max(40, (self.winfo_screenheight() - h) // 3)))

    # ---- 小部件 ----
    def _label(self, text: str) -> None:
        tk.Label(self, text=text, bg=t.p["card"], fg=t.p["muted"], font=t.f(8.8),
                 anchor="w").pack(anchor="w", pady=(9, 3))

    def _entry(self, var: tk.StringVar) -> tk.Entry:
        entry = tk.Entry(self, textvariable=var, font=t.f(10), width=32,
                         bg=t.p["card_alt"], fg=t.p["text"], relief="flat", bd=0,
                         insertbackground=t.p["text"], highlightthickness=1,
                         highlightbackground=t.p["line"], highlightcolor=t.p["primary"])
        entry.pack(fill="x", ipady=6)
        return entry

    def _set_day(self, day: int) -> None:
        self._day = day
        for i, pill in enumerate(self._day_pills):
            pill.set_kind("primary" if i + 1 == day else "ghost")

    def _set_start(self, delta: int) -> None:
        self._start = max(1, min(len(self._slots), self._start + delta))
        self._end = max(self._start, self._end)
        self._sp_start.set(self._start)
        self._sp_end.set_range(self._start, len(self._slots))
        self._sp_end.set(self._end)
        self._sync_time()

    def _set_end(self, delta: int) -> None:
        self._end = max(self._start, min(len(self._slots), self._end + delta))
        self._sp_end.set(self._end)
        self._sync_time()

    def _sync_time(self) -> None:
        table = {s["node"]: s for s in self._slots}
        first = table.get(self._start, {"start": "--:--"})
        last = table.get(self._end, {"end": "--:--"})
        self.lb_time.configure(text="{} – {}".format(first["start"], last["end"]))

    # ---- 结果 ----
    def _collect(self) -> Optional[Dict[str, Any]]:
        name = self.v_name.get().strip()
        if not name:
            messagebox.showwarning("还差一点", "课程名不能为空。", parent=self)
            return None
        weeks = course.parse_weeks(self.v_weeks.get()) or list(range(1, 17))
        return {
            "name": name[:24],
            "teacher": self.v_teacher.get().strip()[:20],
            "room": self.v_room.get().strip()[:24],
            "day": self._day,
            "start": self._start,
            "end": self._end,
            "weeks": weeks,
        }

    def _save(self) -> None:
        data = self._collect()
        if data is None:
            return
        self.result = data
        self.destroy()

    def _save_task(self) -> None:
        data = self._collect()
        if data is None:
            return
        self.result = data
        self.to_task = True
        self.destroy()

    def _delete(self) -> None:
        self.remove = True
        self.destroy()


def course_weeks_text(weeks: List[int]) -> str:
    """[1..16] → "1-16"，[1,3,5] → "1,3,5"，连续段用连字符。"""
    try:
        values = sorted({int(w) for w in weeks if 1 <= int(w) <= 30})
    except (TypeError, ValueError):
        return ""
    if not values:
        return ""
    segs: List[List[int]] = []
    for w in values:
        if segs and w == segs[-1][-1] + 1:
            segs[-1].append(w)
        else:
            segs.append([w])
    return ",".join(str(s[0]) if len(s) == 1 else "{}-{}".format(s[0], s[-1]) for s in segs)


# --------------------------------------------------------------------------
class SlotDialog(tk.Toplevel):
    """作息表：每节几点到几点。一次全改，改完立刻影响所有课程。"""

    def __init__(self, master: tk.Misc, slots: List[Dict[str, Any]]) -> None:
        super().__init__(master)
        self.result: Optional[List[Dict[str, Any]]] = None
        self.title("编辑作息")
        self.configure(bg=t.p["card"], padx=18, pady=14)
        self.resizable(False, False)
        self.transient(master)

        tk.Label(self, text="每节的起止时间", bg=t.p["card"], fg=t.p["text"],
                 font=t.f(11, "bold"), anchor="w").pack(anchor="w")
        tk.Label(self, text="写成 08:00；改完点保存，课表里所有课的时间跟着变",
                 bg=t.p["card"], fg=t.p["faint"], font=t.f(8.4), anchor="w").pack(
            anchor="w", pady=(3, 8))

        grid = tk.Frame(self, bg=t.p["card"])
        grid.pack(fill="x")
        self._fields: List[tuple] = []
        half = (len(slots) + 1) // 2
        for i, slot in enumerate(slots):
            col, row = divmod(i, half)
            cell = tk.Frame(grid, bg=t.p["card"])
            cell.grid(row=row, column=col, sticky="w", padx=(0, t.px(18)), pady=3)
            tk.Label(cell, text="{:>2}".format(slot["node"]), bg=t.p["card"],
                     fg=t.p["muted"], font=t.f(9), width=2).pack(side="left")
            v1 = tk.StringVar(value=slot["start"])
            v2 = tk.StringVar(value=slot["end"])
            for var in (v1, v2):
                e = tk.Entry(cell, textvariable=var, width=6, font=t.f(9),
                             bg=t.p["card_alt"], fg=t.p["text"], relief="flat", bd=0,
                             insertbackground=t.p["text"], highlightthickness=1,
                             highlightbackground=t.p["line"],
                             highlightcolor=t.p["primary"], justify="center")
                e.pack(side="left", ipady=3, padx=(4, 0))
            self._fields.append((slot["node"], v1, v2))

        btns = tk.Frame(self, bg=t.p["card"])
        btns.pack(fill="x", pady=(14, 0))
        Pill(btns, "保存", command=self._save, kind="primary", size=10, padx=18, pady=7,
             bg=t.p["card"]).pack(side="right")
        Pill(btns, "取消", command=self.destroy, kind="ghost", size=10, padx=14, pady=7,
             bg=t.p["card"]).pack(side="right", padx=(0, 8))
        Pill(btns, "恢复默认", command=self._default, kind="ghost", size=9, padx=12, pady=6,
             bg=t.p["card"]).pack(side="left")

        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        self.geometry("{}x{}+{}+{}".format(w, h, (self.winfo_screenwidth() - w) // 2,
                                           max(40, (self.winfo_screenheight() - h) // 4)))

    def _default(self) -> None:
        for (node, v1, v2), row in zip(self._fields, course.DEFAULT_SLOTS):
            v1.set(row[1])
            v2.set(row[2])

    def _save(self) -> None:
        out: List[Dict[str, Any]] = []
        for node, v1, v2 in self._fields:
            a, b = v1.get().strip(), v2.get().strip()
            if not _looks_like_time(a) or not _looks_like_time(b):
                messagebox.showwarning("时间格式不对", "第 {} 节请写成 08:00 这样。".format(node),
                                       parent=self)
                return
            out.append({"node": node, "start": a, "end": b})
        self.result = out
        self.destroy()


def _looks_like_time(text: str) -> bool:
    try:
        hh, mm = text.replace("：", ":").split(":")[:2]
        return 0 <= int(hh) < 24 and 0 <= int(mm) < 60
    except (ValueError, AttributeError):
        return False


# --------------------------------------------------------------------------
def weeks_brief(weeks: List[int]) -> str:
    """周次的口语写法：[1..16] → "1-16 周"，[1,3..15] → "1-15 单周"。"""
    try:
        vals = sorted({int(w) for w in weeks if 1 <= int(w) <= 30})
    except (TypeError, ValueError):
        return ""
    if not vals:
        return "全部周"
    a, b = vals[0], vals[-1]
    span = list(range(a, b + 1))
    if vals == span:
        return "{}-{} 周".format(a, b)
    if vals == span[::2]:
        return "{}-{} {}周".format(a, b, "单" if a % 2 else "双")
    return course_weeks_text(vals) + " 周"


class CourseScanDialog(tk.Toplevel):
    """识图结果逐门确认。

    模型认课表会犯两类错：把单双周拆成两门、把"第3-4节"读成"第3节"。
    所以不直接写库——先摆出来让人扫一眼，勾掉的就不要。
    """

    def __init__(self, master: tk.Misc, items: List[Dict[str, Any]]) -> None:
        super().__init__(master)
        self.chosen: List[Dict[str, Any]] = []
        self._items = list(items)
        self.title("确认识图结果")
        self.configure(bg=t.p["card"], padx=18, pady=14)
        self.transient(master)

        tk.Label(self, text="识别到 {} 门课".format(len(items)), bg=t.p["card"],
                 fg=t.p["text"], font=t.f(11, "bold"), anchor="w").pack(fill="x")
        tk.Label(self, text="勾掉的不会写入；和课表里同名同节次的会覆盖更新，不会重复",
                 bg=t.p["card"], fg=t.p["muted"], font=t.f(8.8), anchor="w").pack(
            fill="x", pady=(2, 8))

        holder = tk.Frame(self, bg=t.p["card"], height=t.grow(260))
        holder.pack(fill="both", expand=True)
        holder.pack_propagate(False)
        sf = ScrollFrame(holder, bg=t.p["card"])
        sf.pack(fill="both", expand=True)

        self.vars: List[tk.BooleanVar] = []
        for item in items:
            conf = float(item.get("confidence", 1.0))
            row = tk.Frame(sf.body, bg=t.p["card_alt"])
            row.pack(fill="x", pady=(0, 6))
            var = tk.BooleanVar(value=conf >= 0.4)
            self.vars.append(var)
            tk.Checkbutton(row, variable=var, bg=t.p["card_alt"],
                           activebackground=t.p["card_alt"], selectcolor=t.p["card"],
                           bd=0, highlightthickness=0).pack(side="left", padx=(6, 0))

            box = tk.Frame(row, bg=t.p["card_alt"])
            box.pack(side="left", fill="x", expand=True, padx=(4, 10), pady=7)
            bg, fg = course_color(item.get("name"))
            tk.Label(box, text=str(item.get("name") or ""), bg=t.p["card_alt"], fg=fg,
                     font=t.f(9.8, "bold"), anchor="w", justify="left",
                     wraplength=t.grow(400)).pack(anchor="w")

            bits = ["{} 第 {}-{} 节".format(course.DAYS[int(item.get("day") or 1) - 1],
                                            item.get("start"), item.get("end")),
                    weeks_brief(item.get("weeks") or [])]
            for extra in (item.get("room"), item.get("teacher")):
                if extra:
                    bits.append(str(extra))
            if conf < 0.6:
                bits.append("把握 {:.0%}，建议核对".format(conf))
            tk.Label(box, text=" · ".join(bits), bg=t.p["card_alt"], fg=t.p["muted"],
                     font=t.f(8.5), anchor="w", justify="left",
                     wraplength=t.grow(400)).pack(anchor="w", pady=(2, 0))

        sf.refit()
        self.bind("<MouseWheel>", sf.wheel)
        for seq in ("<Button-4>", "<Button-5>"):
            self.bind(seq, sf.wheel)

        # 门数少就别留一大片空白；多了才封顶，多出来的靠滚
        self.update_idletasks()
        cap = min(t.grow(420), int(self.winfo_screenheight() * 0.55))
        holder.configure(height=min(max(t.grow(150), sf.body.winfo_reqheight()), cap))

        btns = tk.Frame(self, bg=t.p["card"])
        btns.pack(fill="x", pady=(10, 0))
        Pill(btns, "导入选中", command=self._ok, kind="primary", size=9.5, padx=14, pady=6,
             bg=t.p["card"]).pack(side="right")
        Pill(btns, "取消", command=self.destroy, kind="ghost", size=9.5, padx=12, pady=6,
             bg=t.p["card"]).pack(side="right", padx=(0, 8))
        self._pill_all = Pill(btns, "全不选", command=self._toggle_all, kind="ghost",
                              size=9, padx=11, pady=5, bg=t.p["card"])
        self._pill_all.pack(side="left")

        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        w = max(t.grow(560), self.winfo_reqwidth())
        h = self.winfo_reqheight()
        self.geometry("{}x{}+{}+{}".format(
            w, h,
            (self.winfo_screenwidth() - w) // 2,
            max(30, (self.winfo_screenheight() - h) // 3)))

    def _toggle_all(self) -> None:
        target = not all(v.get() for v in self.vars)
        for var in self.vars:
            var.set(target)
        self._pill_all.set_text("全不选" if target else "全选")

    def _ok(self) -> None:
        picked = [d for d, v in zip(self._items, self.vars) if v.get()]
        if not picked:
            messagebox.showinfo("一门都没选", "至少勾一门再导入。", parent=self)
            return
        self.chosen = picked
        self.destroy()
