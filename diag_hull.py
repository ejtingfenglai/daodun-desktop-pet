#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测试用凸包作为 footprints 修复剑身缺口。"""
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

    def simulate(footprint_mode, d_min, bright_min):
        hard = (roi_d > 30).astype(np.uint8)
        hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=1)
        n, labels, stats, _ = cv2.connectedComponentsWithStats(hard, 8)
        subject = np.zeros_like(hard)
        if n > 1:
            largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
            subject[labels == largest] = 1

        if footprint_mode == "dilate8":
            footprint = cv2.dilate(subject, np.ones((8, 8), np.uint8), iterations=1)
        elif footprint_mode == "hull":
            ys, xs = np.where(subject == 1)
            if len(xs) >= 3:
                pts = np.stack([xs, ys], axis=1)
                hull = cv2.convexHull(pts)
                footprint = np.zeros_like(subject)
                cv2.fillConvexPoly(footprint, hull, 1)
            else:
                footprint = subject
        elif footprint_mode == "dilate16":
            footprint = cv2.dilate(subject, np.ones((16, 16), np.uint8), iterations=1)

        recover = (footprint == 1) & (hard == 0) & (roi_d > d_min) & (roi_bright > bright_min)
        alpha = (hard * 255).astype(np.uint8)
        alpha[recover] = 255
        opaque = (alpha > 0).astype(np.float32)
        density = convolve2d(opaque, np.ones((7, 7)), mode='same', boundary='fill') / 49
        internal = (alpha == 0) & (density > 0.5)
        return int(internal.sum())

    print(f"\nframe {fi}:")
    for mode in ["dilate8", "dilate16", "hull"]:
        for d_min in [0.5, 1.0, 2.0]:
            n = simulate(mode, d_min, 210)
            print(f"  {mode} d_min={d_min} -> {n:4d}")
vc.release()
