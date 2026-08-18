#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""最终评估: 最大连通块方案. 报告楔形[真实高光]残留、整体膨胀量、并打印楔形ASCII。"""
import cv2
import numpy as np

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)
D_LO, BRIGHT_MIN, T_KEY = 2, 210, 30


def process(frame):
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    d = np.sqrt(((frame.astype(np.float32) - BG) ** 2).sum(axis=2))
    bright = rgb.mean(axis=2)
    layer1 = d > T_KEY
    layer2 = (d >= D_LO) & (d <= T_KEY) & (bright > BRIGHT_MIN)
    bin_a = (layer1 | layer2).astype(np.uint8)
    cn, labels, stats, _ = cv2.connectedComponentsWithStats(bin_a, 8)
    keep = np.zeros_like(bin_a)
    if cn > 1:
        largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        keep[labels == largest] = 1
        for lbl in range(1, cn):
            if lbl != largest and stats[lbl, cv2.CC_STAT_AREA] >= 200:
                keep[labels == lbl] = 1
    inv = (keep == 0).astype(np.uint8)
    flood = inv.copy()
    cv2.floodFill(flood, None, (0, 0), 1)
    keep[(inv == 1) & (flood == 0)] = 1
    return keep, layer1, d


vc = cv2.VideoCapture(SRC)
# 整体膨胀量 + 楔形真实高光残留
gains, real_gaps = [], []
nf = 0
while True:
    ok, frame = vc.read()
    if not ok:
        break
    nf += 1
    keep, layer1, d = process(frame)
    base = int(layer1.sum())
    gains.append(int(keep.sum()) - base)
    # 楔形 bbox 内: 透明(d<30) 且 d>=D_LO 的真实高光缺口
    region = keep[225:276, 430:453]
    dreg = d[225:276, 430:453]
    real = ((region == 0) & (dreg >= D_LO) & (dreg < 30)).sum()
    real_gaps.append(int(real))
vc.release()
print(f"帧数={nf} 平均膨胀(相对硬色键不透明像素): {sum(gains)/nf:.0f}  "
      f"({100*sum(gains)/nf/max(1,(layer1.sum())):.2f}% 相对无意义,用绝对)")
print(f"楔形[真实高光]残留(应≈0): {sum(real_gaps)/nf:.0f}")

# 打印第60帧楔形ASCII: #=不透明 . =透明
vc = cv2.VideoCapture(SRC)
vc.set(cv2.CAP_PROP_POS_FRAMES, 60)
ok, frame = vc.read()
vc.release()
keep, layer1, d = process(frame)
sub = keep[225:276, 418:462]
lines = []
for r in range(sub.shape[0]):
    row = "".join('#' if sub[r, c] else '.' for c in range(sub.shape[1]))
    lines.append(row)
print("\nframe60 楔形区域 (x418-462, y225-276) #=不透明 .=透明")
for i, ln in enumerate(lines):
    if ln.strip('.') == '':
        continue
    print(f"{225+i:4d}|{ln}")
