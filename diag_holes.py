#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""检测“主体内部的透明缺口”(notch)：透明像素但周围小窗口大多是不透明主体。"""
import os, glob
import numpy as np
import cv2
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\holes"
os.makedirs(DIAG, exist_ok=True)

def interior_transparent(alpha, win=15, thresh=0.35):
    opaque = (alpha >= 10).astype(np.uint8)
    kernel = np.ones((win, win), np.uint8)
    op_sum = cv2.filter2D(opaque, -1, kernel)
    op_den = win * win
    density = op_sum / op_den
    trans = (alpha < 10).astype(np.uint8)
    return (trans == 1) & (density > thresh)

for action in sorted(os.listdir(OUT)):
    d = os.path.join(OUT, action)
    if not os.path.isdir(d):
        continue
    files = sorted(glob.glob(os.path.join(d, "frame_*.png")))
    if not files:
        continue
    tot = 0
    worst = None
    worst_n = -1
    for f in files:
        a = np.array(Image.open(f).convert("RGBA"))[:, :, 3]
        defect = interior_transparent(a)
        n = int(defect.sum())
        tot += n
        if n > worst_n:
            worst_n = n
            worst = (f, defect, a)
    print(f"{action:14s} 帧={len(files):3d}  内部透明缺口总像素={tot:7d}  最严重帧={worst_n}")
    if worst is None or worst_n <= 0:
        continue
    f, defect, a = worst
    im = np.array(Image.open(f).convert("RGBA"))
    base = im.copy()
    base[:, :, 0] = np.where(defect, 255, base[:, :, 0])
    base[:, :, 1] = np.where(defect, 0, base[:, :, 1])
    base[:, :, 2] = np.where(defect, 0, base[:, :, 2])
    base[:, :, 3] = np.where(defect, 255, base[:, :, 3])
    out = os.path.join(DIAG, f"notch_{action}.png")
    Image.fromarray(base, "RGBA").save(out)
    print(f"    -> 已保存高亮图 {out}")
