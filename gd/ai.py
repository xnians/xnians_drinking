# -*- coding: utf-8 -*-
"""ai.py —— 唯一的大模型入口

两件事都用它：截图识别（parser.py 里的多模态请求）、AI 写一句鼓励（纯文本）。
配置只有一份，存在 data.json 的 ai 段，界面上只有「设置 · AI 接口」一处可以改。

设计上刻意"小"：不让模型做决策，只让它换个说法。数据算完了、结论定好了，
模型负责用某个人设的口吻说出来——这样即使模型抽风，也不会把统计数字说错。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from . import quotes, rules, water
from .parser import ParseError, ask


def ready(cfg: Dict[str, Any]) -> bool:
    return bool((cfg.get("base_url") or "").strip()
                and (cfg.get("model") or "").strip()
                and (cfg.get("api_key") or "").strip())


def _clean(text: str) -> str:
    from .content import clean as _glyph_clean
    line = (text or "").strip().strip('"“”').strip()
    line = line.splitlines()[0] if line else ""
    # 模型爱在句尾加 emoji，Tk 在 Windows 上画成方框或碎字形，统一按显示层规则清掉
    line = _glyph_clean(line).strip()
    return line[:80]


def encourage(cfg: Dict[str, Any], role: str, cups: int, goal: int,
              sugar: float, limit: float, scene_label: str) -> str:
    """按当天真实数据生成一句人设化的话。失败抛 ParseError，由界面提示。"""
    info = quotes.ROLES.get(role, quotes.ROLES["shuijing"])
    samples = (quotes.LINES.get("break", {}).get(role) or [])[:2]
    system = (
        "你是「{name}」，语气：{tag}。{desc}\n"
        "只回复一句话，20~40 个汉字，不要解释，不要加引号，不要写“好的”。".format(**info)
    )
    user = (
        "现在时间 {now}，场景：{scene}。\n"
        "今日目标 {goal} 杯，已喝 {cups} 杯；添加糖 {sugar:.0f} g，上限 {limit:.0f} g。\n"
        "参考语气（不要照抄）：{samples}\n"
        "请结合上面的真实数据，说一句催他喝水的话。".format(
            now=datetime.now().strftime("%H:%M"), scene=scene_label,
            goal=goal, cups=cups, sugar=sugar, limit=limit,
            samples=" / ".join(samples) or "随便说一句")
    )
    return _clean(ask(cfg, system, user, timeout=25))


def advise_goal(cfg: Dict[str, Any], advice: Dict[str, Any]) -> Dict[str, Any]:
    """让模型点评「按身体情况估出来的饮水量」，返回 {cups, text}。

    分工和别处一样：数字由 water.suggest_goal() 算好，模型只做判断和解释，
    而且它给的杯数会被夹回「估算值 ±1 杯」，越界就退回估算值——
    这样模型再飘也改不出一个荒唐的目标。
    """
    p = advice.get("profile") or {}
    sex = {"male": "男", "female": "女"}.get(p.get("sex"), "女")
    labels = {"activity": ("久坐不动", "轻度活动", "中等活动", "高强度 / 每天训练"),
              "climate": ("寒冷", "温和", "炎热 / 夏天"),
              "body": ("平时", "运动 / 出汗多", "熬夜 / 状态差")}
    index = {("activity", "low"): 0, ("activity", "light"): 1, ("activity", "mid"): 2,
             ("activity", "high"): 3, ("climate", "cold"): 0, ("climate", "mild"): 1,
             ("climate", "hot"): 2, ("body", "normal"): 0, ("body", "sweaty"): 1,
             ("body", "tired"): 2}
    desc = []
    for key in ("activity", "climate", "body"):
        table = labels[key]
        desc.append(table[index.get((key, p.get(key)), 1 if key == "activity" else 0)])

    system = ("你是校园场景下的饮水与作息顾问。只谈喝水和生活习惯，不做疾病诊断，"
              "遇到肾病、心血管病、孕期等特殊情况一律建议就医。"
              "回答必须是一行，形如：8|建议内容，竖线前是整数杯数，竖线后不超过 40 个汉字。")
    user = (
        "用户情况：{sex}性，体重 {weight:g} kg，活动量 {act}，所在环境 {cli}，"
        "当前状态 {body}。\n"
        "已按「体重 × 30 ml/kg，并以膳食指南（男 1700 / 女 1500 ml）兜底」估算出"
        "每天约 {ml} ml，按每杯 300 ml 折合 {cups} 杯。\n"
        "请判断这个量是否合适（可以在估算值上下调整，最多 3 杯），并给一条最容易执行的"
        "落地建议（比如怎么分配到上午、下午、晚上）。只回复一行，不要解释格式。"
    ).format(sex=sex, weight=float(p.get("weight") or 55), act=desc[0], cli=desc[1],
             body=desc[2], ml=advice.get("ml", 0), cups=advice.get("cups", 0))

    raw = ask(cfg, system, user, timeout=25)
    line = _clean(raw)
    cups, text = None, line
    for sep in ("|", "｜"):
        if sep in line:
            head, tail = line.split(sep, 1)
            digits = "".join(ch for ch in head if ch.isdigit())
            if digits:
                cups = int(digits)
            text = tail.strip() or line
            break
    else:
        digits = "".join(ch for ch in line[:3] if ch.isdigit())
        if digits:
            cups = int(digits)
            text = line.lstrip("0123456789 |｜:：").strip() or line

    est = int(advice.get("cups", 8))
    note = ""
    if cups is None:
        cups, note = est, "模型没给出杯数，按估算值"
    else:
        # 允许在估算值上下 3 杯（约 900 ml）内调整——再大就不是"建议"而是瞎猜了
        low = max(water.GOAL_MIN, est - 3)
        high = min(water.GOAL_MAX, est + 3)
        if cups < low:
            cups, note = low, "模型的数字比估算低太多，已收到下限"
        elif cups > high:
            cups, note = high, "模型的数字比估算高太多，已收到上限"
    cups = max(water.GOAL_MIN, min(water.GOAL_MAX, cups))
    return {"cups": cups, "text": text[:120], "note": note, "estimated": est}


def summarize_day(store) -> Optional[Dict[str, Any]]:
    """今日页顶部用的一句话小结（离线计算，不调模型）。"""
    w = store.water
    key = water.today_key()
    done = water.cups(w, key)
    goal = max(1, int(w.get("goal", 8)))
    now = datetime.now()
    todo = [i for i in store.tasks if i.get("status") == rules.STATUS_PENDING
            and (rules.parse_dt(i.get("due")) or now).date() == now.date()]
    return {"cups": done, "goal": goal, "tasks": len(todo)}
