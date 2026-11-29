# -*- coding: utf-8 -*-
"""course.py —— 课表：节次、周次推导、WakeUp 导入

只算数据、不碰界面，和 rules.py 一样是纯函数集合。

三条约定
--------
1. 星期用 1–7（周一 = 1），节次从 1 起 —— 和 WakeUp 课程表的 CourseDetailBean
   一致，导入时不用做偏移，导出也直接能给别人用。
2. 课程存「节次区间 + 周次列表」，不存具体时间。学校作息改了只要改 slots，
   所有课跟着变；单双周用列表精确表达，不用再额外记一个 type 字段。
3. 第 1 周以 semester_start 为准；没设就取「本周一」，保证任何时候打开都
   落在开学第一周，而不是显示"第 -3 周"。
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

DAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
DAY_SHORT = ("一", "二", "三", "四", "五", "六", "日")

# 多数高校的作息。上午 4 节、下午 4 节、晚上 4 节；改这里就全体生效。
DEFAULT_SLOTS: Tuple[Tuple[int, str, str], ...] = (
    (1, "08:00", "08:45"), (2, "08:50", "09:35"),
    (3, "09:55", "10:40"), (4, "10:45", "11:30"),
    (5, "13:30", "14:15"), (6, "14:20", "15:05"),
    (7, "15:25", "16:10"), (8, "16:15", "17:00"),
    (9, "18:30", "19:15"), (10, "19:20", "20:05"),
    (11, "20:15", "21:00"), (12, "21:05", "21:50"),
)


# --------------------------------------------------------------------------
# 小工具
# --------------------------------------------------------------------------
def _hm(text: Any, default: Tuple[int, int] = (8, 0)) -> Tuple[int, int]:
    try:
        hh, mm = str(text).replace("：", ":").strip().split(":")[:2]
        return int(hh) % 24, int(mm) % 60
    except (ValueError, TypeError, AttributeError):
        return default


def _minutes(text: Any, default: Tuple[int, int] = (8, 0)) -> int:
    hh, mm = _hm(text, default)
    return hh * 60 + mm


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _parse_date(value: Any) -> Optional[date]:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    text = str(value or "").strip().replace("/", "-")
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y.%m.%d", "%Y%m%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def new_id(items: Sequence[Dict[str, Any]]) -> str:
    """课程编号，形如 c-20261128-0001。"""
    day = datetime.now().strftime("%Y%m%d")
    used = set()
    for it in items:
        iid = str(it.get("id") or "")
        if iid.startswith("c-" + day + "-"):
            tail = iid.rsplit("-", 1)[-1]
            if tail.isdigit():
                used.add(int(tail))
    n = 1
    while n in used:
        n += 1
    return "c-{}-{:04d}".format(day, n)


# --------------------------------------------------------------------------
# 规范化
# --------------------------------------------------------------------------
def slots_of(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    raw = data.get("slots")
    out: List[Dict[str, Any]] = []
    if isinstance(raw, list):
        for i, row in enumerate(raw):
            if isinstance(row, (list, tuple)) and len(row) >= 3:
                node, start, end = row[0], row[1], row[2]
            elif isinstance(row, dict):
                node = row.get("node", i + 1)
                start, end = row.get("start"), row.get("end")
            else:
                continue
            out.append({"node": max(1, _int(node, i + 1)),
                        "start": "{:02d}:{:02d}".format(*_hm(start)),
                        "end": "{:02d}:{:02d}".format(*_hm(end, (8, 45)))})
    if not out:
        out = [{"node": n, "start": s, "end": e} for n, s, e in DEFAULT_SLOTS]
    out.sort(key=lambda x: x["node"])
    return out


def semester_start(data: Dict[str, Any], today: Optional[date] = None) -> date:
    got = _parse_date(data.get("semester_start"))
    if got:
        return got
    today = today or date.today()
    return today - timedelta(days=today.isoweekday() - 1)   # 本周一


def week_no(data: Dict[str, Any], day: Optional[date] = None) -> int:
    today = day or date.today()
    start = semester_start(data, today)
    return (today - start).days // 7 + 1


def total_weeks(data: Dict[str, Any]) -> int:
    return max(1, min(30, _int(data.get("total_weeks"), 18)))


def parse_weeks(value: Any) -> List[int]:
    """把 "1-16"、"1,3,5"、"1-16单" 这类写法展开成周次列表。"""
    if isinstance(value, (list, tuple)):
        out = []
        for item in value:
            out.extend(parse_weeks(item))
        return sorted(set(w for w in out if 1 <= w <= 30))
    text = str(value or "").strip()
    if not text:
        return []
    out: List[int] = []
    for part in re.split(r"[,，、\s]+", text):
        if not part:
            continue
        odd = "单" in part
        even = "双" in part
        part = re.sub(r"[单双周]", "", part)
        m = re.fullmatch(r"(\d+)\s*[-~至]\s*(\d+)", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a > b:
                a, b = b, a
            nums = list(range(a, b + 1))
        elif part.isdigit():
            nums = [int(part)]
        else:
            continue
        if odd:
            nums = [n for n in nums if n % 2 == 1]
        elif even:
            nums = [n for n in nums if n % 2 == 0]
        out.extend(nums)
    return sorted(set(w for w in out if 1 <= w <= 30))


def normalize_item(raw: Dict[str, Any], slots: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """把一条外来数据收成内部结构；没有课程名就丢掉。"""
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name") or raw.get("courseName") or raw.get("course") or "").strip()
    if not name:
        return None

    day = _int(raw.get("day") or raw.get("weekday") or 1, 1)
    day = 7 if day == 0 else min(7, max(1, day))

    start = _int(raw.get("start") or raw.get("startNode") or raw.get("startSection"), 0)
    end = _int(raw.get("end") or raw.get("endNode") or raw.get("endSection"), 0)
    if not start:
        # 只给了时间（部分教务导出）→ 按作息表反查节次
        hh, mm = _hm(raw.get("startTime"), (0, 0))
        start = next((s["node"] for s in slots if s["start"] == "{:02d}:{:02d}".format(hh, mm)), 1)
    if not end:
        # 同上，只给了结束时间的（"15:25–17:00"这种）按作息表反查收尾节次
        hh, mm = _hm(raw.get("endTime"), (0, 0))
        end = next((s["node"] for s in slots
                    if s["end"] == "{:02d}:{:02d}".format(hh, mm)), 0) or start
    start = max(1, min(len(slots) + 4, start))
    end = max(start, min(len(slots) + 4, end))

    weeks = parse_weeks(raw.get("weeks"))
    if not weeks:
        a = _int(raw.get("startWeek"), 1)
        b = _int(raw.get("endWeek"), total_weeks({}))
        weeks = list(range(max(1, a), max(a, b) + 1))
        kind = _int(raw.get("type"), 0)          # WakeUp：0 每周 / 1 单周 / 2 双周
        if kind == 1:
            weeks = [w for w in weeks if w % 2 == 1]
        elif kind == 2:
            weeks = [w for w in weeks if w % 2 == 0]
    if not weeks:
        return None

    return {
        "id": str(raw.get("id") or ""),
        "name": name[:24],
        "teacher": str(raw.get("teacher") or raw.get("instructor") or "").strip()[:20],
        "room": str(raw.get("room") or raw.get("location") or raw.get("position")
                    or "").strip()[:24],
        "day": day,
        "start": start,
        "end": end,
        "weeks": weeks,
    }


# --------------------------------------------------------------------------
# 导入 / 导出
# --------------------------------------------------------------------------
def parse_wakeup(raw: Any) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """解析 WakeUp 课程表的 JSON 导出。

    WakeUp 的 CourseDetailBean 字段：courseName / day / room / teacher /
    startNode / endNode / startWeek / endWeek / type。它自己导出的就是一串
    这样的对象；网上流传的转换脚本（hyl64/shnu- 的 wakeup_gen.py）也是这个
    格式，所以按它做主线，另外兼容 {"courses": [...]} 这种带外壳的写法。

    返回 (课程列表, 元信息)，元信息里的 tableName / semesterStart 有就用。
    """
    meta: Dict[str, Any] = {}
    rows: Any = raw
    if isinstance(raw, dict):
        for key in ("courses", "data", "items", "list", "courseList"):
            if isinstance(raw.get(key), list):
                rows = raw[key]
                break
        for src, dst in (("tableName", "table_name"), ("semesterStart", "semester_start"),
                         ("semester_start", "semester_start"),
                         ("totalWeeks", "total_weeks"), ("semesterTotalWeeks", "total_weeks")):
            if raw.get(src):
                meta[dst] = raw[src]
        if not isinstance(rows, list):
            # 真·单条
            rows = [raw] if raw.get("courseName") or raw.get("name") else []
    if not isinstance(rows, list):
        raise ValueError("看不懂这个 JSON：顶层既不是数组，也没有 courses 字段")

    slots = slots_of({})
    items: List[Dict[str, Any]] = []
    for row in rows:
        item = normalize_item(row if isinstance(row, dict) else {}, slots)
        if item is not None:
            items.append(item)
    if not items:
        raise ValueError("没有解析出任何课程：检查一下字段名（courseName / day / startNode）")
    for item in items:
        item["id"] = item.get("id") or new_id(items)
    return items, meta


def export_wakeup(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """导出回 WakeUp 能吃的 CourseDetailBean 列表。

    周次要收着点写：WakeUp 只有 startWeek / endWeek / type 三个字段，没有
    "周次列表"的概念。所以先看能不能压成单双周（type 1/2），压不住才按
    连续段拆成多行——不然一门单周课会被拆成 8 条同名记录，导进去看着像 bug。
    """
    out: List[Dict[str, Any]] = []
    for item in data.get("items") or []:
        weeks = sorted({int(w) for w in (item.get("weeks") or []) if str(w).isdigit()})
        if not weeks:
            continue
        node = {"startNode": int(item.get("start") or 1),
                "endNode": int(item.get("end") or item.get("start") or 1)}
        base = {
            "courseName": item.get("name") or "",
            "day": int(item.get("day") or 1),
            "room": item.get("room") or "",
            "teacher": item.get("teacher") or "",
        }
        continuous = weeks == list(range(weeks[0], weeks[-1] + 1))
        odd = weeks == list(range(weeks[0], weeks[-1] + 1, 2)) and weeks[0] % 2 == 1
        even = weeks == list(range(weeks[0], weeks[-1] + 1, 2)) and weeks[0] % 2 == 0
        if odd or even:
            out.append(dict(base, id=len(out), startWeek=weeks[0], endWeek=weeks[-1],
                            type=1 if odd else 2, **node))
        elif continuous:
            out.append(dict(base, id=len(out), startWeek=weeks[0], endWeek=weeks[-1],
                            type=0, **node))
        else:
            for seq in _segments(weeks):
                out.append(dict(base, id=len(out), startWeek=seq[0], endWeek=seq[-1],
                                type=0, **node))
    return out


def _segments(weeks: List[int]) -> List[List[int]]:
    """[1,2,3,5,6] → [[1,2,3],[5,6]]，导出时用连续段表示。"""
    out: List[List[int]] = []
    for w in sorted(set(weeks)):
        if out and w == out[-1][-1] + 1:
            out[-1].append(w)
        else:
            out.append([w])
    return out


# --------------------------------------------------------------------------
# 识图导入：一张课表截图 → 课程列表
# --------------------------------------------------------------------------
# 截图这条路是给"课表只能看、导不出来"的学校准备的：教务系统只让在网页上
# 瞟一眼，手机 App 又只有自己那套导出。让人截一张图，模型照着格子认。
#
# 和 WakeUp 导入的分工：这里只负责"认字 + 摆到第几节"，周次、单双周这些
# 结构化的东西仍旧落到同一个 items 结构里，后续逻辑一行都不用改。
SCHEDULE_PROMPT = """你是大学课表识别器。看图，把课表上的课程全部提取成 JSON 数组，不要任何解释文字。
每个元素的字段：
  courseName  string  课程名，按图上原文抄，不要简写、不要翻译、不要自行补全
  teacher     string  任课教师，图上没有就 ""
  room        string  上课地点 / 教室，图上没有就 ""
  day         number  星期几，1=周一 … 7=周日
  startNode   number  从第几节开始（读左侧节次列；图上写"第1-2节"就是 1）
  endNode     number  到第几节结束
  startTime   string  图上只写时间不写节次时填 "08:00"（这时 startNode 填 0）；否则 ""
  endTime     string  同上
  weeks       string  周次，写成 "1-16" / "1-15单" / "2-16双" / "3,5,7"；图上没写就 ""
  confidence  number  0~1，你对这一条的把握
