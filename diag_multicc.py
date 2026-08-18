#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测试“保留多个连通块 + 小膨胀”对剑身缺口的修复效果。"""
import cv2
import numpy as np
from scipy.signal import convolve2d

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)

vc = cv2.VideoCapture(SRC)
for fi in [60, 80, 100]:
    vc.set(cv2.CAP_PROP_POS_FRAMES, fi)
    ok, frame = vc.read()
    if not ok:
        continue
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    d = np.sqrt(((frame.astype(np.float32) - BG) ** 2).sum(axis=2))
    bright = rgb.mean(axis=2)
    sx0, sy0, sx1, sy1 = 350, 60, 520, 360
    roi_d = d[sy0:sy1, sx0:sx1]
    roi_bright = bright[sy0:sy1, sx0:sx1]

    def simulate(d_min, bright_min, dilate, area_min):
        hard = (roi_d > 30).astype(np.uint8)
        hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=1)
        n, labels, stats, _ = cv2.connectedComponentsWithStats(hard, 8)
        subject = np.zeros_like(hard)
        if n > 1:
            for i in range(1, n):
                if stats[i, cv2.CC_STAT_AREA] >= area_min:
                    subject[labels == i] = 1
        if subject.sum() == 0:
            subject = hard
        footprint = cv2.dilate(subject, np.ones((dilate, dilate), np.uint8), iterations=1)
        recover = (footprint == 1) & (hard == 0) & (roi_d > d_min) & (roi_bright > bright_min)
        alpha = (hard * 255).astype(np.uint8)
        alpha[recover] = 255
        opaque = (alpha > 0).astype(np.float32)
        density = convolve2d(opaque, np.ones((7, 7)), mode='same', boundary='fill') / 49
        internal = (alpha == 0) & (density > 0.5)
        return int(internal.sum())

    print(f"\nframe {fi}:")
    for area_min in [0, 50, 100, 200, 500]:
        for dilate in [3, 5, 8]:
            n = simulate(1.0, 210, dilate, area_min)
            print(f"  area_min={area_min:4d} dilate={dilate} -> {n:4d}")
vc.release()
