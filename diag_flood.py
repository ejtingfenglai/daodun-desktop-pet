#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""确认剑身楔形缺口是“内部封闭洞”(应填充) 还是“与边框连通”(背景)。"""
import cv2
import numpy as np

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)

vc = cv2.VideoCapture(SRC)
vc.set(cv2.CAP_PROP_POS_FRAMES, 60)
ok, frame = vc.read()
vc.release()
d = np.sqrt(((frame.astype(np.float32) - BG) ** 2).sum(axis=2))
hard = (d > 30).astype(np.uint8)
hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=1)
# flood from (0,0)
inv = (hard == 0).astype(np.uint8)
flood = inv.copy()
cv2.floodFill(flood, None, (0, 0), 1)
enclosed = (inv == 1) & (flood == 0)
# 楔形区域
x0, x1, y0, y1 = 434, 448, 230, 260
wedge = inv[y0:y1, x0:x1]
enc_wedge = enclosed[y0:y1, x0:x1]
print("楔形缺口区域透明像素数:", int(wedge.sum()))
print("其中被判定为封闭洞的像素数:", int(enc_wedge.sum()))
print("是否封闭洞(全部)?", bool(enc_wedge.sum() == wedge.sum() and wedge.sum() > 0))
# 看 wedge 是否和边框 flood 连通: 统计 wedge 像素里 flood==1 的数量
print("wedge 中与边框连通(背景)的像素数:", int((flood[y0:y1, x0:x1][wedge == 1] == 1).sum()))
