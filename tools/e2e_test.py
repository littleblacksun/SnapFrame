# -*- coding: utf-8 -*-
"""SnapFrame 端到端自动化验证（真实鼠标事件 + 屏幕像素校验）。

流程：起一个蓝色底窗 -> 启动工具 -> 拖拽框选 -> 点[截屏] -> 校验 PNG ->
点[固定] -> 再截一张 -> 在框内点一下验证点击穿透 -> 点[×] 退出。
"""
from __future__ import annotations

import ctypes
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import tkinter as tk
from PIL import ImageGrab

ROOT = Path(__file__).resolve().parent.parent.parent   # 工程目录
APP = ROOT / "SnapFrame" / "snapframe.py"
# 可选：传入 exe 路径则测试 exe，否则测试 python 脚本
TARGET = sys.argv[1] if len(sys.argv) > 1 else None
OUT = ROOT / "SnapFrame" / "_test_out"
SHOT_DIR = ROOT / "SnapFrame" / "_test_shot"

user32 = ctypes.windll.user32
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004

REGION = (400, 300, 900, 700)     # 期望的截屏区域 (x0,y0,x1,y1)
BLUE = (0, 0, 255)
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")


def grab():
    return ImageGrab.grab(all_screens=True, include_layered_windows=True)


def screen_mean(img) -> float:
    small = img.convert("L").resize((64, 36))
    data = list(small.get_flattened_data())
    return sum(data) / len(data)


def move(x: int, y: int) -> None:
    user32.SetCursorPos(int(x), int(y))


def left_down() -> None:
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)


def left_up() -> None:
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def click(x: int, y: int) -> None:
    move(x, y)
    time.sleep(0.08)
    left_down()
    time.sleep(0.06)
    left_up()


def drag(x0: int, y0: int, x1: int, y1: int, steps: int = 14) -> None:
    move(x0, y0)
    time.sleep(0.12)
    left_down()
    time.sleep(0.08)
    for i in range(1, steps + 1):
        move(x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps)
        time.sleep(0.03)
    time.sleep(0.08)
    left_up()


def is_red(px) -> bool:
    r, g, b = px[:3]
    return r > 190 and g < 70 and b < 70


