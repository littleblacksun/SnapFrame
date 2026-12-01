# -*- coding: utf-8 -*-
"""校验 exe 内嵌图标是否就是 icon.ico（逐个尺寸做字节比对），并导出最大尺寸预览。"""
from __future__ import annotations

import io
import struct
import sys
from pathlib import Path

import pefile
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent.parent
EXE = ROOT / "SnapFrame" / "SnapFrame.exe"
ICO = ROOT / "SnapFrame" / "icon.ico"
PREVIEW = ROOT / "SnapFrame" / "icon_preview.png"


def parse_ico(path: Path) -> list[tuple[int, int, int, bytes]]:
    data = path.read_bytes()
    reserved, ico_type, count = struct.unpack_from("<HHH", data, 0)
    out = []
    for i in range(count):
        off = 6 + i * 16
        w, h, colors, res, planes, bpp, size, offset = struct.unpack_from("<BBBBHHII", data, off)
        out.append((w or 256, h or 256, bpp, data[offset:offset + size]))
    return out


def exe_icons(path: Path) -> dict[int, bytes]:
    pe = pefile.PE(str(path), fast_load=True)
    pe.parse_data_directories(
        directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]]
    )
    icons: dict[int, bytes] = {}
    for entry in pe.DIRECTORY_ENTRY_RESOURCE.entries:
        if entry.id != 3:            # RT_ICON
            continue
        for name_entry in entry.directory.entries:
            for lang_entry in name_entry.directory.entries:
                blob = lang_entry.data.struct
                icons[name_entry.id] = pe.get_data(blob.OffsetToData, blob.Size)
    groups = 0
    for entry in pe.DIRECTORY_ENTRY_RESOURCE.entries:
        if entry.id == 14:           # RT_GROUP_ICON
            groups += 1
    pe.close()
    return icons, groups


def main() -> int:
    print("ico  :", ICO, ICO.stat().st_size, "bytes")
    print("exe  :", EXE, EXE.stat().st_size, "bytes")
    entries = parse_ico(ICO)
    print("icon.ico 内含尺寸:", [(w, h, f"{bpp}bpp") for w, h, bpp, _ in entries])

    icons, groups = exe_icons(EXE)
    print(f"exe 内 RT_ICON 资源数: {len(icons)}，RT_GROUP_ICON 组数: {groups}")

    exe_blobs = set(icons.values())
    matched, missing = 0, []
    for w, h, bpp, payload in entries:
        if payload in exe_blobs:
            matched += 1
        else:
            missing.append((w, h, bpp))
    print(f"逐字节匹配: {matched}/{len(entries)}", "缺失:" if missing else "全部匹配", missing)

    biggest = max(entries, key=lambda e: e[0] * e[1])
    img = Image.open(io.BytesIO(biggest[3])).convert("RGBA")
    img.save(PREVIEW)
    print("最大尺寸预览已导出:", PREVIEW, img.size)

    ok = matched == len(entries) and groups >= 1
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())