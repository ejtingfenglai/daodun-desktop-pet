#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""定向测量: 剑身楔形缺口(x430-452,y225-275)是否被填实, 以及下半身(腿缝)是否过度恢复。"""
import cv2
import numpy as np

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)


def pipeline(frame, d_min, d_max, close_k, dil):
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
    foot = cv2.dilate(subject, np.ones((dil, dil), np.uint8), iterations=1)
    cand = (hard == 0) & (foot == 1) & (bright > 210) & (d >= d_min) & (d <= d_max)
    cand = cv2.morphologyEx(cand.astype(np.uint8), cv2.MORPH_CLOSE,
                            np.ones((close_k, close_k), np.uint8), iterations=1)
    alpha = (hard * 255).astype(np.uint8)
    alpha[cand == 1] = 255
    return alpha, hard


def run(d_min, d_max, close_k, dil):
    vc = cv2.VideoCapture(SRC)
    wedge_left_total = 0
    wedge_total = 0
    leg_recov_total = 0
    leg_area_total = 0
    n = 0
    while True:
        ok, frame = vc.read()
        if not ok:
            break
        n += 1
        alpha, hard = pipeline(frame, d_min, d_max, close_k, dil)
        a = alpha > 0
        # 楔形缺口
        w = a[225:276, 430:453]
        wfull = (hard == 0)[225:276, 430:453]
        wedge_left_total += int((~w).sum())
        wedge_total += int(wfull.sum())
        # 下半身腿缝(整体 y>380 的背景连通块里被恢复的部分)
        inv = (~a).astype(np.uint8)
        flood = inv.copy()
        cv2.floodFill(flood, None, (0, 0), 1)
        bg = (inv == 1) & (flood == 1)
        # 腿缝里被误恢复: 在 bg 内但 alpha>0 → 不可能(矛盾). 改为: 下半身 recovered 量
        recov = (hard == 0) & a
        leg_recov_total += int(recov[380:, :].sum())
        leg_area_total += int((hard == 0)[380:, :].sum())
    vc.release()
    print(f"d[{d_min},{d_max}] ck={close_k} dil={dil}: "
          f"wedge透明残留={wedge_left_total/n:.0f}/{wedge_total/n:.0f} "
          f"下半身recovered={leg_recov_total/n:.0f}/{leg_area_total/n:.0f}({100*leg_recov_total/leg_area_total:.1f}%)")


run(3.0, 25, 15, 5)
run(3.0, 25, 17, 5)
run(2.5, 25, 15, 5)
run(3.5, 25, 15, 5)
run(3.0, 25, 15, 8)
