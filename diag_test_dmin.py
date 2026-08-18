#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""模拟不同 d_min/dilate 组合，统计 frame 80 剑身内部剩余透明像素。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cv2
import numpy as np
from scipy.signal import convolve2d
import remove_bg as rb

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)

vc = cv2.VideoCapture(SRC)
vc.set(cv2.CAP_PROP_POS_FRAMES, 80)
ok, frame = vc.read()
vc.release()

rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
d = np.sqrt(((frame.astype(np.float32) - BG) ** 2).sum(axis=2))
bright = rgb.mean(axis=2)

# 剑身 ROI
sx0, sy0, sx1, sy1 = 350, 60, 520, 360
roi_d = d[sy0:sy1, sx0:sx1]
roi_bright = bright[sy0:sy1, sx0:sx1]

def simulate(t_key, d_min, bright_min, dilate):
    hard = (roi_d > t_key).astype(np.uint8)
    kernel3 = np.ones((3, 3), np.uint8)
    hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, kernel3, iterations=1)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(hard, 8)
    subject = np.zeros_like(hard)
    if n > 1:
        largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        subject[labels == largest] = 1
    footprint = cv2.dilate(subject, np.ones((dilate, dilate), np.uint8), iterations=1)
    recover = (footprint == 1) & (hard == 0) & (roi_d > d_min) & (roi_bright > bright_min)
    alpha = (hard * 255).astype(np.uint8)
    alpha[recover] = 255
    # 找内部透明像素
    opaque = (alpha > 0).astype(np.float32)
    density = convolve2d(opaque, np.ones((7, 7)), mode='same', boundary='fill') / 49
    internal = (alpha == 0) & (density > 0.5)
    return int(internal.sum())

print("参数 (t_key, d_min, bright_min, dilate) -> 内部透明像素数")
for d_min in [0.5, 1.0, 1.5, 2.0]:
    for dilate in [3, 5, 8, 12]:
        n = simulate(30, d_min, 210, dilate)
        print(f"  (30, {d_min:3.1f}, 210, {dilate:2d}) -> {n:4d}")
