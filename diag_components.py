#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""分析色键后主体连通块分布，确认剑尖是否被分成独立小块。"""
import os, glob
import numpy as np
import cv2
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath"
SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)
T_KEY = 30

def analyze(frame_bgr):
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    d = np.sqrt(((frame_bgr.astype(np.float32) - BG) ** 2).sum(axis=2))
    alpha = np.where(d > T_KEY, 255, 0).astype(np.uint8)
    kernel3 = np.ones((3, 3), np.uint8)
    alpha = cv2.morphologyEx(alpha, cv2.MORPH_CLOSE, kernel3, iterations=1)
    n, labels, stats, centroids = cv2.connectedComponentsWithStats(alpha, 8)
    print(f"  连通块数(含背景)={n}")
    for i in range(1, n):
        area = int(stats[i, cv2.CC_STAT_AREA])
        cx, cy = centroids[i]
        print(f"    #{i}: area={area:5d}  bbox=({int(stats[i,0])},{int(stats[i,1])},{int(stats[i,2])},{int(stats[i,3])})  centroid=({cx:.0f},{cy:.0f})")
    return alpha, labels, stats

import cv2 as cv
vc = cv.VideoCapture(SRC)
for fi in [0, 60, 80, 100]:
    vc.set(cv.CAP_PROP_POS_FRAMES, fi)
    ok, frame = vc.read()
    if not ok:
        continue
    print(f"\n=== frame {fi} ===")
    analyze(frame)
vc.release()
