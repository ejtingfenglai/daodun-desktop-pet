#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 idle / idle_breath 输出帧合成到蓝色桌面上，找剑身透明缺口。"""
import os, glob
import numpy as np
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\blade"
os.makedirs(DIAG, exist_ok=True)

BLUE = np.array([135, 180, 235, 255], dtype=np.uint8)  # 类似截图的蓝色桌面

def compose_over_blue(png_path):
    im = np.array(Image.open(png_path).convert("RGBA"))
    bg = np.full_like(im, BLUE)
    a = im[:, :, 3:] / 255.0
    comp = (im[:, :, :3] * a + bg[:, :, :3] * (1 - a)).astype(np.uint8)
    return comp

for action in ["idle", "idle_breath", "slash", "slash2", "click_action"]:
    d = os.path.join(OUT, action)
    files = sorted(glob.glob(os.path.join(d, "frame_*.png")))
    if not files:
        continue
    # 取若干帧
    idxs = [0, 30, 60, 90, 120]
    idxs = [i for i in idxs if i < len(files)]
    tiles = [compose_over_blue(files[i]) for i in idxs]
    n = len(tiles)
    h, w = tiles[0].shape[:2]
    sheet = np.full((h, w * n, 3), BLUE[:3], dtype=np.uint8)
    for k, t in enumerate(tiles):
        sheet[:, k * w:(k + 1) * w] = t
    out = os.path.join(DIAG, f"blue_{action}.png")
    Image.fromarray(sheet).save(out)
    print(f"saved {out}")
