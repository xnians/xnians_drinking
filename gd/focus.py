# -*- coding: utf-8 -*-
"""focus.py —— 专注（番茄钟）的纯逻辑

界面只管画，计时状态和统计在这里。设计上跟 GitHub 上那批 tkinter 番茄钟
（wsj060618/tomato-clock、wwwangzilin/clock）一样：状态机与 UI 解耦，
`tick()` 只吃"过去了几秒"，所以不用线程也能测。

和别处不一样的两点：
1. **状态不放在页面里**。窗口放大时会重建整页（见 App._rebuild_all），
   计时器要是存在页面对象上，一放大就归零。状态挂在 App 上，页面只负责显示。
2. **只记专注轮次，不记休息**。休息用不着统计，记了只会让"今天 12 条记录"
   里一半是 5 分钟的短休，看着虚高。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

# (键, 名称, 默认分钟, 主题色)
MODES: Tuple[Tuple[str, str, int, str], ...] = (
    ("work", "专注", 25, "primary"),
    ("short", "短休", 5, "mint"),
    ("long", "长休", 15, "amber"),
)
MODE_TEXT = {k: label for k, label, _m, _c in MODES}
MODE_TONE = {k: tone for k, _l, _m, tone in MODES}
DEFAULT_MIN = {k: m for k, _l, m, _c in MODES}

# 时长允许的范围：1 分钟太容易误触，180 分钟以上就没意义了
MIN_MINUTES, MAX_MINUTES = 1, 180


def _clamp(value: Any, default: int) -> int:
    try:
        n = int(float(value))
    except (TypeError, ValueError):
        n = default
    return max(MIN_MINUTES, min(MAX_MINUTES, n))


def minutes(store, mode: str = "work") -> int:
    cfg = store.data.get("focus") or {}
    return _clamp(cfg.get(mode), DEFAULT_MIN.get(mode, 25))


def rounds_before_long(store) -> int:
    cfg = store.data.get("focus") or {}
    return max(1, min(12, _clamp(cfg.get("rounds"), 4)))


def fresh(store, mode: str = "work", round_no: int = 0) -> Dict[str, Any]:
    total = minutes(store, mode) * 60
    return {
        "mode": mode,
        "left": total,
        "total": total,
        "running": False,
        "task": "",
        "task_id": "",
        "round": round_no,      # 今天已完成几轮专注
        "started_at": "",
    }


def switch(state: Dict[str, Any], store, mode: str) -> None:
    """换模式：重置计时，但保留已完成的轮数。"""
    if mode not in MODE_TEXT:
        mode = "work"
    total = minutes(store, mode) * 60
    state.update({"mode": mode, "left": total, "total": total,
                  "running": False, "started_at": ""})


def start(state: Dict[str, Any]) -> None:
    if state["left"] <= 0:
        state["left"] = state["total"]
    state["running"] = True
    if not state.get("started_at"):
        state["started_at"] = datetime.now().strftime("%H:%M")


def pause(state: Dict[str, Any]) -> None:
    state["running"] = False


def reset(state: Dict[str, Any], store) -> None:
    total = minutes(store, state.get("mode", "work")) * 60
    state.update({"left": total, "total": total, "running": False, "started_at": ""})


def tick(state: Dict[str, Any], seconds: int = 1) -> bool:
    """往前走 seconds 秒。返回 True 表示这一下刚好走完。"""
    if not state.get("running"):
        return False
    if state["left"] > seconds:
        state["left"] -= seconds
        return False
    state["left"] = 0
    state["running"] = False
    return True


def progress(state: Dict[str, Any]) -> float:
    total = max(1, int(state.get("total") or 1))
    return max(0.0, min(1.0, 1.0 - state["left"] / total))


def clock_text(state: Dict[str, Any]) -> str:
    left = max(0, int(state.get("left") or 0))
    return "{:02d}:{:02d}".format(left // 60, left % 60)


# --------------------------------------------------------------------------
# 记录与统计
# --------------------------------------------------------------------------
def log_of(store) -> Dict[str, List[Dict[str, Any]]]:
    cfg = store.data.setdefault("focus", {})
    log = cfg.get("log")
    if not isinstance(log, dict):
        log = {}
        cfg["log"] = log
    return log


def complete(state: Dict[str, Any], store, now: Optional[datetime] = None) -> Dict[str, Any]:
    """记一条。只记专注，短休长休不入账。"""
    now = now or datetime.now()
    entry = {
        "t": now.strftime("%H:%M"),
        "min": int(round((state.get("total") or 0) / 60)),
        "task": str(state.get("task") or ""),
        "mode": state.get("mode", "work"),
    }
    if state.get("mode") == "work":
        log = log_of(store)
        log.setdefault(now.date().isoformat(), []).append(entry)
        state["round"] = int(state.get("round") or 0) + 1
    return entry


def day_stats(store, day: Optional[date] = None) -> Tuple[int, int]:
    """(轮数, 分钟)。"""
    day = day or date.today()
    rows = log_of(store).get(day.isoformat()) or []
    rows = [r for r in rows if isinstance(r, dict) and r.get("mode", "work") == "work"]
    return len(rows), sum(int(r.get("min") or 0) for r in rows)


def week_series(store, today: Optional[date] = None) -> List[Dict[str, Any]]:
    """给 BarChart 用：近 7 天的专注分钟数，字段沿用喝水页的 cups/label/is_today。"""
    today = today or date.today()
    out: List[Dict[str, Any]] = []
    for i in range(6, -1, -1):
        day = today - timedelta(days=i)
        _n, mins = day_stats(store, day)
        out.append({
            "cups": mins,
            "label": "一二三四五六日"[day.weekday()],
            "is_today": i == 0,
            "met": mins >= minutes(store, "work") * rounds_before_long(store),
        })
    return out


def streak(store, today: Optional[date] = None) -> int:
    """连续有专注记录的天数（今天还没开始就不算断）。"""
    today = today or date.today()
    log = log_of(store)
    n = 0
    day = today
    if not log.get(day.isoformat()):
        day -= timedelta(days=1)          # 今天还没练，从昨天往回数
    while log.get(day.isoformat()):
        n += 1
        day -= timedelta(days=1)
    return n


def recent(store, limit: int = 6) -> List[Tuple[str, Dict[str, Any]]]:
    """最近的专注记录，新的在前。"""
    rows: List[Tuple[str, Dict[str, Any]]] = []
    for day, entries in log_of(store).items():
        if not isinstance(entries, list):
            continue
        for e in entries:
            if isinstance(e, dict):
                rows.append((day, e))
    rows.sort(key=lambda pair: (pair[0], str(pair[1].get("t") or "")), reverse=True)
    return rows[:limit]
