# -*- coding: utf-8 -*-
"""
SnapFrame —— 置顶红框连续截图工具（Windows）

用法
----
1. 双击 SnapFrame.exe 运行（或 python snapframe.py）。
2. 屏幕上出现半透明遮罩，按住鼠标左键拖出一个矩形，松手即确定截屏区域。
3. 红框出现，且永远置顶：
     红色四条边 + 四个角 = 可直接拖拽调整位置/大小（拖动工具条可整体移动）；
     红框内部是"真空"，不挡鼠标，框里的软件照常点、照常拖。
4. 红框右上角的白色工具条：
     [截屏] 把红框内部区域截成一张 PNG；
     [固定] 锁定红框（锁定后四条边也不再挡鼠标），按钮变成 [解除固定]；
     [×]    退出程序。
5. 截图保存到 <程序同目录>/screenshots/YYYY-MM-DD/ 下，文件名 001.png、002.png …
   同一天多次截图按序号递增；第二天自动新建文件夹。

注意
----
截图内容就是"此刻屏幕上该区域显示的东西"。红框本身永远在最上层不会被挡住，
但如果别的窗口盖住了该区域，截到的就是那个窗口的内容（这是屏幕截图的固有行为）。
"""

from __future__ import annotations

import ctypes
import sys
import time
import traceback
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import tkinter as tk

from PIL import ImageGrab

# ======================= 可调参数 =======================
BORDER_W = 3                # 红框线宽（像素）
COLOR_FRAME = "#FF0000"     # 红框颜色
HANDLE_SIZE = 12            # 四角拖拽柄边长
MIN_REGION = 8              # 允许的最小截屏区域
CAPTURE_LAYERED = True      # 截图时是否包含分层窗口（画面更贴近肉眼所见）
TOOLBAR_BG = "#FFFFFF"      # 白色按钮条
TOOLBAR_FG = "#111111"
TOOLBAR_HOVER = "#E8E8E8"
TOOLBAR_OUTLINE = "#000000"
FONT = ("Microsoft YaHei UI", 9)
FONT_BOLD = ("Microsoft YaHei UI", 9, "bold")
WATCHDOG_MS = 800           # 每隔多久把红框重新顶到最上层
# ========================================================

# ---------------- Win32 常量 / 函数 ----------------
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010

SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN = 76, 77
SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 78, 79

user32 = ctypes.windll.user32
user32.GetWindowLongW.restype = ctypes.c_long
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, ctypes.c_uint,
]
user32.SetWindowPos.restype = ctypes.c_bool

HWND_TOPMOST = ctypes.c_void_p(-1)          # (HWND)-1


# ---------------- 基础工具函数 ----------------
def enable_dpi_awareness() -> str:
    """必须在创建任何窗口之前调用，保证 Tk 坐标 == 屏幕物理像素。"""
    try:
        shcore = ctypes.windll.shcore
        shcore.SetProcessDpiAwareness.argtypes = [ctypes.c_int]
        shcore.SetProcessDpiAwareness.restype = ctypes.c_long
        if shcore.SetProcessDpiAwareness(2) == 0:   # PROCESS_PER_MONITOR_DPI_AWARE
            return "per-monitor"
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
        return "system"
    except Exception:
        return "none"


def virtual_screen() -> tuple[int, int, int, int]:
    x = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    y = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    w = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    h = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    if w <= 0 or h <= 0:
        x = y = 0
        w = user32.GetSystemMetrics(0)
        h = user32.GetSystemMetrics(1)
    return x, y, w, h


def _hwnd(win: tk.Misc) -> int:
    try:
        child = win.winfo_id()
    except tk.TclError:
        return 0
    parent = user32.GetParent(child)
    return parent or child


def get_exstyle(win: tk.Misc) -> int:
    hwnd = _hwnd(win)
    if not hwnd:
        return 0
    return user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF


def set_exstyle(win: tk.Misc, ex: int) -> None:
    hwnd = _hwnd(win)
    if not hwnd:
        return
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ctypes.c_long(ex).value)


def set_click_through(win: tk.Misc, enabled: bool) -> None:
    """开启后该窗口对鼠标完全透明：点击穿透到下层窗口。"""
    ex = get_exstyle(win)
    ex |= WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
    if enabled:
        ex |= WS_EX_LAYERED | WS_EX_TRANSPARENT
    else:
        ex &= ~WS_EX_TRANSPARENT
    set_exstyle(win, ex)


