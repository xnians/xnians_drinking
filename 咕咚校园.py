# -*- coding: utf-8 -*-
"""咕咚校园 · 桌面助手（功能整合版）

双击本文件或同目录的「启动.vbs」即可运行。只用 Python 标准库 + tkinter。

六个页面：
    今日    今天该做的一屏看完：喝了几杯、还剩几杯、今天有什么事、下次提醒几点
    课表    周课表、今日课程与下节课倒计时、WakeUp 课表导入
    喝水    打卡、糖分、周趋势、热力图、人设陪伴
    专注    番茄钟与专注统计，专注期间喝水提醒自动让路
    日程    待办分区、手动录入、截图识别
    设置    提醒策略、饮水目标、AI 接口、外观、数据导出

统一提醒：喝水提醒和日程提醒共用 gd/remind.py 一个引擎、一个弹窗。
"""

from __future__ import annotations

import os
import queue
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gd import APP_NAME, VERSION, autostart, content, focus, hotkey, remind, water  # noqa: E402
from gd.page_course import CoursePage  # noqa: E402
from gd.page_focus import FocusPage  # noqa: E402
from gd.page_settings import SettingsPage  # noqa: E402
from gd.page_tasks import TasksPage  # noqa: E402
from gd.page_today import TodayPage  # noqa: E402
from gd.page_water import WaterPage  # noqa: E402
from gd.paths import DATA_FILE  # noqa: E402
from gd.store import Store  # noqa: E402
from gd.theme import set_dpi_awareness, t  # noqa: E402
from gd.widgets import NavItem, Toast, draw_icon, image, round_rect  # noqa: E402

PAGES = (
    ("today", "今日", "sun", TodayPage),
    ("course", "课表", "book", CoursePage),
    ("water", "喝水", "drop", WaterPage),
    ("focus", "专注", "target", FocusPage),
    ("tasks", "日程", "calendar", TasksPage),
    ("settings", "设置", "gear", SettingsPage),
)

# 侧栏基准宽度（字号倍率 1.0 时）。200 太窄、300 在普通窗口里又占地方，
# 240 是折中；窗口放大后由 t.ui 自动带宽到 280 左右。
SIDE_BASE = 240
NAV_H_BASE = 54
NAV_GAP = 16          # 导航项离侧栏左右边缘的距离


