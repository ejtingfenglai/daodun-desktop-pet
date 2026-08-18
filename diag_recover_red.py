#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测试不同恢复参数，用红色背景检查是否还有缺口/阴影。"""
import os, glob
import numpy as np
import cv2
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\blade"

RED = np.array([255, 0, 0, 255], dtype=np.uint8)
BG = np.array([254, 254, 254], dtype=np.float32)
T_KEY = 30

def compose(im_rgba):
    bg = np.full_like(im_rgba, RED)
    a = im_rgba[:, :, 3:] / 255.0
    comp = (im_rgba[:, :, :3] * a + bg[:, :, :3] * (1 - a)).astype(np.uint8)
    return comp

def recover(rgba, bg, t_key=T_KEY, d_min=8, bright_min=210, dilate=8, area_min=100):
    rgb = rgba[:, :, :3].astype(np.float32)
    d = np.sqrt(((rgb - bg) ** 2).sum(axis=2))
    bright = rgb.mean(axis=2)
    hard = (d > t_key).astype(np.uint8)
    kernel3 = np.ones((3, 3), np.uint8)
    hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, kernel3, iterations=1)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(hard, 8)
    subject = np.zeros_like(hard)
    if n > 1:
        for i in range(1, n):
            if stats[i, cv2.CC_STAT_AREA] >= area_min:
                subject[labels == i] = 1
    if subject.sum() == 0:
        subject = hard
    footprint = cv2.dilate(subject, np.ones((dilate, dilate), np.uint8), iterations=1)
    recover_mask = (footprint == 1) & (hard == 0) & (d > d_min) & (bright > bright_min)
    alpha = (hard * 255).astype(np.uint8)
    alpha[recover_mask] = 255
    alpha = cv2.morphologyEx((alpha > 0).astype(np.uint8), cv2.MORPH_CLOSE, kernel3, iterations=1) * 255
    out = rgba.copy()
    out[:, :, 3] = alpha
    return out

files = sorted(glob.glob(os.path.join(OUT, "frame_*.png")))
for fi in [60, 80, 100]:
    im = np.array(Image.open(files[fi]).convert("RGBA"))
    tiles = [compose(im)]
    params_list = [
        (8, 210, 8, 100),   # current
        (5, 180, 12, 100),  # lower d, lower bright, larger dilate
        (5, 160, 16, 50),   # even more aggressive
        (3, 150, 20, 50),   # very aggressive
        (8, 160, 12, 100),  # medium
    ]
    for d_min, bright_min, dilate, area_min in params_list:
        rec = recover(im, BG, d_min=d_min, bright_min=bright_min, dilate=dilate, area_min=area_min)
        tiles.append(compose(rec))
    n = len(tiles)
    h, w = tiles[0].shape[:2]
    sheet = np.full((h, w * n, 3), RED[:3], dtype=np.uint8)
    for k, t in enumerate(tiles):
        sheet[:, k * w:(k + 1) * w] = t
    out = os.path.join(DIAG, f"recover_red_f{fi}.png")
    Image.fromarray(sheet).save(out)
    print(f"saved {out}")
