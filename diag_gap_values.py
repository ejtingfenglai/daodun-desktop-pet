#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""检查 idle_breath frame 80 剑身缺口处透明像素的 RGB/d/亮度。"""
import numpy as np
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath\frame_00080.png"
BG = np.array([254, 254, 254], dtype=np.float32)

im = np.array(Image.open(OUT).convert("RGBA"))
rgb = im[:, :, :3].astype(np.float32)
a = im[:, :, 3]
d = np.sqrt(((rgb - BG) ** 2).sum(axis=2))
bright = rgb.mean(axis=2)

# 剑身 ROI
zx0, zy0, zx1, zy1 = 185, 80, 245, 230
roi_a = a[zy0:zy1, zx0:zx1]
roi_d = d[zy0:zy1, zx0:zx1]
roi_bright = bright[zy0:zy1, zx0:zx1]

# 找 ROI 内透明像素（alpha=0）
ys, xs = np.where(roi_a == 0)
print(f"ROI 内 alpha=0 像素总数: {len(xs)}")
# 只关注被不透明像素包围的（即缺口，而非 ROI 外背景）：用 5x5 窗口不透明密度 >0.3
from scipy.signal import convolve2d
opaque = (roi_a > 0).astype(np.float32)
density = convolve2d(opaque, np.ones((5, 5)), mode='same', boundary='fill') / 25
mask = (roi_a == 0) & (density > 0.3)
ys2, xs2 = np.where(mask)
print(f"其中 5x5 密度>0.3 的缺口像素数: {len(xs2)}")
if len(xs2) > 0:
    # 按亮度排序
    vals = roi_bright[mask]
    order = np.argsort(vals)[::-1]
    print("前 20 个最亮缺口像素（输出坐标 x,y | d | bright | alpha）:")
    for k in order[:20]:
        ly, lx = ys2[k], xs2[k]
        gx, gy = zx0 + lx, zy0 + ly
        print(f"  ({gx},{gy}) d={roi_d[ly,lx]:5.1f} bright={roi_bright[ly,lx]:6.1f} alpha={roi_a[ly,lx]}")
