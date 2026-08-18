#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测试“主体 footprints + 颜色恢复”修复剑身缺口。"""
import os, glob
import numpy as np
import cv2
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\blade"
os.makedirs(DIAG, exist_ok=True)

BLUE = np.array([135, 180, 235, 255], dtype=np.uint8)
BG = np.array([254, 254, 254], dtype=np.float32)  # idle_breath 背景约 BGR(254,254,254)

def compose(im_rgba):
    bg = np.full_like(im_rgba, BLUE)
    a = im_rgba[:, :, 3:] / 255.0
    comp = (im_rgba[:, :, :3] * a + bg[:, :, :3] * (1 - a)).astype(np.uint8)
    return comp

def recover(rgba, bg, t_key=30, t_loose=8, dilate=12):
    rgb = rgba[:, :, :3].astype(np.float32)
    d = np.sqrt(((rgb - bg) ** 2).sum(axis=2))
    # 1) 硬色键
    hard = (d > t_key).astype(np.uint8)
    # 2) 3x3 闭运算
    kernel3 = np.ones((3, 3), np.uint8)
    hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, kernel3, iterations=1)
    # 3) 最大连通块 = 主体，膨胀得到 footprints
    n, labels, stats, _ = cv2.connectedComponentsWithStats(hard, 8)
    if n > 1:
        largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        subject = (labels == largest).astype(np.uint8)
    else:
        subject = hard
    kernel_d = np.ones((dilate, dilate), np.uint8)
    footprint = cv2.dilate(subject, kernel_d, iterations=1)
    # 4) footprints 内、硬色键被删、但颜色并非纯背景的像素恢复为不透明
    recover_mask = (footprint == 1) & (hard == 0) & (d > t_loose)
    alpha = (hard * 255).astype(np.uint8)
    alpha[recover_mask] = 255
    # 5) 再闭运算 + 填封闭洞
    alpha = cv2.morphologyEx((alpha > 0).astype(np.uint8), cv2.MORPH_CLOSE, kernel3, iterations=1) * 255
    out = rgba.copy()
    out[:, :, 3] = alpha
    return out, recover_mask

files = sorted(glob.glob(os.path.join(OUT, "frame_*.png")))
for fi in [60, 80, 100]:
    if fi >= len(files):
        continue
    im = np.array(Image.open(files[fi]).convert("RGBA"))
    tiles = [compose(im)]
    labels = ["orig"]
    for dil in [8, 12, 16, 20]:
        rec, mask = recover(im, BG, dilate=dil)
        tiles.append(compose(rec))
        labels.append(f"recover_d{dil}")
    n = len(tiles)
    h, w = tiles[0].shape[:2]
    sheet = np.full((h, w * n, 3), BLUE[:3], dtype=np.uint8)
    for k, t in enumerate(tiles):
        sheet[:, k * w:(k + 1) * w] = t
    out = os.path.join(DIAG, f"recover_test_f{fi}.png")
    Image.fromarray(sheet).save(out)
    print(f"saved {out}")
