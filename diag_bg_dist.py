#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测量背景(不贴主体、边框连通)的 d 分布，以及剑身缺口的 d 分布，
确定 RECOVER_D_MIN 安全阈值。"""
import cv2
import numpy as np

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)


def stats(frame):
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    d = np.sqrt(((frame.astype(np.float32) - BG) ** 2).sum(axis=2))
    bright = rgb.mean(axis=2)
    hard = (d > 30).astype(np.uint8)
    hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=1)
    subject = np.zeros_like(hard)
    n, labels, stats_, _ = cv2.connectedComponentsWithStats(hard, 8)
    if n > 1:
        largest = 1 + int(np.argmax(stats_[1:, cv2.CC_STAT_AREA]))
        subject[labels == largest] = 1
    # 背景 = 透明 且 从边框可达(不贴主体)
    inv = (hard == 0).astype(np.uint8)
    flood = inv.copy()
    cv2.floodFill(flood, None, (0, 0), 1)
    bg_reach = (inv == 1) & (flood == 1)
    # 剑身缺口候选 = 透明 + 明亮(>210) + 贴主体
    attached = cv2.dilate(subject, np.ones((3, 3), np.uint8), iterations=3)
    gap = (hard == 0) & (bright > 210) & (attached == 1)
    d_bg = d[bg_reach]
    d_gap = d[gap & (d < 15)]  # 只看近白部分
    return d_bg, d_gap


vc = cv2.VideoCapture(SRC)
allbg, allgap = [], []
for fi in range(0, 121, 10):
    vc.set(cv2.CAP_PROP_POS_FRAMES, fi)
    ok, frame = vc.read()
    if ok:
        dbg, dgap = stats(frame)
        allbg.append(dbg); allgap.append(dgap)
vc.release()

bg = np.concatenate(allbg)
gap = np.concatenate(allgap)
print("=== 背景(边框连通透明) d 分布 ===")
for p in [50, 90, 99, 99.9, 100]:
    print(f"  p{p}: {np.percentile(bg, p):.2f}")
print("  背景 d>4 的像素占比: {:.4%}".format((bg > 4).mean()))
print("  背景 d>3 的像素占比: {:.4%}".format((bg > 3).mean()))
print("=== 剑身缺口(贴主体近白) d 分布 ===")
if gap.size:
    for p in [1, 5, 50, 90, 99]:
        print(f"  p{p}: {np.percentile(gap, p):.2f}")
    print("  缺口 d<4 的像素占比: {:.4%}".format((gap < 4).mean()))
    print("  缺口 d<3 的像素占比: {:.4%}".format((gap < 3).mean()))
else:
    print("  无缺口像素")
