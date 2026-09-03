#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""刀缝补丁 + 内嵌 blob 重建：
1. 给项目 output_transparent/sleep/frame_00012.png 与 00013.png 补 4px 暗缝 α（竖邻平均色，α=255）。
2. 对内嵌 assets_blob.bin 的 sleep 图集 cell12/13 做完全相同补丁，重建 blob+manifest+assets_data.o。
入口：python _patch_knife_seam.py  （在 cpp_pet 目录运行）
"""
import os, re, io, json, subprocess, sys
from PIL import Image

CPP = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(CPP)
SRC_SLEEP = os.path.join(PROJ, "output_transparent", "sleep")
BLOB = os.path.join(CPP, "assets_blob.bin")
MANI = os.path.join(CPP, "assets_manifest.h")

# 源坐标系里的缝像素（4 个，y=355 一排横缝）
SEAM = [(230, 355), (231, 355), (232, 355), (233, 355)]
BOX0 = (209, 166)   # cell 原点（crop_offset）

def fill_seam(img, seam_pts):
    """把 (src_x,src_y) 处低alpha像素改成上下竖邻平均色，α=255"""
    a = img.load()
    for (x, y) in seam_pts:
        ups, down = a[x, y-1], a[x, y+1]
        # 竖邻平均（RGB 加权，忽略自身）
        r = (ups[0] + down[0]) // 2
        g = (ups[1] + down[1]) // 2
        b = (ups[2] + down[2]) // 2
        a[x, y] = (r, g, b, 255)
    return img

def patch_disk_frames():
    print("== 1) 补磁盘源帧 frame_00012/13.png（先备份原帧）==")
    r = []
    for fi in (12, 13):
        p = os.path.join(SRC_SLEEP, f"frame_{fi:05d}.png")
        bak = p + ".bak_seam"
        if not os.path.exists(bak):
            import shutil; shutil.copy2(p, bak)
        im = Image.open(p).convert("RGBA")
        im = fill_seam(im, SEAM)
        im.save(p)   # 原地覆盖（用户批准按此方案修）
        r.append(p)
    return r

def patch_blob_atlas():
    print("== 2) 补内嵌 blob 的 sleep 图集 cell12/13 ==")
    # 读旧 manifest 与 blob
    txt = open(MANI, encoding="utf-8").read()
    old_entries = [(n, int(o), int(s)) for n, o, s in re.findall(r'L"(\w+)",\s*(\d+),\s*(\d+)', txt)]
    data = open(BLOB, "rb").read()
    E = {n: data[o:o+s] for n, o, s in old_entries}

    atlas = Image.open(io.BytesIO(E["sleep_png"])).convert("RGBA")
    meta = json.loads(E["sleep_meta_json"])
    cw, ch = meta["cell_size"]; cols = meta["atlas_cols"]
    print(f"   atlas={atlas.size} cell={cw}x{ch} cols={cols}")

    def cell_origin(i):
        return ((i % cols) * cw, (i // cols) * ch)

    for fi in (12, 13):
        ox, oy = cell_origin(fi)
        # cell 内目标 = 源坐标-裁剪原点
        cell_pts = [(x-BOX0[0] + ox, y-BOX0[1] + oy) for (x, y) in SEAM]
        px = atlas.load()
        for (ax, ay) in cell_pts:
            if ax < ox or ax >= ox + cw or ay < oy or ay >= oy + ch:
                print(f"   !! 越界 frame{fi} ({ax},{ay})"); continue
            up, down = px[ax, ay-1], px[ax, ay+1]
            px[ax, ay] = ((up[0]+down[0])//2, (up[1]+down[1])//2, (up[2]+down[2])//2, 255)
    buf = io.BytesIO()
    atlas.save(buf, "PNG", compress_level=9)
    old_png = E["sleep_png"]
    E["sleep_png"] = buf.getvalue()
    print(f"   sleep_png 重编码: {len(old_png)} -> {len(E['sleep_png'])} bytes")

    # 3) 按旧条目顺序重装 blob + 重建 manifest
    blob = bytearray(); entries = []
    for n, o, s in old_entries:
        b = E[n]
        entries.append((n, len(blob), len(b)))
        blob += b
    open(BLOB, "wb").write(bytes(blob))
    lines = ["// 自动生成：素材清单（刀缝修补版）", "#pragma once", "#include <cstddef>",
             "struct AssetEntry { const wchar_t* name; size_t offset; size_t size; };",
             "static constexpr AssetEntry kAssets[] = {"]
    for n, off, sz in entries:
        lines.append(f'    L"{n}", {off}, {sz},')
    lines.append("};")
    lines.append(f"static constexpr size_t kAssetCount = {len(entries)};")
    open(MANI, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print(f"   新 blob 大小 {len(blob)/1024/1024:.2f} MB, 条目 {len(entries)}")
    return entries

def rebuild_data_o(entries):
    print("== 3) 重建 assets_data.o（ld -b binary）==")
    ld = os.path.join(CPP, "mingw64", "bin", "ld.exe")
    nm = os.path.join(CPP, "mingw64", "bin", "nm.exe")
    for old in ("assets_data.o",):
        if os.path.exists(os.path.join(CPP, old)):
            # 备份旧 obj，避免误删
            if not os.path.exists(os.path.join(CPP, old + ".bak_seam")):
                os.replace(os.path.join(CPP, old), os.path.join(CPP, old + ".bak_seam"))
    r = subprocess.run([ld, "-r", "-b", "binary", "-o", "assets_data.o", "assets_blob.bin"],
                       capture_output=True, text=True, cwd=CPP)
    if r.returncode != 0:
        print("   ld failed:", r.stderr[-500:]); sys.exit(1)
    r2 = subprocess.run([nm, "assets_data.o"], capture_output=True, text=True, cwd=CPP)
    syms = sorted({l.split()[-1] for l in r2.stdout.splitlines() if "assets_blob_bin_" in l})
    print("   符号:", syms)
    print(f"   assets_data.o: {os.path.getsize(os.path.join(CPP,'assets_data.o'))/1024/1024:.2f} MB")
    return syms

if __name__ == "__main__":
    patch_disk_frames()
    entries = patch_blob_atlas()
    rebuild_data_o(entries)
    print("\n完成：源帧、blob、manifest、assets_data.o 均已更新")
