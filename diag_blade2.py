#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""定位剑身区域内的最低 alpha 像素，找出真正变透明的帧。"""
import os, glob
import numpy as np
import cv2
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\blade"
os.makedirs(DIAG, exist_ok=True)

def find_blade_box(a):
    """找画面左侧不透明物体的 bbox（剑）。"""
    h, w = a.shape
    left_half = a[:, :w // 2]
    ys, xs = np.where(left_half > 100)
    if len(xs) == 0:
        return None
    return (xs.min(), ys.min(), xs.max(), ys.max())

for action in ["idle", "idle_breath"]:
    d = os.path.join(OUT, action)
    files = sorted(glob.glob(os.path.join(d, "frame_*.png")))
    if not files:
        continue
    print(f"\n=== {action} ===")
    # 用第一帧定剑 bbox
    first = np.array(Image.open(files[0]).convert("RGBA"))
    box = find_blade_box(first[:, :, 3])
    if box is None:
        print("  找不到剑 bbox")
        continue
    x0, y0, x1, y1 = box
    print(f"  剑 bbox (左半主体): x[{x0},{x1}] y[{y0},{y1}]")
    worst = []
    for idx, f in enumerate(files):
        a = np.array(Image.open(f).convert("RGBA"))[:, :, 3]
        blade = a[y0:y1 + 1, x0:x1 + 1]
        amin = int(blade.min())
        if amin < 100:
            # 记录最低 alpha 的坐标
            ys, xs = np.where(blade == amin)
            gx, gy = x0 + xs[0], y0 + ys[0]
            worst.append((amin, idx, gx, gy))
    worst = sorted(worst)[:10]
    if not worst:
        print(f"  剑区域内无低 alpha 像素（最低 >=100）")
    else:
        print(f"  剑区域内最低 alpha 记录（min alpha, frame, x, y）：")
        for row in worst:
            print(f"    {row}")
