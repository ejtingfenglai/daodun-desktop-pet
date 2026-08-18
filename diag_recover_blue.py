#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 recover 结果合成到蓝色背景，检查是否有脏边/光晕。"""
import os, glob
import numpy as np
import cv2
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\blade"

BLUE = np.array([135, 180, 235, 255], dtype=np.uint8)
BG = np.array([254, 254, 254], dtype=np.float32)

def compose(im_rgba):
    bg = np.full_like(im_rgba, BLUE)
    a = im_rgba[:, :, 3:] / 255.0
    comp = (im_rgba[:, :, :3] * a + bg[:, :, :3] * (1 - a)).astype(np.uint8)
    return comp

def recover(rgba, bg, t_key=30, t_loose=8, dilate=12):
    rgb = rgba[:, :, :3].astype(np.float32)
    d = np.sqrt(((rgb - bg) ** 2).sum(axis=2))
    hard = (d > t_key).astype(np.uint8)
    kernel3 = np.ones((3, 3), np.uint8)
    hard = cv2.morphologyEx(hard, cv2.MORPH_CLOSE, kernel3, iterations=1)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(hard, 8)
    if n > 1:
        largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        subject = (labels == largest).astype(np.uint8)
    else:
        subject = hard
    footprint = cv2.dilate(subject, np.ones((dilate, dilate), np.uint8), iterations=1)
    recover_mask = (footprint == 1) & (hard == 0) & (d > t_loose)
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
    labels = ["orig"]
    for dil in [12, 16]:
        rec = recover(im, BG, dilate=dil)
        tiles.append(compose(rec))
        labels.append(f"recover_d{dil}")
    n = len(tiles)
    h, w = tiles[0].shape[:2]
    sheet = np.full((h, w * n, 3), BLUE[:3], dtype=np.uint8)
    for k, t in enumerate(tiles):
        sheet[:, k * w:(k + 1) * w] = t
    out = os.path.join(DIAG, f"recover_blue_f{fi}.png")
    Image.fromarray(sheet).save(out)
    print(f"saved {out}")
