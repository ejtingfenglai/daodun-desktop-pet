#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""在源视频帧上直接跑 chroma_key，看剑身哪些像素被抠掉。"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cv2
import numpy as np
from PIL import Image
import remove_bg as rb

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
BG = np.array([254, 254, 254], dtype=np.float32)

vc = cv2.VideoCapture(SRC)
for fi in [60, 80, 100]:
    vc.set(cv2.CAP_PROP_POS_FRAMES, fi)
    ok, frame = vc.read()
    if not ok:
        continue
    rgba = rb.chroma_key(frame, BG)
    # 源视频剑身区域（大致）
    sx0, sy0, sx1, sy1 = 350, 60, 520, 360
    crop_rgb = rgba[sy0:sy1, sx0:sx1, :3]
    crop_a = rgba[sy0:sy1, sx0:sx1, 3]
    # 统计透明像素
    ys, xs = np.where(crop_a == 0)
    print(f"\nframe {fi}: 源剑身区域 {sx0}-{sx1},{sy0}-{sy1} 内 alpha=0 像素={len(xs)}")
    # 显示放大 alpha
    alpha_vis = (crop_a / 255.0 * 255).astype(np.uint8)
    alpha_pil = Image.fromarray(alpha_vis).resize(((sx1-sx0)*4, (sy1-sy0)*4), Image.NEAREST)
    alpha_pil.save(f"C:/Users/Thinkpad/WorkBuddy/2026-08-13-12-44-37/_diagnose/blade/source_alpha_f{fi}.png")
    print(f"  saved source_alpha_f{fi}.png")
vc.release()
