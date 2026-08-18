#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测量默认状态(idle_breath)中“明亮近白透明块”的几何：
它是否贴着主体(剑身)、是否被包围、面积多大。"""
import cv2
import numpy as np

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)


def analyze(frame):
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    d = np.sqrt(((frame.astype(np.float32) - BG) ** 2).sum(axis=2))
    bright = rgb.mean(axis=2)
    hard = (d > 30).astype(np.uint8)
    hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=1)
    subject = np.zeros_like(hard)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(hard, 8)
    if n > 1:
        largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        subject[labels == largest] = 1
    # 候选：透明 + 明亮 + 近白
    cand = (hard == 0) & (bright > 210) & (d < 12)
    cn, cl, cst, _ = cv2.connectedComponentsWithStats(cand.astype(np.uint8), 8)
    attached = cv2.dilate(subject, np.ones((3, 3), np.uint8), iterations=3)
    rows = []
    for lbl in range(1, cn):
        area = cst[lbl, cv2.CC_STAT_AREA]
        if area < 8:
            continue
        ys, xs = np.where(cl == lbl)
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        # 是否贴着主体
        touches = (attached[ys, xs] == 1).any()
        # 包围度：7x7 内不透明比例
        from scipy.signal import convolve2d
        dens = convolve2d((hard == 1).astype(np.float32), np.ones((7, 7)), mode='same', boundary='fill') / 49
        mean_dens = dens[ys, xs].mean()
        mean_bright = bright[ys, xs].mean()
        mean_d = d[ys, xs].mean()
        rows.append((area, (x0, y0, x1, y1), bool(touches), round(mean_dens, 2), round(mean_bright, 1), round(mean_d, 2)))
    return rows


vc = cv2.VideoCapture(SRC)
allrows = {}
for fi in [20, 40, 60, 80, 100, 110]:
    vc.set(cv2.CAP_PROP_POS_FRAMES, fi)
    ok, frame = vc.read()
    if ok:
        allrows[fi] = analyze(frame)
vc.release()

for fi, rows in allrows.items():
    print(f"\n=== frame {fi}: {len(rows)} candidate region(s) >=8px ===")
    for r in sorted(rows, reverse=True):
        print(f"  area={r[0]:4d} bbox(x0,y0,x1,y1)={r[1]} attached={r[2]} mean_dens={r[3]} mean_bright={r[4]} mean_d={r[5]}")
