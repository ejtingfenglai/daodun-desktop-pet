#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""检查源视频帧中，被 chroma_key 抠掉但位于剑身内部的像素的真实颜色。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cv2
import numpy as np
from scipy.signal import convolve2d
import remove_bg as rb

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)

vc = cv2.VideoCapture(SRC)
for fi in [80]:
    vc.set(cv2.CAP_PROP_POS_FRAMES, fi)
    ok, frame = vc.read()
    if not ok:
        continue
    rgba = rb.chroma_key(frame, BG)
    a = rgba[:, :, 3]
    # 剑身区域
    sx0, sy0, sx1, sy1 = 350, 60, 520, 360
    roi_a = a[sy0:sy1, sx0:sx1]
    roi_bgr = frame[sy0:sy1, sx0:sx1]
    roi_rgb = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2RGB).astype(np.float32)
    roi_d = np.sqrt(((roi_bgr.astype(np.float32) - BG) ** 2).sum(axis=2))
    roi_bright = roi_rgb.mean(axis=2)
    # 被不透明像素包围的透明像素（缺口）
    opaque = (roi_a > 0).astype(np.float32)
    density = convolve2d(opaque, np.ones((7, 7)), mode='same', boundary='fill') / 49
    mask = (roi_a == 0) & (density > 0.5)
    ys, xs = np.where(mask)
    print(f"frame {fi}: 剑身区域内 7x7 密度>0.5 的透明缺口像素={len(xs)}")
    # 按亮度排序
    vals = roi_bright[mask]
    order = np.argsort(vals)[::-1]
    print("前 30 个最亮缺口像素（源坐标 x,y | BGR | d | bright）：")
    for k in order[:30]:
        ly, lx = ys[k], xs[k]
        gx, gy = sx0 + lx, sy0 + ly
        print(f"  ({gx},{gy}) BGR={roi_bgr[ly,lx]} d={roi_d[ly,lx]:5.1f} bright={roi_bright[ly,lx]:6.1f}")
vc.release()
