#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""找出 idle_breath 输出中剑身 ROI 内的透明像素，并回查源视频该像素的 BGR/d/亮度。"""
import os
import numpy as np
import cv2
from PIL import Image

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath"
BG = np.array([254, 254, 254], dtype=np.float32)
T_KEY = 30

# 输出 600x400 中剑身 ROI（和 blade_zoom 一致）
ZX0, ZY0, ZX1, ZY1 = 185, 80, 245, 230

vc = cv2.VideoCapture(SRC)
for fi in [60, 80, 100]:
    # 读输出帧 alpha
    out_path = os.path.join(OUT, f"frame_{fi:05d}.png")
    out_im = np.array(Image.open(out_path).convert("RGBA"))
    alpha = out_im[:, :, 3]
    roi_alpha = alpha[ZY0:ZY1, ZX0:ZX1]
    # 找 ROI 内透明（alpha<10）且比较亮的像素
    roi_rgb = out_im[ZY0:ZY1, ZX0:ZX1, :3].astype(np.float32)
    bright = roi_rgb.mean(axis=2)
    candidates = (roi_alpha < 10) & (bright > 50)
    if not candidates.any():
        print(f"frame {fi}: ROI 内无透明像素")
        continue
    ys, xs = np.where(candidates)
    # 取最亮的一个
    idx = bright[candidates].argmax()
    ly, lx = ys[idx], xs[idx]
    gx, gy = ZX0 + lx, ZY0 + ly
    print(f"\nframe {fi}: 最亮透明像素在输出坐标 ({gx},{gy}), alpha={roi_alpha[ly,lx]}, bright={bright[ly,lx]:.1f}")

    # 回查源视频（idle_breath 无裁剪，坐标 1:1）
    vc.set(cv2.CAP_PROP_POS_FRAMES, fi)
    ok, src_frame = vc.read()
    if not ok:
        continue
    bgr = src_frame[gy, gx]
    d = float(np.sqrt(((bgr.astype(np.float32) - BG) ** 2).sum()))
    print(f"  源 BGR={bgr}, d={d:.1f}, bright={bgr.mean():.1f}")
vc.release()