规则：
  - 同一门课连上多节，合并成一条：startNode 取最小、endNode 取最大，不要按节拆开
  - 单周课和双周课如果被画成上下两格，仍各输出一条，weeks 分别带"单"/"双"
  - 只输出课程格子；表头、节次时间列、"午休""晚上"这类分隔行、空白格都不要
  - 字看不清就照抄能看清的那部分，不许编造课程名、老师、教室
  - 整张图没有课程时输出 []"""

# 模型偶尔把星期写成中文或英文；normalize_item 只认 1–7，这里先翻译一道
_DAY_WORDS = {
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7,
    "mon": 1, "monday": 1, "tue": 2, "tuesday": 2, "wed": 3, "wednesday": 3,
    "thu": 4, "thursday": 4, "fri": 5, "friday": 5, "sat": 6, "saturday": 6,
    "sun": 7, "sunday": 7,
}


def day_from(value: Any) -> int:
    """1 / "周三" / "星期三" / "Wednesday" 都收成 1–7；认不出返回 0。"""
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        num = int(value)
        return 7 if num == 0 else (num if 1 <= num <= 7 else 0)
    text = str(value or "").strip().lower()
    if not text:
        return 0
    if text.isdigit():
        num = int(text)
        return 7 if num == 0 else (num if 1 <= num <= 7 else 0)
    for prefix in ("星期", "礼拜", "周", "week"):
        if text.startswith(prefix):
            text = text[len(prefix):].strip(" .")
            break
    if text.isdigit():
        num = int(text)
        return 7 if num == 0 else (num if 1 <= num <= 7 else 0)
    return _DAY_WORDS.get(text, 0)


def from_model(rows: Sequence[Any]) -> List[Dict[str, Any]]:
    """把模型返回的 JSON 收成内部结构。

    除了字段别名，多做两件事：
    1. 中文星期先翻译成数字（模型很爱写"周一"）；
    2. 同名同节次的多条合并周次——模型常把单周、双周拆成两格，不合并的话
       课表上会出现两条一模一样的课，只有周次不同。

    返回的字典里带一个 confidence 字段供确认对话框排序/勾选用，写库前会摘掉。
    """
    slots = slots_of({})
    out: Dict[tuple, Dict[str, Any]] = {}
    order: List[tuple] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        raw = dict(row)
        day = day_from(raw.get("day") if raw.get("day") not in (None, "") else raw.get("weekday"))
        if day:
            raw["day"] = day
        item = normalize_item(raw, slots)
        if item is None:
            continue
        try:
            item["confidence"] = min(1.0, max(0.0, float(raw.get("confidence", 1.0))))
        except (TypeError, ValueError):
            item["confidence"] = 1.0

        key = (item["name"], item["day"], item["start"], item["end"])
        kept = out.get(key)
        if kept is None:
            out[key] = item
            order.append(key)
        else:
            kept["weeks"] = sorted(set(kept["weeks"]) | set(item["weeks"]))
            kept["room"] = kept.get("room") or item.get("room")
            kept["teacher"] = kept.get("teacher") or item.get("teacher")
            kept["confidence"] = min(kept["confidence"], item["confidence"])
    return [out[k] for k in order]


# --------------------------------------------------------------------------
# 上课提醒：把"今天第几节"换算成具体时刻
# --------------------------------------------------------------------------
def classes_today(data: Dict[str, Any], now: Optional[datetime] = None
                  ) -> List[Tuple[Dict[str, Any], datetime]]:
    """今天要上的课 + 每节课的开始时刻，按时间排好。

    提醒引擎只关心"什么时候该弹"，所以这里直接把节次换算成 datetime，
    引擎那边不用再懂 slots 和 item_span。
    """
    now = now or datetime.now()
    slots = slots_of(data)
    out: List[Tuple[Dict[str, Any], datetime]] = []
    for item in day_items(data, now.date()):
        start, _end, _s, _e = item_span(item, slots)
        out.append((item, datetime.combine(now.date(), time(start // 60, start % 60))))
    return out


# --------------------------------------------------------------------------
# 查询
# --------------------------------------------------------------------------
def active(item: Dict[str, Any], week: int) -> bool:
    weeks = item.get("weeks")
    if not weeks:
        return True
    return week in weeks


def item_span(item: Dict[str, Any], slots: List[Dict[str, Any]]
              ) -> Tuple[int, int, str, str]:
    """返回 (开始分钟, 结束分钟, "HH:MM", "HH:MM")。"""
    table = {s["node"]: s for s in slots}
    first = table.get(int(item.get("start") or 1)) or slots[0]
    last = table.get(int(item.get("end") or item.get("start") or 1)) or first
    return (_minutes(first["start"]), _minutes(last["end"], (9, 30)),
            first["start"], last["end"])


def day_items(data: Dict[str, Any], day: Optional[date] = None) -> List[Dict[str, Any]]:
    """某一天要上的课，按开始时间排好。"""
    today = day or date.today()
    week = week_no(data, today)
    slots = slots_of(data)
    items = [i for i in (data.get("items") or [])
             if int(i.get("day") or 0) == today.isoweekday() and active(i, week)]
    items.sort(key=lambda i: (int(i.get("start") or 0), str(i.get("name") or "")))
    return items


def current_next(data: Dict[str, Any], now: Optional[datetime] = None
                 ) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """(正在上的课, 下一节课)。都没有就是 (None, None)。"""
    now = now or datetime.now()
    slots = slots_of(data)
    cur = None
    nxt = None
    minute = now.hour * 60 + now.minute
    for item in day_items(data, now.date()):
        start, end, _s, _e = item_span(item, slots)
        if start <= minute < end:
            cur = item
        elif minute < start:
            nxt = item
            break
    return cur, nxt


def next_occurrence(item: Dict[str, Any], data: Dict[str, Any],
                    now: Optional[datetime] = None) -> Optional[datetime]:
    """下一次要上这门课的时刻（今天还没开始就算今天）。"""
    now = now or datetime.now()
    slots = slots_of(data)
    start, _end, _s, _e = item_span(item, slots)
    for offset in range(0, 140):
        day = (now + timedelta(days=offset)).date()
        if day.isoweekday() != int(item.get("day") or 0):
            continue
        if not active(item, week_no(data, day)):
            continue
        moment = datetime.combine(day, time(start // 60, start % 60))
        if moment > now:
            return moment
    return None


def to_task(item: Dict[str, Any], data: Dict[str, Any],
            now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """把一节课变成一条日程，交给统一提醒引擎去催。"""
    when = next_occurrence(item, data, now)
    if when is None:
        return None
    bits = [x for x in (item.get("room"), item.get("teacher")) if x]
    return {
        "title": "上课：{}".format(item.get("name") or ""),
        "due": when.strftime("%Y-%m-%d %H:%M"),
        "due_hint": "第 {}–{} 节".format(item.get("start"), item.get("end")),
        "notes": " · ".join(bits),
        "someday": False,
        "source": "课表",
    }
