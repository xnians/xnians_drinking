# -*- coding: utf-8 -*-
"""content.py —— 按时间和日程挑话术

文案库是"场景 × 人设"的二维表，缺的是"什么时候算哪个场景"。这里补上这一层：

· 默认按钟点选场景（早八 / 课间 / 食堂 / 自习 / 晚自习 / 睡前）；
· 三天内有考试或硬截止的，整天切到"考试周"话术（这就是原方案里"课表联动"的
  轻量版：不读课表，读日程表，反正日程表本来就记着考试和 ddl）；
· 同一条不连出两次。
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Iterable, Optional

from . import quotes, rules

EXAM_WORDS = ("考试", "复习", "答辩", "作业", "截止", "ddl", "DDL", "期末", "期中", "论文")


# Tk 8.6 在 Windows 上画不好这几段符号：非 BMP 的 emoji 变空心方框，
# ✨✅☕ 这类 BMP 符号（U+2600–U+27BF）会拼成几个零碎的替换字形，比没有还难看。
_BAD_RANGES = ((0x2600, 0x27BF), (0x2B00, 0x2BFF), (0x1F000, 0x1FAFF),
               (0xFE00, 0xFE0F), (0x200D, 0x200D))


def clean(text: str) -> str:
    """去掉 Tk 画不出来的字符。

    文案原文保留在 quotes.py 里，只在显示前清一层。
    """
    if not text:
        return ""
    out = "".join(ch for ch in str(text)
                  if ord(ch) <= 0xFFFF
                  and not any(lo <= ord(ch) <= hi for lo, hi in _BAD_RANGES))
    return out.strip()

_HOUR_SCENE = (
    (6, 8, "dawn"),
    (8, 12, "break"),
    (12, 14, "meal"),
    (14, 18, "focus"),
    (18, 19, "meal"),
    (19, 22, "evening"),
    (22, 24, "night"),
)


def scene_for(tasks: Iterable[dict], now: Optional[datetime] = None) -> str:
    now = now or datetime.now()
    horizon = now + timedelta(days=3)
    for item in tasks:
        if item.get("status") == rules.STATUS_DONE:
            continue
        due = rules.parse_dt(item.get("due"))
        if due is None or not (now - timedelta(days=1) <= due <= horizon):
            continue
        text = str(item.get("title") or "") + str(item.get("notes") or "")
        if any(word in text for word in EXAM_WORDS):
            return "exam"
    for start, end, scene in _HOUR_SCENE:
        if start <= now.hour < end:
            return scene
    return "night" if now.hour >= 22 else "dawn"


def scene_label(scene: str) -> str:
    return quotes.SCENE_LABEL.get(scene, "日常")


def pick(role: str, scene: str, avoid: str = "") -> str:
    table = quotes.LINES.get(scene) or quotes.LINES["break"]
    lines = table.get(role) or table["shuijing"]
    pool = [x for x in lines if x != avoid] or list(lines)
    return clean(random.choice(pool))


def feedback(role: str, avoid: str = "") -> str:
    lines = quotes.FEEDBACK.get(role) or quotes.FEEDBACK["shuijing"]
    pool = [x for x in lines if x != avoid] or list(lines)
    return clean(random.choice(pool))


def streak_line(role: str, days: int) -> str:
    tpl = quotes.STREAK_LINES.get(role, quotes.STREAK_LINES["shuijing"])
    return clean(tpl.format(n=days))


def mood_line(role: str) -> str:
    return clean(quotes.MOOD_LINES.get(role, quotes.MOOD_LINES["shuijing"]))


def role_name(role: str) -> str:
    return quotes.ROLES.get(role, quotes.ROLES["shuijing"])["name"]


def role_tag(role: str) -> str:
    return quotes.ROLES.get(role, quotes.ROLES["shuijing"])["tag"]
