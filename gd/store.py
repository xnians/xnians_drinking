# -*- coding: utf-8 -*-
"""store.py —— 唯一的数据层

整合版只保留 **一个** data.json。原来三份文件（config_water.json /
data_checkin.json / data_schedule.json）各自为政，同一个"今天喝了几杯"
存了两遍，是最典型的重复功能；这里合并成 water / tasks / companion / ai /
remind 五段，谁也不再单独落盘。

写盘走"临时文件 + os.replace"原子替换，写到一半断电不会把文件写坏。
"""

from __future__ import annotations

import copy
import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .paths import DATA_FILE

DEFAULT: Dict[str, Any] = {
    "version": 3,
    # ---- 饮水 ----
    "water": {
        "goal": 8,                 # 每日目标杯数
        "sugar_limit": 25.0,       # 每日添加糖上限（克），WHO 建议约 25g
        "log": {},                 # "2026-11-28": [{"t": "09:12", "kind": "water", ...}]
    },
    # ---- 日程 ----
    "tasks": {
        "items": [],               # 结构与「日程表」一致，直接复用 rules.py
    },
    # ---- 课表 ----
    "course": {
        "table_name": "我的课表",
        "semester_start": "",      # 空 = 以本周一为第 1 周
        "total_weeks": 18,
        # 作息表：改这里全体课程跟着变。第 1–4 节上午、5–8 下午、9–12 晚上
        "slots": [
            {"node": 1, "start": "08:00", "end": "08:45"},
            {"node": 2, "start": "08:50", "end": "09:35"},
            {"node": 3, "start": "09:55", "end": "10:40"},
            {"node": 4, "start": "10:45", "end": "11:30"},
            {"node": 5, "start": "13:30", "end": "14:15"},
            {"node": 6, "start": "14:20", "end": "15:05"},
            {"node": 7, "start": "15:25", "end": "16:10"},
            {"node": 8, "start": "16:15", "end": "17:00"},
            {"node": 9, "start": "18:30", "end": "19:15"},
            {"node": 10, "start": "19:20", "end": "20:05"},
            {"node": 11, "start": "20:15", "end": "21:00"},
            {"node": 12, "start": "21:05", "end": "21:50"},
        ],
        "items": [],               # {id, name, teacher, room, day(1-7), start, end, weeks[]}
        # 上课提醒：所有课表课程共用一套，不用逐门"顺便加进日程"
        "remind": {
            "enabled": True,
            "advance_min": 30,     # 提前多少分钟提醒
        },
    },
    # ---- 专注（番茄钟） ----
    "focus": {
        "work": 25,                # 专注分钟
        "short": 5,                # 短休
        "long": 15,                # 长休
        "rounds": 4,               # 几轮之后进长休
        "log": {},                 # "2026-11-28": [{"t": "09:25", "min": 25, "task": ""}]
    },
    # ---- 陪伴 ----
    "companion": {
        "role": "shuijing",        # xueba / tucao / shuijing
        "last_line": "",           # 上一条话术，避免连续重复
        "celebrated": "",          # 已弹过庆祝的日期，避免同一天反复庆祝
    },
    # ---- AI（全程序只此一处配置） ----
    "ai": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen3-vl-plus",
        "api_key": "",
    },
    # ---- 统一提醒 ----
    "remind": {
        "enabled": True,
        "water_interval": 45,      # 两次喝水提醒的最小间隔（分钟）
        "quiet_from": "23:00",     # 静默时段起
        "quiet_to": "07:00",       # 静默时段止
        "advance_min": 15,         # 日程提前多少分钟提醒，0 = 准点
        "snooze_min": 10,          # 「稍后再说」推后多久
        "sound": True,
        "last_water_at": "",       # 上次"提醒"的时间（不是喝水时间）
        "snooze_until": "",
        "fired": {},               # 日程提醒去重：{"<id>|<due>": "2026-11-28 20:10"}
    },
    # ---- 外壳：开机自启与全局快捷键 ----
    "shell": {
        "autostart": False,        # 往「启动」文件夹放 .vbs
        "hotkey": True,            # Ctrl+Alt+W / D / R
    },
    # ---- 外观 ----
    "ui": {
        "theme": "light",
        "page": "today",
        # 身体情况档案：饮水目标的估算依据（water.suggest_goal 用）
        "profile": {
            "sex": "female",
            "weight": 55.0,
            "activity": "light",
            "climate": "mild",
            "body": "normal",
            "applied": False,
        },
    },
}

