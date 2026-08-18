#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测试 bright_min 对剩余缺口的影响。"""
import cv2
import numpy as np
from scipy.signal import convolve2d

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)

vc = cv2.VideoCapture(SRC)
vc.set(cv2.CAP_PROP_POS_FRAMES, 80)
ok, frame = vc.read()
vc.release()

rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
d = np.sqrt(((frame.astype(np.float32) - BG) ** 2).sum(axis=2))
bright = rgb.mean(axis=2)
sx0, sy0, sx1, sy1 = 350, 60, 520, 360
roi_d = d[sy0:sy1, sx0:sx1]
roi_bright = bright[sy0:sy1, sx0:sx1]

def simulate(d_min, bright_min, dilate):
    hard = (roi_d > 30).astype(np.uint8)
    hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=1)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(hard, 8)
    subject = np.zeros_like(hard)
    if n > 1:
        largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        subject[labels == largest] = 1
    footprint = cv2.dilate(subject, np.ones((dilate, dilate), np.uint8), iterations=1)
    recover = (footprint == 1) & (hard == 0) & (roi_d > d_min) & (roi_bright > bright_min)
    alpha = (hard * 255).astype(np.uint8)
    alpha[recover] = 255
    opaque = (alpha > 0).astype(np.float32)
    density = convolve2d(opaque, np.ones((7, 7)), mode='same', boundary='fill') / 49
    internal = (alpha == 0) & (density > 0.5)
    return int(internal.sum())

print("bright_min -> internal transparent pixels (d_min=1.0, dilate=8)")
for bm in [50, 100, 150, 180, 210]:
    print(f"  {bm} -> {simulate(1.0, bm, 8)}")

# 打印剩余内部透明像素的信息
bm = 50
hard = (roi_d > 30).astype(np.uint8)
hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=1)
n, labels, stats, _ = cv2.connectedComponentsWithStats(hard, 8)
subject = np.zeros_like(hard)
if n > 1:
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    subject[labels == largest] = 1
footprint = cv2.dilate(subject, np.ones((8, 8), np.uint8), iterations=1)
recover = (footprint == 1) & (hard == 0) & (roi_d > 1.0) & (roi_bright > bm)
alpha = (hard * 255).astype(np.uint8)
alpha[recover] = 255
opaque = (alpha > 0).astype(np.float32)
density = convolve2d(opaque, np.ones((7, 7)), mode='same', boundary='fill') / 49
internal = (alpha == 0) & (density > 0.5)
ys, xs = np.where(internal)
print(f"\n剩余 {len(xs)} 个内部透明像素（源坐标 | BGR | d | bright）：")
bgr_roi = frame[sy0:sy1, sx0:sx1]
for k in range(min(30, len(xs))):
    ly, lx = ys[k], xs[k]
    gx, gy = sx0 + lx, sy0 + ly
    print(f"  ({gx},{gy}) BGR={bgr_roi[ly,lx]} d={roi_d[ly,lx]:5.1f} bright={roi_bright[ly,lx]:6.1f}")
