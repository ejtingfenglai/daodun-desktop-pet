#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""全帧扫描：验证凸包 footprints + 不同 d_min 在默认状态(idle_breath)下
剩余内部透明像素数，以及恢复像素是否都是明亮(非背景)。"""
import cv2
import numpy as np
from scipy.signal import convolve2d

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)


def internal_count(alpha, kernel=7):
    opaque = (alpha > 0).astype(np.float32)
    density = convolve2d(opaque, np.ones((kernel, kernel)), mode='same', boundary='fill') / (kernel * kernel)
    return int(((alpha == 0) & (density > 0.5)).sum())


def run(d_min, bright_min):
    vc = cv2.VideoCapture(SRC)
    total_frames = int(vc.get(cv2.CAP_PROP_FRAME_COUNT))
    max_internal = 0
    sum_recovered = 0
    sum_internal = 0
    nframes = 0
    while True:
        ok, frame = vc.read()
        if not ok:
            break
        nframes += 1
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        d = np.sqrt(((frame.astype(np.float32) - BG) ** 2).sum(axis=2))
        bright = rgb.mean(axis=2)
        hard = (d > 30).astype(np.uint8)
        hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=1)
        n, labels, stats, _ = cv2.connectedComponentsWithStats(hard, 8)
        subject = np.zeros_like(hard)
        if n > 1:
            largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
            subject[labels == largest] = 1
        ys, xs = np.where(subject == 1)
        if len(xs) >= 3:
            hull = cv2.convexHull(np.stack([xs, ys], axis=1))
            footprint = np.zeros_like(subject)
            cv2.fillConvexPoly(footprint, hull, 1)
        else:
            footprint = subject
        footprint = cv2.dilate(footprint, np.ones((3, 3), np.uint8), iterations=1)
        recover = (footprint == 1) & (hard == 0) & (d > d_min) & (bright > bright_min)
        alpha = (hard * 255).astype(np.uint8)
        sum_recovered += int(recover.sum())
        alpha[recover] = 255
        ic = internal_count(alpha)
        sum_internal += ic
        max_internal = max(max_internal, ic)
    vc.release()
    print(f"d_min={d_min:4.1f} bright_min={bright_min}: frames={nframes} "
          f"max_internal={max_internal} avg_internal={sum_internal/nframes:.1f} "
          f"avg_recovered/frame={sum_recovered/nframes:.1f}")


print("SRC:", SRC)
for dmin in [0.5, 1.0, 1.5]:
    run(dmin, 210)
