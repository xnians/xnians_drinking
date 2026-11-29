# -*- coding: utf-8 -*-
"""water.py —— 饮水记录与统计（纯逻辑，不碰界面）

口径统一成一句话：**一条记录 = 一杯**。白水和饮料都算一杯，区别只在糖分；
含糖饮料另外计入当日添加糖。原来的桌面助手里"杯数"和"饮料数"是两个字段、
打卡页又存了一份杯数，三处口径互相打架，这里只留一条记录一个来源。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

ML_PER_CUP = 300
GOAL_MIN, GOAL_MAX = 4, 16

# --------------------------------------------------------------------------
# 个性化目标：身体情况 → 每日饮水量
#
# 口径（都不是医疗标准，只做日常参考）：
#   1. 常用估算式：体重(kg) × 30 ml ≈ 每日饮水量（此式在国家卫健委科普口径里
#      写作"体重 × 0.03 L"）；
#   2. 兜底下限取《中国居民膳食指南(2022)》准则六：温和气候、低活动量成年
#      男性 1700 ml、女性 1500 ml；
#   3. 再按活动量、环境气温、身体状态逐项加量，最后夹在合理区间里。
# 慢性肾病、心血管疾病、孕期等情况应遵医嘱，界面上的免责声明不是套话。
# --------------------------------------------------------------------------
WATER_ML_PER_KG = 30
ADVICE_ML_MIN, ADVICE_ML_MAX = 1200, 4000

# (值, 文案, 兜底下限 ml)
SEX = (
    ("female", "女", 1500),
    ("male", "男", 1700),
)
ACTIVITY = (
    ("low", "久坐不动", 0),
    ("light", "轻度活动", 300),
    ("mid", "中等活动", 600),
    ("high", "高强度 / 每天训练", 900),
)
CLIMATE = (
    ("cold", "寒冷", -200),
    ("mild", "温和", 0),
    ("hot", "炎热 / 夏天", 400),
)
BODY = (
    ("normal", "平时", 0),
    ("sweaty", "运动 / 出汗多", 300),
    ("tired", "熬夜 / 状态差", 200),
)

PROFILE_DEFAULT = {"sex": "female", "weight": 55.0, "activity": "light",
                   "climate": "mild", "body": "normal", "applied": False}


def _pick(table, key, field_name: str = ""):
    for row in table:
        if row[0] == key:
            return row
    return table[0]


def normalize_profile(raw: Any) -> Dict[str, Any]:
    """清洗身体情况档案：类型、范围、枚举都收口，坏数据不进计算。"""
    base = dict(PROFILE_DEFAULT)
    if not isinstance(raw, dict):
        return base
    base["sex"] = "male" if raw.get("sex") == "male" else "female"
    try:
        weight = float(raw.get("weight") or 55)
    except (TypeError, ValueError):
        weight = 55.0
    base["weight"] = max(30.0, min(200.0, weight))
    for key, table in (("activity", ACTIVITY), ("climate", CLIMATE), ("body", BODY)):
        value = raw.get(key)
        base[key] = value if any(row[0] == value for row in table) else PROFILE_DEFAULT[key]
    base["applied"] = bool(raw.get("applied", False))
    return base


def suggest_goal(profile: Dict[str, Any]) -> Dict[str, Any]:
    """按身体情况估算每日需水量，返回明细，方便界面上逐项解释。

    返回的 cups 已经夹在 GOAL_MIN..GOAL_MAX 之内，可直接当目标用。
    """
    p = normalize_profile(profile)
    weight = p["weight"]
    sex_row = _pick(SEX, p["sex"])
    floor = sex_row[2]
    by_weight = weight * WATER_ML_PER_KG
    base = max(by_weight, floor)
    parts = [{
        "title": "体重基础",
        "delta": int(round(base)),
        "note": "{:g} kg × {} ml".format(weight, WATER_ML_PER_KG)
                + ("（低于指南下限，按 {} 计）".format(floor) if by_weight < floor else ""),
    }]
    for title, table, key in (("活动量", ACTIVITY, "activity"),
                              ("环境气温", CLIMATE, "climate"),
                              ("身体状态", BODY, "body")):
        row = _pick(table, p[key])
        parts.append({"title": title, "delta": int(row[2]), "note": row[1]})

    total = sum(item["delta"] for item in parts)
    clamped = total < ADVICE_ML_MIN or total > ADVICE_ML_MAX
    total = max(ADVICE_ML_MIN, min(ADVICE_ML_MAX, int(round(total))))
    cups_ = max(GOAL_MIN, min(GOAL_MAX, int(round(total / float(ML_PER_CUP)))))
    return {
        "ml": total,
        "cups": cups_,
        "parts": parts,
        # 兼容旧调用：设置页早先只用了 base / activity / climate
        "base": parts[0]["delta"],
        "activity": parts[1]["delta"],
        "climate": parts[2]["delta"],
        "body": parts[3]["delta"],
        "floor": floor,
        "clamped": clamped,
        "profile": p,
    }


def advice_text(advice: Dict[str, Any]) -> str:
    """把明细拼成一行人话：体重基础 1650 + 活动量 300 + … = 2350 ml ≈ 8 杯。"""
    parts = advice.get("parts") or []
    if not parts:
        return "约 {} ml ≈ {} 杯".format(advice.get("ml", 0), advice.get("cups", 0))
    detail = " ".join(
        "{} {:+d}".format(item["title"], item["delta"]) if i else "{} {}".format(
            item["title"], item["delta"])
        for i, item in enumerate(parts))
    line = "{} = {} ml ≈ {} 杯".format(detail, advice["ml"], advice["cups"])
    if parts and parts[0]["note"].endswith("计）"):     # 体重算出来低于指南下限
        line += "（体重偏低，按下限计）"
    return line


def today_key() -> str:
    return date.today().isoformat()


def entries(water: Dict[str, Any], key: str) -> List[Dict[str, Any]]:
    log = water.get("log") or {}
    items = log.get(key)
    return [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []


def cups(water: Dict[str, Any], key: str) -> int:
    return len(entries(water, key))


def ml(water: Dict[str, Any], key: str) -> int:
    return sum(int(i.get("ml") or ML_PER_CUP) for i in entries(water, key))


def sugar(water: Dict[str, Any], key: str) -> float:
    return round(sum(float(i.get("sugar") or 0.0) for i in entries(water, key)), 1)


def drink_count(water: Dict[str, Any], key: str) -> int:
    return sum(1 for i in entries(water, key) if i.get("kind") == "drink")


def add(water: Dict[str, Any], kind: str = "water", sugar_g: float = 0.0,
        name: str = "", ml_each: int = ML_PER_CUP, when: Optional[datetime] = None) -> Dict[str, Any]:
    when = when or datetime.now()
    key = when.date().isoformat()
    log = water.setdefault("log", {})
    log.setdefault(key, [])
    item = {
        "t": when.strftime("%H:%M"),
        "kind": "drink" if kind == "drink" else "water",
        "ml": max(50, int(ml_each)),
        "sugar": max(0.0, round(float(sugar_g), 1)),
        "name": name.strip()[:20],
    }
    log[key].append(item)
    log[key].sort(key=lambda i: str(i.get("t") or ""))
    return item


def undo(water: Dict[str, Any], key: Optional[str] = None) -> Optional[Dict[str, Any]]:
    key = key or today_key()
    items = (water.get("log") or {}).get(key)
    if isinstance(items, list) and items:
        return items.pop()
    return None


def met(water: Dict[str, Any], key: str, goal: Optional[int] = None) -> bool:
    goal = int(goal if goal is not None else water.get("goal", 8))
    return cups(water, key) >= max(1, goal)


def last_drink_at(water: Dict[str, Any], key: Optional[str] = None) -> Optional[datetime]:
    key = key or today_key()
    items = entries(water, key)
    if not items:
        return None
    latest = None
    for item in items:
        try:
            hh, mm = str(item.get("t") or "00:00").split(":")[:2]
            dt = datetime.combine(date.fromisoformat(key), datetime.min.time()).replace(
                hour=int(hh), minute=int(mm))
        except (ValueError, TypeError):
            continue
        latest = dt if latest is None else max(latest, dt)
    return latest


def streak(water: Dict[str, Any], goal: Optional[int] = None,
           today: Optional[date] = None) -> int:
    """连续达标天数。

    今天还没达标不算断——不然每天零点一过连续天数就归零，看着像故意打击人。
    """
    today = today or date.today()
    goal = max(1, int(goal if goal is not None else water.get("goal", 8)))
    day = today
    if not met(water, day.isoformat(), goal):
        day -= timedelta(days=1)
    n = 0
    while n < 400 and met(water, day.isoformat(), goal):
        n += 1
        day -= timedelta(days=1)
    return n


def best_streak(water: Dict[str, Any], goal: Optional[int] = None) -> int:
    goal = max(1, int(goal if goal is not None else water.get("goal", 8)))
    keys = sorted(k for k in (water.get("log") or {}) if met(water, k, goal))
    best = run = 0
    prev = None
    for key in keys:
        try:
            d = date.fromisoformat(key)
        except ValueError:
            continue
        run = run + 1 if prev and (d - prev).days == 1 else 1
        best = max(best, run)
        prev = d
    return best


WEEK_CN = ("一", "二", "三", "四", "五", "六", "日")


def week_trend(water: Dict[str, Any], today: Optional[date] = None) -> List[Dict[str, Any]]:
    """本周一到周日：[{label, key, cups, is_today, future, met}]。"""
    today = today or date.today()
    monday = today - timedelta(days=today.weekday())
    goal = max(1, int(water.get("goal", 8)))
    out = []
    for i in range(7):
        d = monday + timedelta(days=i)
        key = d.isoformat()
        out.append({
            "label": WEEK_CN[i],
            "key": key,
            "cups": cups(water, key),
            "is_today": d == today,
            "future": d > today,
            "met": met(water, key, goal),
        })
    return out


def recent_days(water: Dict[str, Any], days: int = 7, today: Optional[date] = None) -> List[Dict[str, Any]]:
    today = today or date.today()
    goal = max(1, int(water.get("goal", 8)))
    out = []
    for i in range(days - 1, -1, -1):
        d = today - timedelta(days=i)
        key = d.isoformat()
        out.append({
            "date": d,
            "key": key,
            "cups": cups(water, key),
            "met": met(water, key, goal),
        })
    return out


def heatmap(water: Dict[str, Any], weeks: int = 13,
            today: Optional[date] = None) -> List[List[Dict[str, Any]]]:
    """近 N 周的日历格，按"列 = 周，行 = 周一到周日"排。"""
    today = today or date.today()
    goal = max(1, int(water.get("goal", 8)))
    monday = today - timedelta(days=today.weekday())
    start = monday - timedelta(days=(weeks - 1) * 7)
    cols: List[List[Dict[str, Any]]] = []
    for w in range(weeks):
        col = []
        for d in range(7):
            day = start + timedelta(days=w * 7 + d)
            key = day.isoformat()
            c = cups(water, key)
            if day > today or c <= 0:
                level = 0
            else:
                ratio = c / goal
                level = 3 if ratio >= 1 else (2 if ratio >= 0.6 else 1)
            col.append({"key": key, "cups": c, "level": level, "future": day > today})
        cols.append(col)
    return cols


def month_total(water: Dict[str, Any], today: Optional[date] = None) -> Tuple[int, int]:
    """本月累计杯数、达标天数。"""
    today = today or date.today()
    prefix = today.strftime("%Y-%m")
    total = days = 0
    for key in (water.get("log") or {}):
        if not key.startswith(prefix):
            continue
        total += cups(water, key)
        if met(water, key):
            days += 1
    return total, days


# --------------------------------------------------------------------------
# 糖分
# --------------------------------------------------------------------------
def sugar_verdict(total_g: float, limit_g: float) -> Dict[str, Any]:
    ratio = total_g / limit_g if limit_g > 0 else 0.0
    if ratio <= 0.5:
        return {"level": 0, "tone": "ok", "tag": "良好", "text": "糖摄入在推荐范围内，继续保持"}
    if ratio <= 0.85:
        return {"level": 1, "tone": "warn", "tag": "接近上限", "text": "已接近推荐上限，今天少喝点甜饮"}
    if ratio <= 1.5:
        return {"level": 2, "tone": "high", "tag": "偏高", "text": "超过推荐量，建议明天换成无糖饮品"}
    return {"level": 3, "tone": "over", "tag": "明显超标", "text": "糖分明显超标，注意控制含糖饮料"}


# --------------------------------------------------------------------------
# 个性化目标见文件上方「身体情况 → 每日饮水量」一节（suggest_goal / advice_text）。
# --------------------------------------------------------------------------