class App(tk.Tk):
    def __init__(self) -> None:
        set_dpi_awareness()
        super().__init__()
        self.store = Store()
        t.use(self.store.ui.get("theme") or "light")
        t.install(self)

        self.engine = remind.Engine(self.store)
        self.engine.prime()
        self.flash = ""
        self._toast: Toast | None = None
        self._page = ""
        self._pages: dict = {}
        self._ui_job = None
        self._hotkeys = None
        self._hotkey_q: "queue.Queue[int]" = queue.Queue()
        self.ai_advice: dict = {}       # 设置页「AI 评估」的结果，重建界面后还在
        # 专注状态挂在窗口上而不是页面里：窗口放大时整页会重建，放页面里就归零了
        self.focus = focus.fresh(self.store)

        self.title("{} · 桌面助手 {}".format(APP_NAME, VERSION))
        self.configure(bg=t.p["bg"])
        self.minsize(t.px(SIDE_BASE + 720), t.px(620))
        w, h = t.px(SIDE_BASE + 900), t.px(690)
        x = max(0, (self.winfo_screenwidth() - w) // 2)
        y = max(0, (self.winfo_screenheight() - h) // 2 - 20)
        self.geometry("{}x{}+{}+{}".format(w, h, x, y))
        icon = image("brand/logo.png")
        if icon:
            try:
                self.iconphoto(True, icon)
            except Exception:
                pass

        self._build()
        # 滚轮统一在窗口这一层接，再交给当前页面自己滚（只在启动时绑一次，
        # 切换主题会重建界面，绑在 _build 里会越绑越多、一格滚好几屏）。
        self.bind_all("<MouseWheel>", self._on_wheel, add="+")
        self.bind("<Configure>", self._on_configure)   # 窗口大小变了，字号跟着走
        self._bind_shortcuts()
        try:
            autostart.repair()         # 程序挪过位置就把启动项里的旧路径改掉
        except Exception:
            pass
        # 热键要在第一页搭起来之前注册好：设置页会读实际键位来显示
        if self.store.shell.get("hotkey", True):
            self.start_hotkeys()
        self.after(150, self._pump_hotkeys)
        self.goto(self.store.ui.get("page") or "today")
        self._update_status()          # 侧栏"下次提醒"别等第一次 tick 才有值
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(1500, self._tick)
        self.after(1000, self._clock)
        self.after(1000, self._focus_loop)

    # ------------------------------------------------------------------ 布局
    @staticmethod
    def _side_w() -> int:
        """侧栏宽度跟着字号倍率走：普通窗口 240，全屏时约 283。"""
        return int(round(SIDE_BASE * t.ui))

    def _build(self) -> None:
        side_w = self._side_w()
        nav_w = side_w - NAV_GAP * 2
        nav_h = int(round(NAV_H_BASE * t.ui))
        self.side = tk.Frame(self, bg=t.p["sidebar"], width=side_w)
        self.side.pack(side="left", fill="y")
        self.side.pack_propagate(False)
        tk.Frame(self, bg=t.p["line"], width=1).pack(side="left", fill="y")

        brand = tk.Frame(self.side, bg=t.p["sidebar"])
        brand.pack(fill="x", padx=t.px(14), pady=(t.px(20), t.px(16)))
        logo = image("brand/logo.png", t.px(40))
        if logo:
            tk.Label(brand, image=logo, bg=t.p["sidebar"]).pack(side="left")
        box = tk.Frame(brand, bg=t.p["sidebar"])
        box.pack(side="left", padx=(t.px(9), 0))
        tk.Label(box, text=APP_NAME, bg=t.p["sidebar"], fg=t.p["text"],
                 font=t.f(14, "bold"), anchor="w").pack(anchor="w")
        tk.Label(box, text="桌面助手 v" + VERSION, bg=t.p["sidebar"], fg=t.p["faint"],
                 font=t.f(9), anchor="w").pack(anchor="w")

        self.navs = {}
        for key, label, icon_name, _cls in PAGES:
            item = NavItem(self.side, icon_name, label,
                           command=lambda k=key: self.goto(k),
                           width=nav_w, height=nav_h, bg=t.p["sidebar"])
            item.pack(padx=NAV_GAP, pady=3)
            self.navs[key] = item

        tk.Frame(self.side, bg=t.p["sidebar"]).pack(fill="both", expand=True)

        status = tk.Frame(self.side, bg=t.p["card_alt"])
        status.pack(fill="x", padx=NAV_GAP, pady=(0, 12))
        inner = tk.Frame(status, bg=t.p["card_alt"])
        inner.pack(fill="x", padx=t.px(14), pady=t.px(11))
        tk.Label(inner, text="下次提醒", bg=t.p["card_alt"], fg=t.p["muted"],
                 font=t.f(10), anchor="w").pack(anchor="w")
        self.lb_next = tk.Label(inner, text="—", bg=t.p["card_alt"], fg=t.p["text"],
                                font=t.f(14, "bold"), anchor="w")
        self.lb_next.pack(anchor="w", pady=(2, 0))
        self.lb_next_sub = tk.Label(inner, text="", bg=t.p["card_alt"], fg=t.p["muted"],
                                    font=t.f(10), anchor="w")
        self.lb_next_sub.pack(anchor="w")

        theme_cv = tk.Canvas(self.side, height=t.px(44), bg=t.p["sidebar"],
                             highlightthickness=0, bd=0, cursor="hand2")
        theme_cv.pack(fill="x", padx=NAV_GAP, pady=(0, 16))
        self._theme_cv = theme_cv
        theme_cv.bind("<Button-1>", lambda e: self.toggle_theme())
        theme_cv.bind("<Configure>", lambda e: self._draw_theme_btn())

        self.content = tk.Frame(self, bg=t.p["bg"])
        self.content.pack(side="left", fill="both", expand=True)

    def _on_wheel(self, event) -> None:
        try:
            widget = event.widget
            if not isinstance(widget, tk.Misc) or widget.winfo_toplevel() is not self:
                return
            page = self._pages.get(self._page)
            if page is not None:
                page.scroll.wheel(event)
        except Exception:
            pass

    def _draw_theme_btn(self) -> None:
        cv = self._theme_cv
        cv.delete("all")
        w = cv.winfo_width() or (self._side_w() - NAV_GAP * 2)
        h = t.px(44)
        round_rect(cv, 0, 0, w, h, t.px(12), t.p["card_alt"])
        icon = "moon" if not t.dark else "sun"
        draw_icon(cv, icon, t.px(26), h / 2, t.px(19), t.p["muted"], 1.6)
        cv.create_text(t.px(50), h / 2, text="切换到深色" if not t.dark else "切换到浅色",
                       anchor="w", font=t.f(11.5), fill=t.p["muted"])

    # -------------------------------------------------------------- 自适应字号
    def _on_configure(self, event) -> None:
        """窗口拖动时 Configure 会连发几十次，攒到停手再算，避免来回重建。"""
        if getattr(event, "widget", None) is not self:
            return
        if self._ui_job:
            try:
                self.after_cancel(self._ui_job)
            except tk.TclError:
                pass
        self._ui_job = self.after(260, self._apply_ui_for_size)

    def _apply_ui_for_size(self) -> None:
        self._ui_job = None
        try:
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        if w < 320 or h < 320:
            return
        if t.set_ui(self._ui_target(w)):
            # 命名字体已经当场变大，但按钮、进度环这些按下字号量出来的尺寸要重排一遍
            self._rebuild_all()

    @staticmethod
    def _ui_target(w: int) -> float:
        """窗口宽度 / 基准宽度，再开方压一压：全屏字大一点，但别大到排版变形。"""
        ratio = float(w) / (1180.0 * t.scale)
        return max(1.0, min(1.22, ratio ** 0.62))

    # ------------------------------------------------------------------ 页面
    def goto(self, name: str) -> None:
        if name not in dict((k, 1) for k, *_ in PAGES):
            name = "today"
        if self._page == name:
            self._pages[name].refresh()
            return
        if self._page and self._page in self._pages:
            self._pages[self._page].pack_forget()
        if name not in self._pages:
            cls = dict((k, c) for k, _l, _i, c in PAGES)[name]
            self._pages[name] = cls(self, self.content)
        self._page = name
        self.flash = ""
        page = self._pages[name]
        page.pack(fill="both", expand=True, padx=t.px(18), pady=(t.px(14), 0))
        page.refresh()
        page.scroll.refit()
        page.scroll.to_top()
        for key, item in self.navs.items():
            item.set_active(key == name)
        self.store.ui["page"] = name
        self.store.save()

    def refresh(self) -> None:
        if self._page in self._pages:
            self._pages[self._page].refresh()
        self._update_status()

    def _rebuild_all(self) -> None:
        page = self._page
        for child in self.winfo_children():
            child.destroy()
        self._pages.clear()
        self._page = ""
        self._build()
        self.goto(page)
        self._update_status()

    # ------------------------------------------------------------------ 行为
    def save(self) -> None:
        self.store.save()

    def say(self) -> str:
        role = self.store.companion.get("role", "shuijing")
        scene = content.scene_for(self.store.tasks)
        line = content.pick(role, scene, avoid=self.store.companion.get("last_line", ""))
        self.store.companion["last_line"] = line
        return line

    def add_cup(self, kind: str = "water", sugar: float = 0.0, name: str = "",
                ml: int = water.ML_PER_CUP) -> None:
        self.store.water  # noqa: B018
        water.add(self.store.water, kind, sugar, name, ml)
        goal = int(self.store.water.get("goal", 8))
        done = water.cups(self.store.water, water.today_key())
        role = self.store.companion.get("role", "shuijing")
        if done == goal:
            self.flash = "今日 {} 杯目标完成，{}".format(done, content.feedback(role))
        else:
            self.flash = content.feedback(role, avoid=self.store.companion.get("last_line", ""))
        self.store.companion["last_line"] = self.flash
        self.save()
        self.refresh()

    def undo_cup(self) -> None:
        item = water.undo(self.store.water)
        self.flash = "已撤销一条记录" if item else "今天还没有可撤销的记录"
        self.save()
        self.refresh()

    def set_role(self, role: str) -> None:
        self.store.companion["role"] = role
        self.store.companion["last_line"] = ""
        self.flash = content.mood_line(role)
        self.save()
        self.refresh()

    def toggle_theme(self) -> None:
        t.use("light" if t.dark else "dark")
        self.store.ui["theme"] = t.name
        self.save()
        self.configure(bg=t.p["bg"])
        self._rebuild_all()

    # ------------------------------------------------------------------ 快捷键
    def _bind_shortcuts(self) -> None:
        """窗口内快捷键，只在启动时绑一次（bind_all 会一直生效）。

        Ctrl+1~4 切页、Ctrl+N 新建日程、F5 刷新、Esc 关掉提醒弹窗。
        全局热键是另一套，见 gd/hotkey.py。
        """
        for i, (key, _label, _icon, _cls) in enumerate(PAGES):
            self.bind_all("<Control-Key-{}>".format(i + 1),
                          lambda e, k=key: self._jump(k))
        self.bind_all("<Control-Key-n>", lambda e: self._new_task())
        self.bind_all("<F5>", lambda e: self.refresh())
        self.bind_all("<Escape>", lambda e: self._close_toast())
        # 点空白处要能把焦点从输入框收回来，见 _blur_editing
        self.bind_all("<Button-1>", self._blur_editing, add="+")

    # 这些类别的控件自己会吃焦点，点它们的时候不该被抢走
    TEXT_CLASSES = ("Entry", "TEntry", "Text", "Spinbox", "TSpinbox",
                    "TCombobox", "Combobox")

    def _blur_editing(self, event) -> None:
        """点到非输入控件上时，把键盘焦点还给窗口。

        tkinter 只在"点到的控件本身能接受焦点"时才转移焦点；点到 Frame / Canvas /
        Label 上一律不动，于是输入框一旦聚焦就再也退不出去：光标一直闪、卡片描边
        一直亮，还以为是卡住了。这里补一手，顺便触发 FocusOut 把值提交掉。
        """
        widget = getattr(event, "widget", None)
        if widget is None:
            return
        try:
            if widget.winfo_toplevel() is not self:
                return                      # 提醒弹窗、日期弹层里的点击不归这里管
            if widget.winfo_class() in self.TEXT_CLASSES:
                return                      # 点到另一个输入框，让它自己接
            focused = self.focus_get()
            if focused is not None and focused.winfo_class() in self.TEXT_CLASSES:
                self.focus_set()
        except (tk.TclError, KeyError):
            pass

    def _jump(self, key: str) -> str:
        self.goto(key)
        return "break"

    def _new_task(self) -> str:
        self.goto("tasks")
        page = self._pages.get("tasks")
        if page is not None and hasattr(page, "add_item"):
            page.add_item()
        return "break"

    def _close_toast(self) -> str:
        if self._toast is not None:
            self._toast.close()
            return "break"
        return ""

    # ---- 全局热键：注册在独立线程，动作回到主线程执行 ----
    def start_hotkeys(self) -> bool:
        if self._hotkeys is not None:
            self.stop_hotkeys()
        self._hotkeys = hotkey.Hotkeys(self._hotkey_q)
        return bool(self._hotkeys.ok)

    def stop_hotkeys(self) -> None:
        if self._hotkeys is not None:
            try:
                self._hotkeys.close()
            except Exception:
                pass
            self._hotkeys = None

    def hotkey_info(self) -> str:
        """给设置页显示一行状态。"""
        if self._hotkeys is None:
            return "未启用"
        if self._hotkeys.ok:
            return self._hotkeys.message or "已生效"
        return self._hotkeys.message or "注册失败"

    def hotkey_labels(self) -> dict:
        """实际注册成功的键位（首选被占用时会换键），没开就返回默认键位。"""
        if self._hotkeys is not None and self._hotkeys.labels:
            return dict(self._hotkeys.labels)
        return hotkey.default_labels()

    def _pump_hotkeys(self) -> None:
        """热键线程只往队列里放编号，界面这边的动作一律在主线程做。"""
        try:
            while True:
                code = self._hotkey_q.get_nowait()
                self._do_hotkey(code)
        except queue.Empty:
            pass
        except Exception as exc:
            self._log(exc)
        self.after(150, self._pump_hotkeys)

    def _do_hotkey(self, code: int) -> None:
        if code == 1:
            self.add_cup("water")
            self._notice("已记一杯水", "Ctrl+Alt+W · 不用切窗口")
        elif code == 2:
            self._show_window()
        elif code == 3:
            self.toggle_remind()

    def _show_window(self) -> None:
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
            self.attributes("-topmost", True)
            self.after(420, lambda: self.attributes("-topmost", False))
        except Exception:
            pass

    def toggle_remind(self) -> None:
        cfg = self.store.remind
        cfg["enabled"] = not bool(cfg.get("enabled", True))
        self.save()
        self.refresh()
        if cfg["enabled"]:
            self._notice("提醒已恢复", "到点会照常弹窗")
        else:
            self._notice("提醒已暂停", "记录和统计照常，Ctrl+Alt+R 可以再打开")

    def _notice(self, title: str, body: str = "") -> None:
        """轻提示：只有一个「知道了」的弹窗，用于热键反馈。"""
        if self._toast is not None:
            try:
                self._toast.close()
            except Exception:
                pass
        self._toast = Toast(self, [remind.Event("task", title, body)],
                            quote="", notice=True, on_close=self._toast_closed)

    # ------------------------------------------------------------------ 提醒
    def _tick(self) -> None:
        try:
            now = datetime.now()
            events = self.engine.collect(now)
            # 专注进行中先不吵：喝水提醒直接丢掉，不要去改 last_water_at，
            # 这一轮结束后 due 还停在原地，下一个 tick 自然会补一次
            if self._focus_quiet():
                events = [e for e in events if e.kind != "water"]
            if events and self._toast is None:
                self.engine.mark_fired(events, now)
                self._show_toast(events)
            self._update_status()
        except Exception as exc:                      # 提醒不能把主程序带崩
            self._log(exc)
        self.after(remind.TICK_MS, self._tick)

    def _show_toast(self, events) -> None:
        quote = ""
        if any(e.kind == "water" for e in events):
            role = self.store.companion.get("role", "shuijing")
            quote = content.pick(role, content.scene_for(self.store.tasks),
                                 avoid=self.store.companion.get("last_line", ""))
            self.store.companion["last_line"] = quote
        if self.store.remind.get("sound", True):
            self._beep()
        self._toast = Toast(
            self, events, quote=quote,
            on_drink=lambda: self.add_cup("water"),
            on_snooze=lambda: self.engine.snooze(),
            on_task=lambda: self.goto("tasks"),
            on_close=self._toast_closed,
        )
        self.store.save()
        self.refresh()

    # ------------------------------------------------------------------ 专注
    def _focus_quiet(self) -> bool:
        """专注进行中（正在跑、且是工作段）就不弹喝水提醒。"""
        return bool(self.focus.get("running")) and self.focus.get("mode") == "work"

    def _focus_loop(self) -> None:
        """每秒推一格。页面在就同步画一下环，不在也不影响计时。"""
        try:
            if self.focus.get("running") and focus.tick(self.focus):
                self._focus_done()
            page = self._pages.get("focus")
            if page is not None and self._page == "focus":
                page.on_tick()
        except Exception as exc:                      # 计时的异常不能吃掉主循环
            self._log(exc)
        try:
            self.after(1000, self._focus_loop)
        except tk.TclError:
            pass

    def _focus_done(self) -> None:
        st = self.focus
        entry = focus.complete(st, self.store)
        self.store.save()
        if entry.get("mode") == "work":
            rounds = focus.rounds_before_long(self.store)
            long_due = st.get("round", 0) % rounds == 0
            focus.switch(st, self.store, "long" if long_due else "short")
            tail = ("该长休 {} 分钟了".format(focus.minutes(self.store, "long"))
                    if long_due else
                    "休息 {} 分钟".format(focus.minutes(self.store, "short")))
            self._notice("第 {} 轮完成".format(st.get("round") or 0),
                         "{} 分钟已记入今天 · {}".format(entry.get("min") or 0, tail))
        else:
            focus.switch(st, self.store, "work")
            self._notice("休息结束",
                         "下一轮 {} 分钟，点「开始」继续".format(
                             focus.minutes(self.store, "work")))
        if self.store.remind.get("sound", True):
            self._beep()
        self.refresh()

    @staticmethod
    def _beep() -> None:
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            pass

    def _toast_closed(self) -> None:
        self._toast = None
        self.refresh()

    def _update_status(self) -> None:
        try:
            nxt = self.engine.next_reminder()
            if nxt is None:
                self.lb_next.configure(text="已关闭" if not self.store.remind.get("enabled", True)
                                       else "今天没有待提醒")
                self.lb_next_sub.configure(text="")
                return
            when, kind, label = nxt
            delta = when - datetime.now()
            mins = int(delta.total_seconds() // 60)
            if mins < 0:
                text = "现在"
            elif mins < 60:
                text = "{} 分钟后".format(max(1, mins))
            else:
                text = when.strftime("%H:%M")
            self.lb_next.configure(text=text)
            self.lb_next_sub.configure(text="{} · {}".format(when.strftime("%H:%M"), label))
        except Exception:
            pass

    def _clock(self) -> None:
        self._update_status()
        self.after(30000, self._clock)

    # ------------------------------------------------------------------ 其他
    @staticmethod
    def _log(exc: Exception) -> None:
        try:
            with Path(DATA_FILE).with_name("gd.log").open("a", encoding="utf-8") as fh:
                fh.write("{} {}: {}\n".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                              type(exc).__name__, exc))
        except OSError:
            pass

    def _close(self) -> None:
        self.stop_hotkeys()
        if self._ui_job:
            try:
                self.after_cancel(self._ui_job)
            except tk.TclError:
                pass
            self._ui_job = None
        try:
            self.store.save()
        except Exception:
            pass
        self.destroy()


def main() -> None:
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
