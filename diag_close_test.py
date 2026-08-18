#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测试不同大小闭运算对剑身缺口的修复效果。"""
import os, glob
import numpy as np
import cv2
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\blade"
os.makedirs(DIAG, exist_ok=True)

BLUE = np.array([135, 180, 235, 255], dtype=np.uint8)

def compose(im_rgba):
    bg = np.full_like(im_rgba, BLUE)
    a = im_rgba[:, :, 3:] / 255.0
    comp = (im_rgba[:, :, :3] * a + bg[:, :, :3] * (1 - a)).astype(np.uint8)
    return comp

files = sorted(glob.glob(os.path.join(OUT, "frame_*.png")))
# 取有明显缺口的帧：frame 60, 80, 100
for fi in [60, 80, 100]:
    if fi >= len(files):
        continue
    im = np.array(Image.open(files[fi]).convert("RGBA"))
    tiles = []
    labels = []
    for ksize in [3, 5, 7, 9]:
        a = im[:, :, 3].copy()
        bin_a = (a > 0).astype(np.uint8)
        kernel = np.ones((ksize, ksize), np.uint8)
        closed = cv2.morphologyEx(bin_a, cv2.MORPH_CLOSE, kernel, iterations=1)
        # 用 closed 作为新 alpha，RGB 不变
        new = im.copy()
        new[:, :, 3] = (closed * 255).astype(np.uint8)
        tiles.append(compose(new))
        labels.append(f"{ksize}x{ksize}")
    # 原图
    tiles.insert(0, compose(im))
    labels.insert(0, "orig")
    n = len(tiles)
    h, w = tiles[0].shape[:2]
    sheet = np.full((h, w * n, 3), BLUE[:3], dtype=np.uint8)
    for k, t in enumerate(tiles):
        sheet[:, k * w:(k + 1) * w] = t
    out = os.path.join(DIAG, f"close_test_f{fi}.png")
    Image.fromarray(sheet).save(out)
    print(f"saved {out}")
