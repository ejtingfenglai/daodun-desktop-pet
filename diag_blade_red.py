#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 idle / idle_breath 剑身区域放大后合成到红色背景，透明缺口会显示红色。"""
import os, glob
import numpy as np
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\blade"

RED = np.array([255, 0, 0, 255], dtype=np.uint8)

def compose(im_rgba):
    bg = np.full_like(im_rgba, RED)
    a = im_rgba[:, :, 3:] / 255.0
    comp = (im_rgba[:, :, :3] * a + bg[:, :, :3] * (1 - a)).astype(np.uint8)
    return comp

zx0, zy0, zx1, zy1 = 185, 80, 245, 230

for action in ["idle", "idle_breath"]:
    d = os.path.join(OUT, action)
    files = sorted(glob.glob(os.path.join(d, "frame_*.png")))
    idxs = list(range(0, len(files), 20))
    idxs = [i for i in idxs if i < len(files)]
    tiles = []
    for i in idxs:
        im = np.array(Image.open(files[i]).convert("RGBA"))
        crop = compose(im)[zy0:zy1, zx0:zx1]
        crop_pil = Image.fromarray(crop).resize(((zx1 - zx0) * 4, (zy1 - zy0) * 4), Image.NEAREST)
        tiles.append(np.array(crop_pil))
    h, w = tiles[0].shape[:2]
    n = len(tiles)
    sheet = np.full((h, w * n, 3), RED[:3], dtype=np.uint8)
    for k, t in enumerate(tiles):
        sheet[:, k * w:(k + 1) * w] = t
    out = os.path.join(DIAG, f"blade_red_{action}.png")
    Image.fromarray(sheet).save(out)
    print(f"saved {out}")
