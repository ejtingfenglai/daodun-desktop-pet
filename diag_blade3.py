#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""手动指定剑身 ROI，找 ROI 内 alpha 最低的位置和帧。"""
import os, glob
import numpy as np
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\blade"
os.makedirs(DIAG, exist_ok=True)

# 2× 输出 600x400，剑身在左侧偏上
ROI = {"x0": 170, "x1": 250, "y0": 70, "y1": 230}

for action in ["idle", "idle_breath"]:
    d = os.path.join(OUT, action)
    files = sorted(glob.glob(os.path.join(d, "frame_*.png")))
    if not files:
        continue
    print(f"\n=== {action} 剑身 ROI x[{ROI['x0']},{ROI['x1']}] y[{ROI['y0']},{ROI['y1']}] ===")
    worst = []
    for idx, f in enumerate(files):
        a = np.array(Image.open(f).convert("RGBA"))[:, :, 3]
        roi = a[ROI["y0"]:ROI["y1"] + 1, ROI["x0"]:ROI["x1"] + 1]
        amin = int(roi.min())
        if amin < 200:
            ys, xs = np.where(roi == amin)
            gx, gy = ROI["x0"] + xs[0], ROI["y0"] + ys[0]
            worst.append((amin, idx, gx, gy))
    worst = sorted(worst)[:20]
    if not worst:
        print(f"  ROI 内无低 alpha 像素（最低 >=200）")
    else:
        print(f"  ROI 内最低 alpha 记录（alpha, frame, x, y）：")
        for row in worst:
            print(f"    {row}")

# 可视化 alpha 通道，确认 ROI 位置
for action in ["idle"]:
    d = os.path.join(OUT, action)
    f = sorted(glob.glob(os.path.join(d, "frame_*.png")))[0]
    a = np.array(Image.open(f).convert("RGBA"))[:, :, 3]
    vis = np.stack([a, a, a, np.full_like(a, 255)], axis=2)
    # 画 ROI 红框
    x0, x1, y0, y1 = ROI["x0"], ROI["x1"], ROI["y0"], ROI["y1"]
    vis[y0:y1 + 1, x0:x0 + 2, :3] = [255, 0, 0]
    vis[y0:y1 + 1, x1:x1 + 2, :3] = [255, 0, 0]
    vis[y0:y0 + 2, x0:x1 + 1, :3] = [255, 0, 0]
    vis[y1:y1 + 2, x0:x1 + 1, :3] = [255, 0, 0]
    out = os.path.join(DIAG, "alpha_idle_roi.png")
    Image.fromarray(vis, "RGBA").save(out)
    print(f"\nsaved alpha ROI map: {out}")
