#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成 alpha 通道放大图，便于精确观察剑身缺口。"""
import os, glob
import numpy as np
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\blade"

zx0, zy0, zx1, zy1 = 185, 80, 245, 230

files = sorted(glob.glob(os.path.join(OUT, "frame_*.png")))
idxs = [60, 80, 100]
tiles = []
for fi in idxs:
    a = np.array(Image.open(files[fi]).convert("RGBA"))[:, :, 3]
    crop = a[zy0:zy1, zx0:zx1]
    crop_pil = Image.fromarray(crop).resize(((zx1 - zx0) * 8, (zy1 - zy0) * 8), Image.NEAREST)
    tiles.append(np.array(crop_pil))
h, w = tiles[0].shape
n = len(tiles)
sheet = np.zeros((h, w * n), dtype=np.uint8)
for k, t in enumerate(tiles):
    sheet[:, k * w:(k + 1) * w] = t
# 灰度 -> 伪彩色（黑=透明，白=不透明，红=半透明）
vis = np.stack([sheet, sheet, sheet], axis=2)
out = os.path.join(DIAG, "alpha_zoom_idle_breath.png")
Image.fromarray(vis).save(out)
print(f"saved {out}")
