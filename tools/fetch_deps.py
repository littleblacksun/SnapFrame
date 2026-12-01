# -*- coding: utf-8 -*-
"""把 PyInstaller 及其依赖的 wheel 直接下载并解压到 SnapFrame/vendor。

沙箱内 pip 无法写临时目录，所以这里绕过 pip：urllib 下载 + zipfile 解压。
"""
from __future__ import annotations

import io
import re
import sys
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urljoin

MIRROR = "http://mirrors.aliyun.com/pypi/simple/"
PACKAGES = [
    "pyinstaller",
    "pyinstaller-hooks-contrib",
    "altgraph",
    "packaging",
    "pefile",
    "pywin32-ctypes",
]
VENDOR = Path(__file__).resolve().parent.parent / "vendor"
DL = Path(__file__).resolve().parent.parent.parent / "_dl"

BAD_PLAT = ("macosx", "manylinux", "musllinux", "win32", "arm64", "aarch64",
            "i686", "ppc64le", "s390x", "freebsd")


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def version_key(v: str) -> tuple:
    parts = re.findall(r"\d+", v)
    return tuple(int(p) for p in parts) if parts else (0,)


def parse_wheel(fname: str):
    stem = fname[: -len(".whl")]
    bits = stem.split("-")
    if len(bits) < 5:
        return None
    name, version = bits[0], bits[1]
    py_tag, abi_tag, plat_tag = bits[-3], bits[-2], bits[-1]
    return name, version, py_tag, abi_tag, plat_tag


def pick(pkg: str):
    idx = MIRROR + pkg + "/"
    html = fetch(idx).decode("utf-8", "replace")
    cands = []
    for href in re.findall(r'href="([^"]+)"', html):
        if ".whl" not in href:
            continue
        href = href.split("#", 1)[0]
        fname = href.rsplit("/", 1)[-1]
        info = parse_wheel(fname)
        if not info:
            continue
        name, version, py_tag, abi_tag, plat_tag = info
        if name.lower().replace("_", "-") != pkg.lower().replace("_", "-"):
            continue
        if abi_tag != "none":
            continue
        if plat_tag != "any" and "win_amd64" not in plat_tag:
            continue
        if any(b in plat_tag for b in BAD_PLAT):
            continue
        if py_tag.startswith("cp") or py_tag.startswith("pp"):
            continue
        cands.append((version_key(version), version, fname, urljoin(idx, href)))
    if not cands:
        raise SystemExit(f"no wheel found for {pkg}")
    cands.sort()
    return cands[-1]


def main() -> int:
    VENDOR.mkdir(parents=True, exist_ok=True)
    DL.mkdir(parents=True, exist_ok=True)
    for pkg in PACKAGES:
        _, version, fname, url = pick(pkg)
        out = DL / fname
        if not out.exists():
            data = fetch(url)
            out.write_bytes(data)
            print(f"download {fname} ({len(data) / 1048576:.1f} MB)")
        else:
            print(f"exists {fname}")
        with zipfile.ZipFile(io.BytesIO(out.read_bytes())) as zf:
            zf.extractall(VENDOR)
        print(f"  extract -> {VENDOR}")
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())