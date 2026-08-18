#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""方案: 候选=透明&明亮&d在中间段(剑身高光) &贴主体; 对候选做形态学闭运算
填实楔形缺口内部(低d中心); 背景腿缝d低→候选稀疏→不被填实。"""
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
    recover = cand == 1
    alpha[recover] = 255
    return alpha, hard, d, bright


def metrics(alpha, hard, d, bright):
    # 未解决的剑身高光: 透明 & 明亮 & 近白(d<20) & 贴主体
    subj = cv2.dilate((alpha > 0).astype(np.uint8), np.ones((3, 3), np.uint8), iterations=3)
    unresolved = (alpha == 0) & (subj == 1) & (bright > 210) & (d < 20)
    n_unresolved = int(unresolved.sum())
    n_recovered = int(((hard == 0) & (alpha > 0)).sum())
    # 最大边框连通透明块(腿缝等)面积, 衡量背景是否被填
    inv = (alpha == 0).astype(np.uint8)
    flood = inv.copy()
    cv2.floodFill(flood, None, (0, 0), 1)
    bg = (inv == 1) & (flood == 1)
    bn, bl, bst, _ = cv2.connectedComponentsWithStats(bg.astype(np.uint8), 8)
    max_bg = int(bst[1:, cv2.CC_STAT_AREA].max()) if bn > 1 else 0
    return n_unresolved, n_recovered, max_bg


def run(d_min, d_max, close_k, dil):
    vc = cv2.VideoCapture(SRC)
    u, r, b = [], [], []
    while True:
        ok, frame = vc.read()
        if not ok:
            break
        alpha, hard, d, bright = pipeline(frame, d_min, d_max, close_k, dil)
        u1, r1, b1 = metrics(alpha, hard, d, bright)
        u.append(u1); r.append(r1); b.append(b1)
    vc.release()
    n = len(u)
    print(f"d[{d_min},{d_max}] close_k={close_k} dil={dil}: "
          f"avg_unresolved={sum(u)/n:.0f} avg_recovered={sum(r)/n:.0f} avg_max_bg_hole={sum(b)/n:.0f}")


for dm in [2.5, 3.0, 3.5]:
    run(dm, 25, 15, 5)
print("--- 不同 close_k ---")
for ck in [9, 13, 17, 21]:
    run(3.0, 25, ck, 5)
