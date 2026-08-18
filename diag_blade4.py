#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""放大剑身区域，看每一帧是否有缺口。"""
import os, glob
import numpy as np
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\blade"
os.makedirs(DIAG, exist_ok=True)

BLUE = np.array([135, 180, 235, 255], dtype=np.uint8)

def compose_over_blue(png_path):
    im = np.array(Image.open(png_path).convert("RGBA"))
    bg = np.full_like(im, BLUE)
    a = im[:, :, 3:] / 255.0
    comp = (im[:, :, :3] * a + bg[:, :, :3] * (1 - a)).astype(np.uint8)
    return comp

# 剑身区域（2× 输出 600x400）大致 x[190,235], y[90,220]
zx0, zy0, zx1, zy1 = 185, 80, 245, 230

for action in ["idle", "idle_breath"]:
    d = os.path.join(OUT, action)
    files = sorted(glob.glob(os.path.join(d, "frame_*.png")))
    # 每隔 20 帧取一帧放大
    idxs = list(range(0, len(files), 20))
    idxs = [i for i in idxs if i < len(files)]
    tiles = []
    for i in idxs:
        comp = compose_over_blue(files[i])
        crop = comp[zy0:zy1, zx0:zx1]
        # 放大 4x
        crop_pil = Image.fromarray(crop).resize(((zx1 - zx0) * 4, (zy1 - zy0) * 4), Image.NEAREST)
        tiles.append(np.array(crop_pil))
    if not tiles:
        continue
    h, w = tiles[0].shape[:2]
    n = len(tiles)
    sheet = np.full((h, w * n, 3), BLUE[:3], dtype=np.uint8)
    for k, t in enumerate(tiles):
        sheet[:, k * w:(k + 1) * w] = t
    out = os.path.join(DIAG, f"blade_zoom_{action}.png")
    Image.fromarray(sheet).save(out)
    print(f"saved {out}")
