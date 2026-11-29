# -*- coding: utf-8 -*-
"""remind.py —— 统一提醒引擎（喝水 + 日程共用一套）

为什么合并：原来喝水提醒自己一个 45 分钟定时器，日程表自己一套"提前 1 天 / 1 小时"，
两个程序各弹各的窗，同一分钟可能一起炸两次，而且"静默时段"只能管住其中一个。
现在只有一个引擎、一个计时循环、一个弹窗：

    每 20 秒 tick 一次 → 收集此刻该提醒的事 → 合成一个事件列表 → 界面弹一次

三条策略：
1. **静默时段**对两类提醒统一生效（默认 23:00–07:00）。
2. **同一刻只弹一次**：喝水到期和日程到期撞在一起时合并成一条，不做连环弹窗。
3. **不重复轰炸**：日程提醒按 (id, 截止时间) 去重；喝水提醒按"距上次喝水/上次提醒"
   计算，改设置不会立刻触发。

本模块只算"该不该提醒"，不弹窗、不写配置文件——全部交给调用方。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time as dtime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import course, rules, water

TICK_MS = 20000
OVERDUE_GRACE_MIN = 180      # 过期超过 3 小时就不再弹窗（避免第二天还在弹昨天的任务）


@dataclass
class Event:
    kind: str                 # "water" | "task"
    title: str
    body: str = ""
    task_id: str = ""
    key: str = ""             # 去重键，任务用 "<id>|<due>"
    tone: str = "primary"     # 界面强调色：primary / warn / over
    extra: Dict[str, Any] = field(default_factory=dict)


def _hm(text: Any, default: Tuple[int, int]) -> dtime:
    try:
        hh, mm = str(text).replace("：", ":").split(":")[:2]
        return dtime(int(hh) % 24, int(mm) % 60)
    except (ValueError, TypeError):
        return dtime(*default)


def _at(day: date, t: dtime) -> datetime:
    return datetime.combine(day, t)


class Engine:
    def __init__(self, store) -> None:
        self.store = store

    # ---------------------------------------------------------------- 静默
    def quiet_bounds(self) -> Tuple[dtime, dtime]:
        cfg = self.store.remind
        return _hm(cfg.get("quiet_from"), (23, 0)), _hm(cfg.get("quiet_to"), (7, 0))

    def in_quiet(self, now: Optional[datetime] = None) -> bool:
        now = now or datetime.now()
        start, end = self.quiet_bounds()
        if start == end:
            return False
        t = now.time()
        if start < end:
            return start <= t < end
        return t >= start or t < end

    def quiet_ends_at(self, now: datetime) -> datetime:
        """当前（或下一个）静默时段结束的时刻。"""
        start, end = self.quiet_bounds()
        if _at(now.date(), end) > now:
            return _at(now.date(), end)
        return _at(now.date() + timedelta(days=1), end)

    # ---------------------------------------------------------------- 喝水
    def water_due_at(self, now: Optional[datetime] = None) -> Optional[datetime]:
        """下一次该提醒喝水的时刻；不提醒时返回 None。"""
        now = now or datetime.now()
        cfg = self.store.remind
        if not cfg.get("enabled", True):
            return None
        goal = max(1, int(self.store.water.get("goal", 8)))
        if water.cups(self.store.water, now.date().isoformat()) >= goal:
            return None                        # 今天已经达标，不再催

        interval = max(5, int(cfg.get("water_interval", 45)))
        _, quiet_to = self.quiet_bounds()

        candidates: List[datetime] = []
        last = water.last_drink_at(self.store.water, now.date().isoformat())
        if last:
            candidates.append(last)
        for key in ("last_water_at", "snooze_until"):
            try:
                if cfg.get(key):
                    candidates.append(datetime.fromisoformat(cfg[key]))
            except (ValueError, TypeError):
                pass
        if not candidates:
            # 今天一杯都没记：从静默结束（默认 7 点）开始算，而不是从零点
            base = _at(now.date(), quiet_to)
            candidates.append(base if base <= now else now)
        due = max(candidates) + timedelta(minutes=interval)
        if self.in_quiet(due):
            due = self.quiet_ends_at(due)
        return due

    # ---------------------------------------------------------------- 日程
    @staticmethod
    def _fire_at(item: Dict[str, Any], advance_min: int) -> Optional[datetime]:
        due = rules.parse_dt(item.get("due"))
        if due is None:
            return None
        return due - timedelta(minutes=max(0, advance_min))

    def task_events(self, now: datetime) -> List[Event]:
        cfg = self.store.remind
        advance = int(cfg.get("advance_min", 15) or 0)
        fired: Dict[str, str] = cfg.get("fired") or {}
        out: List[Event] = []
        for item in self.store.tasks:
            if item.get("status") != rules.STATUS_PENDING:
                continue
            due = rules.parse_dt(item.get("due"))
            fire_at = self._fire_at(item, advance)
            if due is None or fire_at is None:
                continue
            key = "{}|{}".format(item.get("id"), item.get("due"))
            if key in fired:
                continue
            if now < fire_at:
                continue
            if now - due > timedelta(minutes=OVERDUE_GRACE_MIN):
                # 已经过去太久（比如关着电脑过了一夜），不弹窗；今日页仍会标红
                fired[key] = now.isoformat(timespec="seconds")
                continue
            late = now >= due
            if late:
                body = "已经到点了 · " + rules.remaining_text(item, now)
                tone = "over"
            else:
                body = "还有 {} · {}".format(rules.human_delta(due - now),
                                            rules.due_display(item))
                tone = "warn"
            out.append(Event(kind="task", title=str(item.get("title") or "日程"),
                             body=body, task_id=str(item.get("id") or ""),
                             key=key, tone=tone))
        return out

    # ---------------------------------------------------------------- 上课
    def course_events(self, now: datetime) -> List[Event]:
        """课表里今天的课，开始前 advance_min 分钟提醒一次。

        和日程是两套东西：课表几十门课，不该为了提醒把它们全塞进日程表
        （那样日程表会变成一张课程复制品）。所以这里直接读课表，按
        "课程 id + 上课时刻"去重——同一门课下周还会再提醒一次。

        已经用「顺便加进日程」加过的课跳过，否则同一节课会弹两次。
        """
        cfg = self.store.course.get("remind") or {}
        if not cfg.get("enabled", True):
            return []
        advance = max(0, int(cfg.get("advance_min", 30) or 0))
        fired: Dict[str, str] = self.store.remind.get("fired") or {}

        # 已在日程里、且时间对得上的课，交给 task_events 催
        handled = set()
        for task in self.store.tasks:
            if task.get("status") != rules.STATUS_PENDING:
                continue
            due = rules.parse_dt(task.get("due"))
            if due is not None:
                handled.add((str(task.get("title") or ""),
                             due.strftime("%Y-%m-%d %H:%M")))

        out: List[Event] = []
        for item, start_at in course.classes_today(self.store.course, now):
            if now >= start_at:            # 已经上课了，"还有 -3 分钟"只会添乱
                continue
            if now < start_at - timedelta(minutes=advance):
                continue
            stamp = start_at.strftime("%Y-%m-%d %H:%M")
            key = "c|{}|{}".format(item.get("id"), stamp)
            if key in fired:
                continue
            if ("上课：{}".format(item.get("name") or ""), stamp) in handled:
                continue
            left = max(0, int((start_at - now).total_seconds() // 60))
            bits = ["{} 分钟后上课".format(left) if left else "马上上课"]
            if item.get("start"):
                bits.append("第 {}–{} 节".format(item.get("start"), item.get("end")))
            for extra in (item.get("room"), item.get("teacher")):
                if extra:
                    bits.append(str(extra))
            out.append(Event(kind="course", title="上课：{}".format(item.get("name") or ""),
                             body=" · ".join(bits), key=key, tone="warn"))
        return out

    # ---------------------------------------------------------------- 汇总
    def prime(self, now: Optional[datetime] = None) -> None:
        """今天一条记录都没有时，把"上次提醒"先设成现在。

        否则刚打开程序就会立刻弹一次（从早上 7 点算起早就过点了），观感像在催命。
        界面第一次绘制前调用，今日页和侧栏显示的"下次提醒"才会一致。
        """
        now = now or datetime.now()
        cfg = self.store.remind
        if cfg.get("last_water_at") or cfg.get("snooze_until"):
            return
        if water.last_drink_at(self.store.water, now.date().isoformat()) is None:
            cfg["last_water_at"] = now.isoformat(timespec="seconds")
            self.store.touch()

    def collect(self, now: Optional[datetime] = None) -> List[Event]:
        now = now or datetime.now()
        cfg = self.store.remind
        if not cfg.get("enabled", True):
            return []
        self.prime(now)
        events: List[Event] = []
        if not self.in_quiet(now):
            due = self.water_due_at(now)
            if due is not None and now >= due:
                done = water.cups(self.store.water, now.date().isoformat())
                goal = max(1, int(self.store.water.get("goal", 8)))
                events.append(Event(
                    kind="water",
                    title="该喝水啦",
                    body="今日 {}/{} 杯，还差 {} 杯".format(done, goal, max(0, goal - done)),
                    tone="primary",
                ))
            events.extend(self.task_events(now))
            events.extend(self.course_events(now))
        return events

    def next_reminder(self, now: Optional[datetime] = None
                      ) -> Optional[Tuple[datetime, str, str]]:
        """给今日页用：(下次时间, 类型, 说明)。"""
        now = now or datetime.now()
        cfg = self.store.remind
        if not cfg.get("enabled", True):
            return None
        options: List[Tuple[datetime, str, str]] = []
        wd = self.water_due_at(now)
        if wd is not None:
            options.append((wd, "water", "喝水提醒"))
        advance = int(cfg.get("advance_min", 15) or 0)
        for item in self.store.tasks:
            if item.get("status") != rules.STATUS_PENDING:
                continue
            fire_at = self._fire_at(item, advance)
            if fire_at and fire_at >= now:
                options.append((fire_at, "task", str(item.get("title") or "日程")))

        ccfg = self.store.course.get("remind") or {}
        if ccfg.get("enabled", True):
            early = max(0, int(ccfg.get("advance_min", 30) or 0))
            for item, start_at in course.classes_today(self.store.course, now):
                fire_at = start_at - timedelta(minutes=early)
                if fire_at >= now:
                    options.append((fire_at, "course",
                                    "上课提醒 · {}".format(item.get("name") or "")))
        if not options:
            return None
        return min(options, key=lambda x: x[0])

    # ---------------------------------------------------------------- 状态
    def mark_water(self, now: Optional[datetime] = None) -> None:
        now = now or datetime.now()
        cfg = self.store.remind
        cfg["last_water_at"] = now.isoformat(timespec="seconds")
        cfg["snooze_until"] = ""
        self.store.touch()

    def snooze(self, now: Optional[datetime] = None) -> None:
        now = now or datetime.now()
        cfg = self.store.remind
        cfg["snooze_until"] = (now + timedelta(
            minutes=max(1, int(cfg.get("snooze_min", 10))))).isoformat(timespec="seconds")
        self.store.touch()

    def mark_fired(self, events: List[Event], now: Optional[datetime] = None) -> None:
        now = now or datetime.now()
        fired = self.store.remind.setdefault("fired", {})
        for ev in events:
            if ev.kind in ("task", "course") and ev.key:
                fired[ev.key] = now.isoformat(timespec="seconds")
            elif ev.kind == "water":
                self.mark_water(now)
        self.store.touch()

    def reset_fired(self) -> None:
        self.store.remind["fired"] = {}
        self.store.touch()