LOG_KEEP_DAYS = 400


def _deep_default() -> Dict[str, Any]:
    return copy.deepcopy(DEFAULT)


def _merge(base: Dict[str, Any], raw: Any) -> Dict[str, Any]:
    """用 raw 里的值覆盖 base 的同名字段，缺的保持默认，多的丢弃。"""
    if not isinstance(raw, dict):
        return base
    for key, default in base.items():
        if key not in raw:
            continue
        val = raw[key]
        if isinstance(default, dict) and not isinstance(val, (list, str)):
            base[key] = _merge(default, val)
        elif isinstance(default, list):
            if isinstance(val, list):
                base[key] = val
        else:
            base[key] = val
    return base


# --------------------------------------------------------------------------
# 旧版数据迁移：三份文件 → 一份
# --------------------------------------------------------------------------
def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else None
    except (OSError, ValueError):
        return None


def migrate_legacy(folder: Path) -> Optional[Dict[str, Any]]:
    """把同目录下的旧数据并进新结构。一份都没有就返回 None。

    只做一次：迁移完 Store 会立刻写出 data.json，之后不再读旧文件。
    """
    water_old = _read_json(folder / "config_water.json")
    checkin_old = _read_json(folder / "data_checkin.json")
    sched_old = _read_json(folder / "data.json")      # 日程表原来的主文件
    if not any((water_old, checkin_old, sched_old)):
        return None

    data = _deep_default()
    today = datetime.now().strftime("%Y-%m-%d")

    # ---- 饮水：以喝水提醒那份为准（口径更细，带糖分） ----
    if water_old:
        data["water"]["goal"] = int(water_old.get("goal") or 8)
        data["water"]["sugar_limit"] = float(water_old.get("sugar_limit") or 25.0)
        day = str(water_old.get("day") or today)
        logs = water_old.get("logs") or []
        entries: List[Dict[str, Any]] = []
        for item in logs:
            if not isinstance(item, dict):
                continue
            entries.append({
                "t": str(item.get("time") or "00:00")[:5],
                "kind": "drink" if item.get("kind") == "drink" else "water",
                "ml": 300,
                "sugar": round(float(item.get("sugar") or 0.0), 1),
                "name": "",
            })
        if entries:
            data["water"]["log"][day] = entries
        history = water_old.get("history")
        if isinstance(history, dict):
            for key, cups in history.items():
                if not isinstance(cups, (int, float)) or int(cups) <= 0:
                    continue
                data["water"]["log"].setdefault(
                    str(key), [{"t": "12:00", "kind": "water", "ml": 300, "sugar": 0.0,
                                "name": "历史记录"} for _ in range(int(cups))])
        interval = water_old.get("interval_min")
        if isinstance(interval, int) and 5 <= interval <= 240:
            data["remind"]["water_interval"] = interval

    # ---- 打卡陪伴：只取人设，杯数不重复搬（同一个数不能存两遍） ----
    if checkin_old:
        role = checkin_old.get("role")
        if role in ("xueba", "tucao", "shuijing"):
            data["companion"]["role"] = role

    # ---- 日程表：条目 + 旧 AI 配置 ----
    if sched_old:
        items = sched_old.get("items")
        if isinstance(items, list):
            data["tasks"]["items"] = [i for i in items if isinstance(i, dict)]
        ai = sched_old.get("ai") or {}
        for key in ("base_url", "model", "api_key"):
            if ai.get(key):
                data["ai"][key] = ai[key]

    return data