def find_white_bar(img, hint_x: int, hint_y: int):
    """在 hint 附近找白色工具条面板，返回 (x0, y0, x1, y1)。

    按"整列/整行连续白色"判定，避免把桌面壁纸上的白色文字也算进来。
    """
    px = img.load()
    xs = range(max(0, hint_x - 40), min(img.width, hint_x + 280))
    ys = list(range(max(0, hint_y - 40), min(img.height, hint_y + 45)))

    def is_white(x, y):
        r, g, b = px[x, y][:3]
        return r >= 246 and g >= 246 and b >= 246

    cols = [x for x in xs if sum(1 for y in ys if is_white(x, y)) >= 20]
    if not cols:
        return None
    x0, x1 = min(cols), max(cols)
    rows = [y for y in ys
            if sum(1 for x in range(x0, x1 + 1) if is_white(x, y)) >= (x1 - x0) // 2]
    if not rows:
        return None
    return (x0, min(rows), x1, max(rows))


def find_buttons(img, bar):
    """在白色面板里按深色文字聚类找出 3 个按钮，返回各自中心 x。"""
    px = img.load()
    x0, y0, x1, y1 = bar
    ys = range(y0 + 2, y1 - 1)

    def is_dark(x, y):
        r, g, b = px[x, y][:3]
        return (r + g + b) / 3 < 150

    spans: list[list[int]] = []
    run_start = None
    gap = 0
    for x in range(x0 + 1, x1):
        dark = any(is_dark(x, y) for y in ys)
        if dark:
            if run_start is None:
                run_start = x
            gap = 0
        else:
            if run_start is not None:
                gap += 1
                if gap > 6:
                    spans.append([run_start, x - gap])
                    run_start = None
                    gap = 0
    if run_start is not None:
        spans.append([run_start, x1 - 1])
    spans = [s for s in spans if s[1] - s[0] >= 4]
    return spans


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    for p in OUT.rglob("*.png"):
        p.unlink()

    # ---- 蓝色底窗（用来验证"截到的是下层内容"和"点击穿透"）----
    root = tk.Tk()
    root.overrideredirect(True)
    root.geometry(f"{REGION[2] - REGION[0]}x{REGION[3] - REGION[1]}+{REGION[0]}+{REGION[1]}")
    root.configure(bg="#0000FF")
    clicks: list[tuple[int, int]] = []
    root.bind("<Button-1>", lambda e: clicks.append((e.x_root, e.y_root)))
    root.update()
    time.sleep(0.3)
    root.update()

    baseline = screen_mean(grab())
    launch = [TARGET] if TARGET else [sys.executable, str(APP)]
    print("launch:", launch)
    proc = subprocess.Popen(launch + ["--out", str(OUT)], cwd=str(APP.parent))

    def pump(sec: float) -> None:
        end = time.time() + sec
        while time.time() < end:
            root.update()
            time.sleep(0.02)

    try:
        # 等程序写日志表示遮罩已就绪（exe 首次启动要解压，可能较慢）
        log_path = OUT / "snapframe.log"
        t0 = time.time()
        ready = False
        while time.time() - t0 < 40:
            pump(0.25)
            if proc.poll() is not None:
                break
            if log_path.exists() and "等待框选" in log_path.read_text(encoding="utf-8"):
                ready = True
                break
        check("app 启动并进入框选", ready and proc.poll() is None,
              f"ready={ready} poll={proc.poll()}")
        if not ready:
            return 1
        pump(0.4)

        # ---- 拖拽框选 ----
        drag(REGION[0], REGION[1], REGION[2], REGION[3])
        pump(0.8)
        root.lift()
        pump(0.3)
        grab().save(SHOT_DIR / "01_after_drag.png")

        img = grab()
        left_bar = (REGION[0] - 1, (REGION[1] + REGION[3]) // 2)
        top_bar = ((REGION[0] + REGION[2]) // 2, REGION[1] - 1)
        check("红框左边存在", is_red(img.getpixel(left_bar)), str(img.getpixel(left_bar)))
        check("红框上边存在", is_red(img.getpixel(top_bar)), str(img.getpixel(top_bar)))
        corner = img.getpixel((REGION[0] - 9, REGION[1] - 9))
        check("角拖拽柄存在(未固定)", is_red(corner), str(corner))

        bar = find_white_bar(img, REGION[2] + 4, REGION[1] - 3)
        check("白色按钮条已出现", bar is not None, str(bar))
        if bar is None:
            return 1
        spans = find_buttons(img, bar)
        check("按钮数量=3", len(spans) == 3, str(spans))

        def click_button(which: str) -> bool:
            im = grab()
            b = find_white_bar(im, REGION[2] + 4, REGION[1] - 3)
            if b is None:
                return False
            sp = sorted(find_buttons(im, b), key=lambda s: s[0])
            if len(sp) < 3:
                print("  ! 按钮识别失败:", sp)
                return False
            pick = {"shot": sp[0], "lock": sp[1], "close": sp[-1]}[which]
            cy = (b[1] + b[3]) // 2
            click((pick[0] + pick[1]) // 2, cy)
            return True

        # ---- 第一次截图 ----
        click_button("shot")
        pump(0.9)
        day = OUT / datetime.now().strftime("%Y-%m-%d")
        f1 = day / "001.png"
        check("第一次截图已保存 001.png", f1.exists(), str(f1))
        if f1.exists():
            from PIL import Image
            shot = Image.open(f1)
            check("截图尺寸正确", shot.size == (REGION[2] - REGION[0], REGION[3] - REGION[1]),
                  str(shot.size))
            mid = shot.getpixel((shot.width // 2, shot.height // 2))[:3]
            check("截图内容是下层蓝色窗口", max(abs(mid[i] - BLUE[i]) for i in range(3)) <= 12,
                  str(mid))
            reds = sum(1 for p in shot.get_flattened_data() if is_red(p))
            check("截图没有被红框污染", reds == 0, f"red pixels={reds}")

        # ---- 固定 ----
        click_button("lock")
        pump(0.8)
        img = grab()
        img.save(SHOT_DIR / "02_after_lock.png")
        corner = img.getpixel((REGION[0] - 9, REGION[1] - 9))
        check("固定后角拖拽柄消失", not is_red(corner), str(corner))
        check("固定后红框仍在", is_red(img.getpixel((REGION[0] - 1, (REGION[1] + REGION[3]) // 2))))

        # ---- 第二次截图 ----
        click_button("shot")
        pump(0.9)
        f2 = day / "002.png"
        check("第二次截图已保存 002.png", f2.exists(), str(f2))

        # ---- 点击穿透：点框内应落到下层蓝色窗口 ----
        clicks.clear()
        click((REGION[0] + REGION[2]) // 2, (REGION[1] + REGION[3]) // 2)
        pump(0.4)
        check("红框内部点击穿透到下层窗口", len(clicks) > 0, f"clicks={clicks}")

        # ---- 退出 ----
        click_button("close")
        pump(1.5)
        check("点击×后进程退出", proc.poll() is not None, f"poll={proc.poll()}")
    finally:
        pump(0.2)
        if proc.poll() is None:
            proc.kill()
        try:
            root.destroy()
        except tk.TclError:
            pass

    ok = all(r[1] for r in results)
    print("\n==== SUMMARY ====")
    for name, good, detail in results:
        print(f"  {'PASS' if good else 'FAIL'}  {name}")
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())