def raise_topmost(win: tk.Misc) -> None:
    hwnd = _hwnd(win)
    if not hwnd:
        return
    user32.SetWindowPos(
        hwnd, HWND_TOPMOST, 0, 0, 0, 0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
    )


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


_LOG_PATH: Path | None = None
_LOG_DIR: Path | None = None


def safe_print(msg: str) -> None:
    """打包成 noconsole 的 exe 后 sys.stdout 为 None，改写到日志。"""
    if sys.stdout is None:
        log(msg)
    else:
        try:
            print(msg)
        except Exception:
            log(msg)


def log(msg: str) -> None:
    global _LOG_PATH
    try:
        if _LOG_PATH is None:
            base = _LOG_DIR if _LOG_DIR is not None else output_base_dir()
            base.mkdir(parents=True, exist_ok=True)
            _LOG_PATH = base / "snapframe.log"
        with open(_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")
    except Exception:
        pass


def output_base_dir() -> Path:
    """截图根目录：exe 同级的 screenshots 文件夹。"""
    root = app_dir() / "screenshots"
    try:
        root.mkdir(parents=True, exist_ok=True)
        probe = root / ".writable"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return root
    except Exception:
        fallback = Path.home() / "Pictures" / "SnapFrame"
        fallback.mkdir(parents=True, exist_ok=True)
        log(f"截图目录不可写，改用 {fallback}")
        return fallback


def next_index(folder: Path) -> int:
    top = 0
    try:
        for p in folder.glob("*.png"):
            stem = p.stem
            if stem.isdigit():
                top = max(top, int(stem))
    except Exception:
        pass
    return top + 1


def place(win: tk.Toplevel, x: int, y: int, w: int, h: int) -> None:
    w = max(1, int(w))
    h = max(1, int(h))
    win.geometry(f"{w}x{h}{x:+d}{y:+d}")
    if not win.winfo_ismapped():
        win.deiconify()


def intersects(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    return ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1


# ---------------- 主程序 ----------------
class SnapFrame:
    def __init__(self, root: tk.Tk, dpi: str = "?", out_dir: Path | None = None,
                 rect: tuple[int, int, int, int] | None = None, shots: int = 0):
        self.root = root
        self.screen = virtual_screen()
        self.dpi = dpi
        self.base_dir = Path(out_dir) if out_dir else output_base_dir()
        global _LOG_DIR
        _LOG_DIR = self.base_dir

        # 内部区域（红框内边）坐标：x0, y0, x1, y1
        self.rect: list[int] | None = None
        self.locked = False
        self.bars: dict[str, tk.Toplevel] = {}
        self.corners: dict[str, tk.Toplevel] = {}
        self.toolbar: tk.Toplevel | None = None
        self.tb_panel: tk.Frame | None = None
        self.tb_size = (0, 0)
        self.toolbar_overlaps = False
        self.counter_var: tk.StringVar | None = None
        self._drag: dict | None = None
        self._selector: tk.Toplevel | None = None
        self._closing = False

        root.report_callback_exception = self._report_callback_exception
        log(f"启动：dpi={getattr(self, 'dpi', '?')} screen={self.screen} out={self.base_dir}")
        if rect:
            self.rect = [int(v) for v in rect]
            self._create_widgets()
            self._apply_geometry()
            self.root.after(WATCHDOG_MS, self._watchdog)
            log(f"使用固定区域 {self.rect}")
        else:
            self._start_selection()
        if shots > 0:
            self._schedule_shots(shots)

    def _report_callback_exception(self, exc, val, tb) -> None:
        detail = "".join(traceback.format_exception(exc, val, tb))
        log("界面回调异常：\n" + detail)

    # ---------- 第一步：拖拽框选 ----------
    def _start_selection(self) -> None:
        vx, vy, vw, vh = self.screen
        top = tk.Toplevel(self.root)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        try:
            top.attributes("-alpha", 0.35)
        except tk.TclError:
            pass
        top.configure(bg="black")
        top.geometry(f"{vw}x{vh}{vx:+d}{vy:+d}")

        cv = tk.Canvas(top, bg="black", highlightthickness=0, cursor="crosshair")
        cv.pack(fill="both", expand=True)
        cv.create_text(
            vw // 2, max(40, vh // 12),
            text="按住鼠标左键拖出一个矩形（红框内部就是要截图的区域），Esc 退出",
            fill="#FFFFFF", font=("Microsoft YaHei UI", 12),
        )
        hint = cv.create_text(vw // 2, max(80, vh // 12 + 40), text="",
                              fill="#FFB3B3", font=("Microsoft YaHei UI", 11))

        state = {"x": 0, "y": 0, "rid": None}

        def on_press(event):
            log(f"框选按下 {event.x},{event.y}")
            state["x"], state["y"] = event.x, event.y
            if state["rid"] is not None:
                cv.delete(state["rid"])
            state["rid"] = cv.create_rectangle(
                event.x, event.y, event.x, event.y, outline="#FF2020", width=2,
            )

        def on_motion(event):
            if state["rid"] is None:
                return
            cv.coords(state["rid"], state["x"], state["y"], event.x, event.y)

        def on_release(event):
            log(f"框选松开 {event.x},{event.y}")
            if state["rid"] is None:
                log("框选松开：没有起始点，忽略")
                return
            x0, y0 = state["x"], state["y"]
            x1, y1 = event.x, event.y
            if abs(x1 - x0) < MIN_REGION or abs(y1 - y0) < MIN_REGION:
                log(f"框选区域太小 {x1 - x0}x{y1 - y0}")
                cv.itemconfigure(hint, text="区域太小了，请重新拖拽")
                cv.delete(state["rid"])
                state["rid"] = None
                return
            cx0, cy0 = min(x0, x1), min(y0, y1)
            cx1, cy1 = max(x0, x1), max(y0, y1)
            self._finish_selection(vx + cx0, vy + cy0, vx + cx1, vy + cy1)

        def on_escape(_event=None):
            self.quit()

        top.bind("<ButtonPress-1>", on_press)
        top.bind("<B1-Motion>", on_motion)
        top.bind("<ButtonRelease-1>", on_release)
        top.bind("<ButtonPress-3>", on_escape)
        top.bind("<Escape>", on_escape)
        top.focus_force()
        self._selector = top
        log("等待框选")

    def _finish_selection(self, x0: int, y0: int, x1: int, y1: int) -> None:
        if self._selector is not None:
            try:
                self._selector.destroy()
            except tk.TclError:
                pass
            self._selector = None
        self.rect = [x0, y0, x1, y1]
        self._create_widgets()
        self._apply_geometry()
        self.root.after(WATCHDOG_MS, self._watchdog)

    # ---------- 窗口搭建 ----------
    def _new_window(self, bg: str, click_through: bool) -> tk.Toplevel:
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg=bg)
        w.withdraw()
        w.update_idletasks()
        set_click_through(w, click_through)
        return w

    def _create_widgets(self) -> None:
        if self.bars:
            return
        for name in ("top", "bottom", "left", "right"):
            w = self._new_window(COLOR_FRAME, click_through=False)
            w.bind("<ButtonPress-1>", lambda e, n=name: self._on_press(e, n))
            w.bind("<B1-Motion>", self._on_drag)
            w.bind("<ButtonRelease-1>", self._on_release)
            self.bars[name] = w
        for name in ("tl", "tr", "bl", "br"):
            w = self._new_window(COLOR_FRAME, click_through=False)
            w.bind("<ButtonPress-1>", lambda e, n=name: self._on_press(e, n))
            w.bind("<B1-Motion>", self._on_drag)
            w.bind("<ButtonRelease-1>", self._on_release)
            self.corners[name] = w
        self._build_toolbar()

    def _all_windows(self) -> list[tk.Toplevel]:
        out: list[tk.Toplevel] = []
        out.extend(self.bars.values())
        out.extend(self.corners.values())
        if self.toolbar is not None:
            out.append(self.toolbar)
        if self._selector is not None:
            out.append(self._selector)
        return out

    def _build_toolbar(self) -> None:
        tb = tk.Toplevel(self.root)
        tb.overrideredirect(True)
        tb.attributes("-topmost", True)
        tb.configure(bg=TOOLBAR_OUTLINE)
        tb.withdraw()
        tb.update_idletasks()

        panel = tk.Frame(tb, bg=TOOLBAR_BG, bd=0, highlightthickness=1,
                         highlightbackground=TOOLBAR_OUTLINE)
        panel.pack(padx=1, pady=1)

        self.btn_shot = tk.Button(
            panel, text="截屏", command=self.take_shot, font=FONT_BOLD,
            bg=TOOLBAR_BG, fg=TOOLBAR_FG, relief="flat", bd=0,
            padx=10, pady=2, activebackground=TOOLBAR_HOVER,
            activeforeground=TOOLBAR_FG, cursor="hand2", takefocus=0,
        )
        self.btn_shot.pack(side="left", padx=(3, 0), pady=3)

        self.btn_lock = tk.Button(
            panel, text="固定", command=self.toggle_lock, font=FONT,
            bg=TOOLBAR_BG, fg=TOOLBAR_FG, relief="flat", bd=0,
            padx=8, pady=2, activebackground=TOOLBAR_HOVER,
            activeforeground=TOOLBAR_FG, cursor="hand2", takefocus=0,
        )
        self.btn_lock.pack(side="left", padx=(3, 0), pady=3)

        self.counter_var = tk.StringVar(value="000")
        tk.Label(panel, textvariable=self.counter_var, font=FONT,
                 bg=TOOLBAR_BG, fg="#AAAAAA").pack(side="left", padx=(5, 3), pady=3)

        self.btn_close = tk.Button(
            panel, text="×", command=self.quit, font=("Segoe UI", 10, "bold"),
            bg=TOOLBAR_BG, fg="#444444", relief="flat", bd=0,
            padx=5, pady=0, activebackground="#FFE0E0",
            activeforeground="#CC0000", cursor="hand2", takefocus=0,
        )
        self.btn_close.pack(side="left", padx=(0, 3), pady=3)

        panel.bind("<ButtonPress-1>", self._on_press_move)
        panel.bind("<B1-Motion>", self._on_drag)
        panel.bind("<ButtonRelease-1>", self._on_release)
        tb.bind("<Escape>", lambda e: self.quit())

        for btn in (self.btn_shot, self.btn_lock, self.btn_close):
            btn.bind("<Enter>", lambda e, b=btn: b.configure(bg=TOOLBAR_HOVER))
            btn.bind("<Leave>", lambda e, b=btn: b.configure(bg=TOOLBAR_BG))

        set_click_through(tb, False)
        self.toolbar = tb
        self.tb_panel = panel
        tb.update_idletasks()
        self.tb_size = (panel.winfo_reqwidth() + 2, panel.winfo_reqheight() + 2)

    # ---------- 几何 ----------
    def _apply_geometry(self) -> None:
        if not self.rect or not self.bars:
            return
        x0, y0, x1, y1 = self.rect
        b = BORDER_W
        w, h = x1 - x0, y1 - y0
        geo = {
            "top": (x0 - b, y0 - b, w + 2 * b, b),
            "bottom": (x0 - b, y1, w + 2 * b, b),
            "left": (x0 - b, y0, b, h),
            "right": (x1, y0, b, h),
        }
        for name, box in geo.items():
            place(self.bars[name], *box)
        corner_geo = {
            "tl": (x0 - b - HANDLE_SIZE, y0 - b - HANDLE_SIZE),
            "tr": (x1 + b, y0 - b - HANDLE_SIZE),
            "bl": (x0 - b - HANDLE_SIZE, y1 + b),
            "br": (x1 + b, y1 + b),
        }
        for name, (cx, cy) in corner_geo.items():
            cw = self.corners[name]
            if self.locked:
                cw.withdraw()
            else:
                place(cw, cx, cy, HANDLE_SIZE, HANDLE_SIZE)
        self._place_toolbar()

    def _place_toolbar(self) -> None:
        if self.toolbar is None or not self.rect:
            return
        x0, y0, x1, y1 = self.rect
        b = BORDER_W
        vx, vy, vw, vh = self.screen
        tw, th = self.tb_size
        candidates = [
            (x1 + b + 4, y0 - b - 2),            # 右上角外侧
            (x1 + b + 4, y1 - th + b),           # 右下角外侧
            (x0 - b - 4 - tw, y0 - b - 2),       # 左上角外侧
            (x0, y0 - b - th - 4),               # 正上方
            (x0, y1 + b + 4),                    # 正下方
        ]
        chosen = None
        for cx, cy in candidates:
            if vx <= cx and vx + vw >= cx + tw and vy <= cy and vy + vh >= cy + th:
                chosen = (cx, cy)
                break
        if chosen is None:
            cx = min(max(candidates[0][0], vx), vx + vw - tw)
            cy = min(max(candidates[0][1], vy), vy + vh - th)
            chosen = (cx, cy)
        cx, cy = chosen
        place(self.toolbar, cx, cy, tw, th)
        self.toolbar_overlaps = intersects(
            (cx, cy, cx + tw, cy + th), (x0, y0, x1, y1)
        )

    # ---------- 拖拽调整 ----------
    def _on_press(self, event, kind: str) -> None:
        if self.rect is None:
            return
        self._drag = {
            "kind": kind,
            "sx": event.x_root,
            "sy": event.y_root,
            "rect": list(self.rect),
        }

    def _on_press_move(self, event) -> None:
        if self.rect is None:
            return
        self._drag = {
            "kind": "move",
            "sx": event.x_root,
            "sy": event.y_root,
            "rect": list(self.rect),
        }

    def _on_drag(self, event) -> None:
        d = self._drag
        if not d or self.rect is None:
            return
        dx = event.x_root - d["sx"]
        dy = event.y_root - d["sy"]
        x0, y0, x1, y1 = d["rect"]
        k = d["kind"]
        if k in ("tl", "bl", "left"):
            x0 += dx
        if k in ("tr", "br", "right"):
            x1 += dx
        if k in ("tl", "tr", "top"):
            y0 += dy
        if k in ("bl", "br", "bottom"):
            y1 += dy
        if k == "move":
            x0 += dx
            x1 += dx
            y0 += dy
            y1 += dy

        vx, vy, vw, vh = self.screen
        if k == "move":
            x0 = max(vx, min(x0, vx + vw - MIN_REGION))
            x1 = min(vx + vw, max(x1, x0 + MIN_REGION))
            y0 = max(vy, min(y0, vy + vh - MIN_REGION))
            y1 = min(vy + vh, max(y1, y0 + MIN_REGION))
        else:
            x0 = max(vx, x0)
            y0 = max(vy, y0)
            x1 = min(vx + vw, x1)
            y1 = min(vy + vh, y1)
            if x1 - x0 < MIN_REGION:
                if k in ("tl", "bl", "left"):
                    x0 = x1 - MIN_REGION
                else:
                    x1 = x0 + MIN_REGION
            if y1 - y0 < MIN_REGION:
                if k in ("tl", "tr", "top"):
                    y0 = y1 - MIN_REGION
                else:
                    y1 = y0 + MIN_REGION
        self.rect = [int(x0), int(y0), int(x1), int(y1)]
        self._apply_geometry()

    def _on_release(self, _event) -> None:
        self._drag = None

    # ---------- 固定 / 解除固定 ----------
    def toggle_lock(self) -> None:
        self.locked = not self.locked
        self.btn_lock.configure(text="解除固定" if self.locked else "固定")
        for w in self.bars.values():
            set_click_through(w, self.locked)
        for w in self.corners.values():
            if self.locked:
                w.withdraw()
            else:
                w.deiconify()
                set_click_through(w, False)
        self.toolbar.update_idletasks()
        self.tb_size = (self.tb_panel.winfo_reqwidth() + 2,
                        self.tb_panel.winfo_reqheight() + 2)
        self._apply_geometry()
        log("锁定区域" if self.locked else "解除锁定")

    # ---------- 截图 ----------
    def take_shot(self) -> None:
        if self.rect is None:
            return
        x0, y0, x1, y1 = self.rect
        vx, vy, vw, vh = self.screen
        cx0 = max(x0, vx)
        cy0 = max(y0, vy)
        cx1 = min(x1, vx + vw)
        cy1 = min(y1, vy + vh)
        if cx1 - cx0 < 1 or cy1 - cy0 < 1:
            log("截图失败：区域不在屏幕内")
            self._flash("#FFCCCC")
            return

        hide = self.toolbar_overlaps
        try:
            if hide and self.toolbar is not None:
                self.toolbar.withdraw()
                self.root.update()
                time.sleep(0.04)
            img = ImageGrab.grab(
                bbox=(cx0, cy0, cx1, cy1),
                all_screens=True,
                include_layered_windows=CAPTURE_LAYERED,
            )
        except Exception:
            log("截图异常：\n" + traceback.format_exc())
            self._flash("#FFCCCC")
            return
        finally:
            if hide and self.toolbar is not None:
                self.toolbar.deiconify()
                self.root.update_idletasks()

        try:
            day_dir = self.base_dir / datetime.now().strftime("%Y-%m-%d")
            day_dir.mkdir(parents=True, exist_ok=True)
            idx = next_index(day_dir)
            path = day_dir / f"{idx:03d}.png"
            img.save(path, "PNG")
        except Exception:
            log("保存失败：\n" + traceback.format_exc())
            self._flash("#FFCCCC")
            return

        if self.counter_var is not None:
            self.counter_var.set(f"{idx:03d}")
        log(f"已保存 {path} ({img.width}x{img.height})")
        self._flash("#D8F5D8")

    def _schedule_shots(self, n: int, delay_ms: int = 900) -> None:
        """连拍 n 张后自动退出（--shots 参数，便于无人值守/自动化）。"""

        def step(i: int) -> None:
            if self._closing:
                return
            if i >= n:
                self.root.after(300, self.quit)
                return
            self.take_shot()
            self.root.after(450, lambda: step(i + 1))

        self.root.after(delay_ms, lambda: step(0))

    def _flash(self, color: str) -> None:
        try:
            self.btn_shot.configure(bg=color)
            self.root.after(130, lambda: self.btn_shot.configure(bg=TOOLBAR_BG))
        except tk.TclError:
            pass

    # ---------- 置顶看门狗 ----------
    def _watchdog(self) -> None:
        if self._closing:
            return
        for w in self._all_windows():
            try:
                raise_topmost(w)
            except Exception:
                pass
        try:
            self.root.after(WATCHDOG_MS, self._watchdog)
        except tk.TclError:
            pass

    # ---------- 退出 ----------
    def quit(self) -> None:
        self._closing = True
        log("退出")
        try:
            self.root.destroy()
        except tk.TclError:
            pass


# ---------------- 自检 ----------------
def run_selftest(dpi: str) -> int:
    from PIL import Image

    vx, vy, vw, vh = virtual_screen()
    safe_print(f"dpi awareness : {dpi}")
    safe_print(f"virtual screen: x={vx} y={vy} w={vw} h={vh}")

    root = tk.Tk()
    root.withdraw()
    safe_print(f"tk screen     : {root.winfo_screenwidth()}x{root.winfo_screenheight()}")

    ok_all = True

    def check(name: str, box: tuple[int, int, int, int], expect: tuple[int, int, int],
              layered: bool) -> bool:
        nonlocal ok_all
        top = tk.Toplevel(root)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.geometry(f"{box[2] - box[0]}x{box[3] - box[1]}+{box[0]}+{box[1]}")
        top.configure(bg="#%02X%02X%02X" % expect)
        top.update()
        if layered:
            set_click_through(top, True)
        root.update()
        time.sleep(0.35)
        root.update()
        img = ImageGrab.grab(bbox=box, all_screens=True, include_layered_windows=True)
        w, h = img.size
        px = img.getpixel((w // 2, h // 2))
        diff = max(abs(px[i] - expect[i]) for i in range(3))
        same = diff <= 8
        safe_print(f"{name:12s} expect={expect} got={px[:3]} -> {'PASS' if same else 'FAIL'}")
        if not same:
            ok_all = False
        top.destroy()
        root.update()
        return same

    check("normal-win", (60, 60, 200, 140), (0, 255, 127), layered=False)
    check("clickthru", (240, 60, 380, 140), (255, 0, 255), layered=True)

    full = ImageGrab.grab(all_screens=True, include_layered_windows=True)
    safe_print(f"full grab     : {full.size}")
    root.destroy()
    safe_print("RESULT: " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


# ---------------- 入口 ----------------
def main() -> int:
    dpi = enable_dpi_awareness()
    if "--selftest" in sys.argv[1:]:
        return run_selftest(dpi)
    out_dir = None
    rect = None
    shots = 0
    args = sys.argv[1:]
    if "--out" in args:
        idx = args.index("--out")
        if idx + 1 < len(args):
            out_dir = Path(args[idx + 1]).resolve()
    if "--rect" in args:
        idx = args.index("--rect")
        if idx + 1 < len(args):
            try:
                vals = [int(v) for v in args[idx + 1].split(",")]
                if len(vals) == 4:
                    rect = (vals[0], vals[1], vals[2], vals[3])
            except ValueError:
                log("--rect 参数格式错误，应为 x0,y0,x1,y1")
    if "--shots" in args:
        idx = args.index("--shots")
        if idx + 1 < len(args):
            try:
                shots = int(args[idx + 1])
            except ValueError:
                shots = 0
    root = tk.Tk()
    root.withdraw()
    try:
        SnapFrame(root, dpi=dpi, out_dir=out_dir, rect=rect, shots=shots)
        root.mainloop()
    except Exception:
        log("崩溃：\n" + traceback.format_exc())
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())