# --------------------------------------------------------------------------
class Store:
    """读写 data.json；界面上所有改动最后都落到 save()。"""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path or DATA_FILE)
        self._repaired = False            # 读盘时修过数据 → 立刻写回去
        self.data: Dict[str, Any] = self._load()
        self.dirty = False
        if self._repaired:
            self.save()

    # ---------- 读 ----------
    def _load(self) -> Dict[str, Any]:
        if self.path.exists():
            raw = _read_json(self.path)
            if raw is not None:
                data = _merge(_deep_default(), raw)
                # 版本号以程序为准：旧 data.json 里写着 2，读完还是 3，
                # 免得"文件里 version 2、程序里跑 3"这种对不上号的困惑
                data["version"] = DEFAULT["version"]
                self._prune(data)
                self._fix_tasks(data)
                return data
            # 文件坏了：留个备份，不静默丢掉
            try:
                broken = self.path.with_name(
                    "data.broken-{}.json".format(datetime.now().strftime("%Y%m%d%H%M%S")))
                shutil.copy2(self.path, broken)
            except OSError:
                pass

        migrated = migrate_legacy(self.path.parent)
        data = migrated or _deep_default()
        if migrated is not None:
            self.data = data
            self.save()          # 迁移结果立刻落盘，只迁一次
        return data

    @staticmethod
    def _prune(data: Dict[str, Any]) -> None:
        log = data["water"].get("log")
        if not isinstance(log, dict):
            data["water"]["log"] = {}
            return
        keys = sorted(k for k in log if isinstance(log[k], list))
        for key in keys[:-LOG_KEEP_DAYS]:
            log.pop(key, None)

    def _fix_tasks(self, data: Dict[str, Any]) -> None:
        """修老版本编辑对话框留下的 `someday` 野键。

        那时候勾「不急」只是给条目加了个布尔键，`status` 没改，所以界面上没反应。
        这里把它兑现成真正的状态再删掉，用户之前点过的那些不至于白点。
        """
        items = data.get("tasks", {}).get("items")
        if not isinstance(items, list):
            return
        for item in items:
            if not isinstance(item, dict) or "someday" not in item:
                continue
            want = bool(item.pop("someday"))
            self._repaired = True
            # 只在仍是 pending 时兑现：取消勾选过的（False）或已完成的不动
            if want and (item.get("status") or "pending") == "pending":
                item["status"] = "someday"

    # ---------- 写 ----------
    def save(self) -> bool:
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2),
                           encoding="utf-8")
            os.replace(tmp, self.path)
            self.dirty = False
            return True
        except OSError:
            return False

    def touch(self) -> None:
        self.dirty = True

    # ---------- 便捷访问 ----------
    @property
    def water(self) -> Dict[str, Any]:
        return self.data["water"]

    @property
    def tasks(self) -> List[Dict[str, Any]]:
        return self.data["tasks"]["items"]

    @property
    def course(self) -> Dict[str, Any]:
        return self.data["course"]

    @property
    def focus(self) -> Dict[str, Any]:
        return self.data["focus"]

    @property
    def companion(self) -> Dict[str, Any]:
        return self.data["companion"]

    @property
    def remind(self) -> Dict[str, Any]:
        return self.data["remind"]

    @property
    def ai(self) -> Dict[str, Any]:
        return self.data["ai"]

    @property
    def shell(self) -> Dict[str, Any]:
        return self.data["shell"]

    @property
    def ui(self) -> Dict[str, Any]:
        return self.data["ui"]

    def export_to(self, path: Path) -> bool:
        try:
            Path(path).write_text(json.dumps(self.data, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
            return True
        except OSError:
            return False

    def import_from(self, path: Path) -> bool:
        raw = _read_json(Path(path))
        if raw is None:
            return False
        self.data = _merge(_deep_default(), raw)
        self._prune(self.data)
        return self.save()
