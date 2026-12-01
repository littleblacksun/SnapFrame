# -*- coding: utf-8 -*-
"""无鼠标注入的检查：确认框选遮罩窗口存在、全屏且置顶（不干扰用户操作）。"""
from __future__ import annotations

import ctypes
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
APP = ROOT / "SnapFrame" / "snapframe.py"
OUT = ROOT / "SnapFrame" / "_check_out"

u = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
WS_EX_LAYERED = 0x00080000


def main() -> int:
    out = str(OUT)
    subprocess.run(["cmd", "/c", "rmdir", "/s", "/q", out], capture_output=True)
    p = subprocess.Popen([sys.executable, str(APP), "--out", out], cwd=str(ROOT))
    log = OUT / "snapframe.log"
    ready = False
    t0 = time.time()
    while time.time() - t0 < 20:
        time.sleep(0.25)
        if log.exists() and "等待框选" in log.read_text(encoding="utf-8", errors="replace"):
            ready = True
            break
    time.sleep(0.6)

    rows = []

    def cb(hwnd, _lparam):
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == p.pid:
            r = wintypes.RECT()
            u.GetWindowRect(hwnd, ctypes.byref(r))
            ex = u.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF
            rows.append({
                "rect": (r.left, r.top, r.right, r.bottom),
                "visible": bool(u.IsWindowVisible(hwnd)),
                "topmost": bool(ex & WS_EX_TOPMOST),
                "layered": bool(ex & WS_EX_LAYERED),
            })
        return True

    u.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    p.kill()
    p.wait()

    print("ready(等待框选已记录):", ready)
    for row in rows:
        print("  window:", row)
    full = [r for r in rows if r["rect"] == (0, 0, 1920, 1080)]
    ok = bool(full) and full[0]["visible"] and full[0]["topmost"]
    print("遮罩全屏可见且置顶:", ok, "| 窗口数:", len(rows))
    return 0 if (ready and ok) else 1


if __name__ == "__main__":
    sys.exit(main())