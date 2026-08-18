#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""安全变体: 以硬色键(d>30)最大块为主体种子, 仅在其膨胀足迹内恢复近白高光,
再用闭运算填实缺口。避免把边框背景近白并入。
测量: idle 楔形真实高光残留; 单击/犯困最大块是否触边/是否过大。"""
import cv2
import numpy as np

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun"
BG = np.array([254, 254, 254], dtype=np.float32)
D_LO, BR, KEY, FPD, CK = 2, 210, 30, 10, 15


def chroma(frame):
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    d = np.sqrt(((frame.astype(np.float32) - BG) ** 2).sum(axis=2))
    bright = rgb.mean(axis=2)
    hard = (d > KEY).astype(np.uint8)
    hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=1)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(hard, 8)
    subject = np.zeros_like(hard)
    if n > 1:
        li = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        subject[labels == li] = 1
    near = (d >= D_LO) & (d <= KEY) & (bright >= BR)
    foot = cv2.dilate(subject, np.ones((FPD, FPD), np.uint8), iterations=1)
    rec = (near & (foot == 1)).astype(np.uint8)
    rec = cv2.morphologyEx(rec, cv2.MORPH_CLOSE, np.ones((CK, CK), np.uint8), iterations=1)
    alpha = ((hard > 0) | (rec > 0)).astype(np.uint8) * 255
    return alpha, d


def wedge_metric(frame):
    alpha, d = chroma(frame)
    reg = alpha[225:276, 430:453]
    dreg = d[225:276, 430:453]
    return int(((reg == 0) & (dreg >= D_LO) & (dreg < KEY)).sum())


def border_check(fname):
    vc = cv2.VideoCapture(fname)
    ok, frame = vc.read()
    vc.release()
    alpha, _ = chroma(frame)
    H, W = frame.shape[:2]
    n, labels, stats, _ = cv2.connectedComponentsWithStats((alpha > 0).astype(np.uint8), 8)
    li = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    x0, y0, w, h = stats[li, 0], stats[li, 1], stats[li, 2], stats[li, 3]
    touches = (x0 <= 1) or (y0 <= 1) or (x0 + w >= W - 2) or (y0 + h >= H - 2)
    return touches, int(stats[li, 4]), W * H


if __name__ == "__main__":
    vc = cv2.VideoCapture(f"{SRC}/呼吸（默认状态）.mp4")
    ws = []
    while True:
        ok, frame = vc.read()
        if not ok:
            break
        ws.append(wedge_metric(frame))
    vc.release()
    print(f"idle 楔形真实高光残留(应≈0): {sum(ws)/len(ws):.0f}")
    for f in ["单击动作.mp4", "犯困.mp4", "劈砍循环.mp4", "开心摇动2.mp4"]:
        t, area, tot = border_check(f"{SRC}/{f}")
        print(f"{f}: 触边={t} 最大块={area}/{tot}({100*area/tot:.1f}%)")
