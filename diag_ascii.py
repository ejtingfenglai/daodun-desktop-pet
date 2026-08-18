#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把剑身区域打印成 ASCII:#=不透明 . =透明, 看真实结构。"""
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
# 区域: x=410..470, y=200..340
x0, x1, y0, y1 = 410, 470, 200, 340
sub = hard[y0:y1, x0:x1]
lines = []
for r in range(sub.shape[0]):
    row = "".join('#' if sub[r, c] else '.' for c in range(sub.shape[1]))
    lines.append(row)
print(f"frame60 blade region x[{x0},{x1}] y[{y0},{y1}]  (#=opaque . =transparent)")
for i, ln in enumerate(lines):
    if ln.strip('.') == '':
        continue
    print(f"{y0+i:4d}|{ln}")
