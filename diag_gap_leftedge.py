#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""检查 idle_breath frame 80 剑身左侧边缘的透明像素。"""
import numpy as np
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath\frame_00080.png"
BG = np.array([254, 254, 254], dtype=np.float32)

im = np.array(Image.open(OUT).convert("RGBA"))
rgb = im[:, :, :3].astype(np.float32)
a = im[:, :, 3]
d = np.sqrt(((rgb - BG) ** 2).sum(axis=2))
bright = rgb.mean(axis=2)

# 左侧边缘 ROI
zx0, zy0, zx1, zy1 = 170, 100, 200, 230
roi_a = a[zy0:zy1, zx0:zx1]
roi_d = d[zy0:zy1, zx0:zx1]
roi_bright = bright[zy0:zy1, zx0:zx1]

ys, xs = np.where(roi_a == 0)
print(f"左侧 ROI 内 alpha=0 像素总数: {len(xs)}")
bright_trans = (roi_a == 0) & (roi_bright > 100)
ys2, xs2 = np.where(bright_trans)
print(f"其中 bright>100 的透明像素数: {len(xs2)}")
if len(xs2) > 0:
    vals = roi_bright[bright_trans]
    order = np.argsort(vals)[::-1]
    print("最亮透明像素（输出坐标 x,y | d | bright）：")
    for k in order[:20]:
        ly, lx = ys2[k], xs2[k]
        gx, gy = zx0 + lx, zy0 + ly
        print(f"  ({gx},{gy}) d={roi_d[ly,lx]:5.1f} bright={roi_bright[ly,lx]:6.1f}")
else:
    print("左侧边缘无明亮透明像素（ bright<=100 的可能是暗沟或背景）")
