#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测试：对已硬色键的 mask 做不同半径的形态学闭运算(桥接窄缝)，
测量：整体膨胀量(防过胖)、剑身窄缝是否闭合、宽腿缝是否保留。"""
import cv2
import numpy as np

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)


def analyze(frame):
    d = np.sqrt(((frame.astype(np.float32) - BG) ** 2).sum(axis=2))
    hard = (d > 30).astype(np.uint8)
    hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=1)
    subject = np.zeros_like(hard)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(hard, 8)
    if n > 1:
        largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        subject[labels == largest] = 1
    subj_area = int(subject.sum())
    res = {}
    for k in [9, 13, 17, 21, 25]:
        closed = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8), iterations=1)
        added = int((closed == 1).sum()) - int((hard == 1).sum())
        # 剑身窄缝区域(x430-450,y210-330)残留透明
        roi = closed[210:330, 430:450]
        blade_gap_left = int((roi == 0).sum())
        # 最大“背景连通透明块”(边框可达)面积：腿缝等
        inv = (closed == 0).astype(np.uint8)
        flood = inv.copy()
        cv2.floodFill(flood, None, (0, 0), 1)
        bg = (inv == 1) & (flood == 1)
        # 去掉贴边极小块，找最大背景洞
        bn, bl, bst, _ = cv2.connectedComponentsWithStats(bg.astype(np.uint8), 8)
        max_bg = int(bst[1:, cv2.CC_STAT_AREA].max()) if bn > 1 else 0
        res[k] = (added, blade_gap_left, max_bg)
    return subj_area, res


vc = cv2.VideoCapture(SRC)
agg = {}
for fi in [20, 40, 60, 80, 100, 110]:
    vc.set(cv2.CAP_PROP_POS_FRAMES, fi)
    ok, frame = vc.read()
    if ok:
        sa, res = analyze(frame)
        for k, (added, bg_left, maxbg) in res.items():
            agg.setdefault(k, []).append((sa, added, bg_left, maxbg))
vc.release()

print("k : avg_added  avg_blade_gap_px  avg_max_bg_hole")
for k in [9, 13, 17, 21, 25]:
    rows = agg[k]
    avg_added = sum(r[1] for r in rows) / len(rows)
    avg_bg = sum(r[2] for r in rows) / len(rows)
    avg_maxbg = sum(r[3] for r in rows) / len(rows)
    print(f"{k:2d}: {avg_added:8.0f}  {avg_bg:14.0f}  {avg_maxbg:14.0f}")
