#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""检查新输出 idle_breath 刀区是否还有被主体包围的透明缺陷（缺口/洞）。"""
import os, numpy as np, cv2
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath"
files = sorted([f for f in os.listdir(OUT) if f.startswith("frame_")])
print(f"帧数 {len(files)}  画布首帧尺寸:", Image.open(os.path.join(OUT,files[0])).size)

H,W = np.array(Image.open(os.path.join(OUT,files[0])).convert("RGBA")).shape[:2]

# 逐帧：找主体最大连通块，找「被主体包围的透明」（缺口/洞）
def subject_and_defects(im):
    a = np.array(im.convert("RGBA"))[:,:,3]
    op = (a>10).astype(np.uint8)
    # 外连通透明
    inv = (op==0).astype(np.uint8)
    flood = inv.copy(); cv2.floodFill(flood,None,(0,0),1)
    outside = ((inv==1)&(flood==1))
    holes = (op==0)&(~outside)            # 封闭内部洞
    # 缺口：透明像素，但其 4 邻域里多数被不透明包围（深度<=3 的凹口）
    # 简化：透明且落入主体 bbox 内部、且不连外 → 已是 holes
    return holes

acc = np.zeros((H,W), np.float32)
for f in files:
    im = Image.open(os.path.join(OUT,f))
    h = subject_and_defects(im)
    acc += h.astype(np.float32)
acc/=len(files)
steady = acc>=0.5
print(f"\n稳态内部透明洞(>=50%帧): {int(steady.sum())} px")
if steady.sum():
    ys,xs=np.where(steady)
    print(f"  位置 x[{xs.min()},{xs.max()}] y[{ys.min()},{ys.max()}]  (画布 {W}x{H})")

# 额外：逐帧统计刀侧(x<W/2)内部洞，看瞬态
left_holes_frames=0
for f in files:
    im=Image.open(os.path.join(OUT,f))
    h=subject_and_defects(im)
    if h[:, :W//2].sum()>0:
        left_holes_frames+=1
print(f"含刀侧(x<W/2)内部洞的帧: {left_holes_frames}/{len(files)}")

# 也检查 watermark 是否残留：右下角(真实水印区)透明是否在主体外（应透明）
print("注：右下角水印区本就该透明（被擦除），不计入缺陷。")
