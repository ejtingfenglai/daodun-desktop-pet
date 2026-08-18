#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""方案: 近白高光(d in [D_LO,T_KEY])并入主体, 只保留最大连通块(角色), 背景噪点被丢弃。
测量楔形缺口残留 + 背景噪点。"""
import cv2
import numpy as np

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)


def run(d_lo, bright_min, tkey=30, keep_min=200):
    vc = cv2.VideoCapture(SRC)
    wedge_left, speckle = [], []
    n = 0
    while True:
        ok, frame = vc.read()
        if not ok:
            break
        n += 1
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        d = np.sqrt(((frame.astype(np.float32) - BG) ** 2).sum(axis=2))
        bright = rgb.mean(axis=2)
        layer1 = d > tkey
        layer2 = (d >= d_lo) & (d <= tkey) & (bright > bright_min)
        bin_a = (layer1 | layer2).astype(np.uint8)
        cn, labels, stats, _ = cv2.connectedComponentsWithStats(bin_a, 8)
        keep = np.zeros_like(bin_a)
        if cn > 1:
            largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
            keep[labels == largest] = 1
            for lbl in range(1, cn):
                if lbl != largest and stats[lbl, cv2.CC_STAT_AREA] >= keep_min:
                    keep[labels == lbl] = 1
        # 填内部封闭洞
        inv = (keep == 0).astype(np.uint8)
        flood = inv.copy()
        cv2.floodFill(flood, None, (0, 0), 1)
        enclosed = (inv == 1) & (flood == 0)
        keep[enclosed] = 1
        w = keep[225:276, 430:453]
        wedge_left.append(int((w == 0).sum()))
        # 噪点: 现存小不透明块(不属主体, 面积<150)
        bin2 = keep.astype(np.uint8)
        cn2, lab2, st2, _ = cv2.connectedComponentsWithStats(bin2, 8)
        main = 1 + int(np.argmax(st2[1:, cv2.CC_STAT_AREA])) if cn2 > 1 else 1
        sp = sum(1 for l in range(1, cn2) if l != main and st2[l, cv2.CC_STAT_AREA] < 150)
        speckle.append(sp)
    vc.release()
    print(f"d_lo={d_lo} bright>={bright_min}: wedge残留={sum(wedge_left)/n:.0f}  小噪点块={sum(speckle)/n:.0f}")


for dlo in [2, 3, 4]:
    run(dlo, 210)
run(3, 200)
run(3, 220)
