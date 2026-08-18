#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测试降低 T_KEY 直接把剑身高光(d~5-12)算作不透明, 测量楔形残留与背景噪点。"""
import cv2
import numpy as np

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)


def run(tkey):
    vc = cv2.VideoCapture(SRC)
    wedge_left = []
    speckle = []
    n = 0
    while True:
        ok, frame = vc.read()
        if not ok:
            break
        n += 1
        d = np.sqrt(((frame.astype(np.float32) - BG) ** 2).sum(axis=2))
        hard = (d > tkey).astype(np.uint8)
        hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=1)
        # 楔形残留
        w = hard[225:276, 430:453]
        wedge_left.append(int((w == 0).sum()))
        # 背景噪点: 不贴主连通块的小不透明块(面积<150) 且远离主体
        bin_a = (hard == 1).astype(np.uint8)
        cn, labels, stats, _ = cv2.connectedComponentsWithStats(bin_a, 8)
        main = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA])) if cn > 1 else 1
        sp = 0
        for lbl in range(1, cn):
            if lbl == main:
                continue
            if stats[lbl, cv2.CC_STAT_AREA] < 150:
                sp += 1
        speckle.append(sp)
    vc.release()
    print(f"T_KEY={tkey:2d}: wedge透明残留={sum(wedge_left)/n:.0f}  平均小噪点块数={sum(speckle)/n:.0f}")


for t in [3, 4, 5, 6, 8, 10]:
    run(t)
