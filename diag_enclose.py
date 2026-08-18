#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""改进方案：仅恢复【被不透明包围的】明亮近白像素(刀身高光缺口)，
不碰开放的背景缺口(腿缝/身剑之间)。不需要凸包。"""
import cv2
import numpy as np
from scipy.signal import convolve2d

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)


def dens(alpha, k=7):
    opaque = (alpha > 0).astype(np.float32)
    return convolve2d(opaque, np.ones((k, k)), mode='same', boundary='fill') / (k * k)


def run(d_min, bright_min, dens_thr):
    vc = cv2.VideoCapture(SRC)
    nframes = 0
    max_internal = 0
    sum_internal = 0
    sum_recovered = 0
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
        alpha = (hard * 255).astype(np.uint8)
        density = dens(alpha)  # 用硬色键结果计算包围度
        recover = (hard == 0) & (density > dens_thr) & (bright > bright_min) & (d > d_min)
        sum_recovered += int(recover.sum())
        alpha[recover] = 255
        ic = int(((alpha == 0) & (dens(alpha) > 0.5)).sum())
        sum_internal += ic
        max_internal = max(max_internal, ic)
    vc.release()
    print(f"d_min={d_min:4.1f} bright_min={bright_min} dens_thr={dens_thr}: frames={nframes} "
          f"max_internal={max_internal} avg_internal={sum_internal/nframes:.1f} "
          f"avg_recovered/frame={sum_recovered/nframes:.1f}")


print("SRC:", SRC)
for dmin in [0.5, 1.0, 2.0]:
    run(dmin, 210, 0.5)
