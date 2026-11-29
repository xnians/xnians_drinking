# -*- coding: utf-8 -*-
"""hotkey.py —— Windows 全局快捷键

和窗口内的按键不是一回事：窗口最小化、焦点在别的程序上时也要能按。
做法是开一个隐藏窗口 + 一条独立线程跑消息循环，等系统把 WM_HOTKEY 投过来；
线程里**绝不碰 tkinter**，只把动作编号丢进队列，主线程定时取走执行
（见 App._pump_hotkeys）。注册失败（键位被别的软件占了）只降级，不影响主功能。
"""

from __future__ import annotations

import ctypes
import queue
import sys
import threading
import time
from typing import Dict, Tuple

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000

# 动作编号 → (说明, 依次尝试的 (Virtual-Key, 修饰键, 显示名))
# 首选键位被别的软件抢了（输入法、截图工具很常见）就顺位试下一个，
# 界面上显示的是**真正注册成功**的那一组，不糊弄人。
PLAN: Dict[int, Tuple[str, Tuple[Tuple[int, int, str], ...]]] = {
    1: ("记一杯水", ((0x57, MOD_CONTROL | MOD_ALT, "Ctrl+Alt+W"),
                    (0x57, MOD_CONTROL | MOD_SHIFT, "Ctrl+Shift+W"),
                    (0x45, MOD_CONTROL | MOD_ALT, "Ctrl+Alt+E"))),
    2: ("唤出窗口", ((0x44, MOD_CONTROL | MOD_ALT, "Ctrl+Alt+D"),
                    (0x44, MOD_CONTROL | MOD_SHIFT, "Ctrl+Shift+D"))),
    3: ("暂停 / 恢复提醒", ((0x52, MOD_CONTROL | MOD_ALT, "Ctrl+Alt+R"),
                          (0x52, MOD_CONTROL | MOD_SHIFT, "Ctrl+Shift+R"))),
}


def describe(labels: Dict[int, str]) -> str:
    """拼成一行人话：Ctrl+Alt+W 记一杯水 · Ctrl+Alt+D 唤出窗口 …"""
    return " · ".join("{} {}".format(labels[cid], PLAN[cid][0])
                      for cid in sorted(PLAN) if cid in labels)


def default_labels() -> Dict[int, str]:
    return {cid: PLAN[cid][1][0][2] for cid in PLAN}


class Hotkeys:
    WM_HOTKEY = 0x0312
    WM_CLOSE_LOOP = 0x0400 + 55          # WM_APP + 55，自己给自己发的退出信号
    CLASS = "GdCampusHotkey"

    def __init__(self, sink: "queue.Queue[int]") -> None:
        self.sink = sink
        self.ok = False
        self.failed: Tuple[str, ...] = ()
        self.message = ""
        self.labels: Dict[int, str] = {}
        self.hwnd = None
        self._alive = True
        self._thread = None
        self._proc_ref = None
        self._hinst = None
        self._class_registered = False
        if sys.platform != "win32":
            self.message = "只有 Windows 支持全局快捷键"
            return
        try:
            ready = threading.Event()
            self._thread = threading.Thread(target=self._run, args=(ready,), daemon=True,
                                            name="gd-hotkey")
            self._thread.start()
            ready.wait(3.0)
            self.ok = bool(self.hwnd)
        except Exception as exc:                       # noqa: BLE001
            self.message = "{}: {}".format(type(exc).__name__, exc)
            self.ok = False

    # ------------------------------------------------------------------ 线程
    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == self.WM_HOTKEY:
                self.sink.put(int(wparam))
            elif msg == self.WM_CLOSE_LOOP:
                self._alive = False
        except Exception:                              # noqa: BLE001
            pass
        return ctypes.windll.user32.DefWindowProcW(ctypes.c_void_p(hwnd), msg,
                                                   ctypes.c_size_t(wparam),
                                                   ctypes.c_void_p(lparam))

    def _run(self, ready: threading.Event) -> None:
        from ctypes import wintypes as wt

        WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_void_p, wt.HWND, wt.UINT, ctypes.c_size_t,
                                     ctypes.c_size_t)

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC),
                        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                        ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                        ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                        ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]

        class MSG(ctypes.Structure):
            _fields_ = [("hwnd", wt.HWND), ("message", wt.UINT),
                        ("wParam", ctypes.c_size_t), ("lParam", ctypes.c_size_t),
                        ("time", wt.DWORD), ("pt", wt.POINT)]

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        try:
            proc = WNDPROC(self._wndproc)              # 方法名和引用别混：_wndproc 是回调
            self._proc_ref = proc                      # 必须留住引用，否则会被 GC 回收
            hinst = kernel32.GetModuleHandleW(None)
            cls = WNDCLASSW()
            cls.lpfnWndProc = proc
            cls.hInstance = hinst
            cls.lpszClassName = self.CLASS
            if not user32.RegisterClassW(ctypes.byref(cls)):
                raise OSError("RegisterClassW 失败")
            self._class_registered, self._hinst = True, hinst
            hwnd = user32.CreateWindowExW(0, self.CLASS, self.CLASS, 0, 0, 0, 0, 0,
                                          None, None, hinst, None)
            if not hwnd:
                raise OSError("CreateWindowExW 失败")
            self.hwnd = hwnd
            failed = []
            for hid in sorted(PLAN):
                name, options = PLAN[hid]
                for vk, mods, label in options:
                    if user32.RegisterHotKey(hwnd, hid, mods | MOD_NOREPEAT, vk):
                        self.labels[hid] = label
                        break
                else:
                    failed.append(name)
            self.failed = tuple(failed)
            if failed:
                self.message = "{} 没注册上".format("、".join(failed))
            elif any(self.labels.get(hid) != PLAN[hid][1][0][2] for hid in self.labels):
                self.message = "已生效 · 首选键位被占用，已换键"
        except Exception as exc:                       # noqa: BLE001
            self.message = "{}: {}".format(type(exc).__name__, exc)
            self.hwnd = None
        ready.set()
        if not self.hwnd:
            return

        msg = MSG()
        while self._alive:
            try:
                while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0x0001):
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
            except Exception:                          # noqa: BLE001
                pass
            time.sleep(0.05)

        for hid in list(self.labels):
            try:
                user32.UnregisterHotKey(hwnd, hid)
            except Exception:                          # noqa: BLE001
                pass
        try:
            user32.DestroyWindow(hwnd)
        except Exception:                              # noqa: BLE001
            pass

    # ------------------------------------------------------------------ 关闭
    def close(self) -> None:
        self._alive = False
        if self.hwnd is not None:
            try:
                ctypes.windll.user32.PostMessageW(ctypes.c_void_p(self.hwnd),
                                                  self.WM_CLOSE_LOOP, 0, 0)
            except Exception:                          # noqa: BLE001
                pass
        # 等线程真的退出再注销窗口类，否则下次开启 RegisterClassW 会失败
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        if self._class_registered and self._hinst is not None:
            try:
                ctypes.windll.user32.UnregisterClassW(self.CLASS,
                                                      ctypes.c_void_p(self._hinst))
            except Exception:                          # noqa: BLE001
                pass
            self._class_registered = False
        self.hwnd = None
        self._thread = None
        self.ok = False
