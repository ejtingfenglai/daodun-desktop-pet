#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""对 idle_breath 跑 detect_watermark，看掩码是否压到刀/主体上。"""
import os, sys, numpy as np, cv2
sys.path.insert(0, r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\pet_project")
import remove_bg as rb

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"

cap=cv2.VideoCapture(SRC)
allf=[]
while True:
    r,fr=cap.read()
    if not r: break
    allf.append(fr)
cap.release()
n=len(allf)
box=rb.compute_crop_box(allf[0])
bg=rb.detect_background_global(allf, box)
print(f"背景 {tuple(bg.astype(int))} box {box}")

# 只用稳定段（避免首尾）
a=rb.analyze_video(SRC, "chroma")
print("analyze trim:", a["trim"], "scale", round(a["scale"],4))

wm=a["wm_mask"]
if wm is None:
    print("水印掩码: None（未检测到）")
else:
    print(f"水印掩码像素: {int(wm.sum())}")
    ys,xs=np.where(wm)
    print(f"  掩码 bbox x[{xs.min()},{xs.max()}] y[{ys.min()},{ys.max()}]  (面板尺寸 {wm.shape[1]}x{wm.shape[0]})")
    # 掩码相对主体的位置：在裁剪后面的板上找主体
    c0=rb.crop_with_box(allf[0], box)
    d=np.sqrt(((c0.astype(np.float32)-bg)**2).sum(axis=2))
    alpha=(d>30).astype(np.uint8)
    nlab,labels,stats,_=cv2.connectedComponentsWithStats(alpha,8)
    areas=stats[1:,cv2.CC_STAT_AREA]; body=1+int(areas.argmax())
    bx=stats[body,cv2.CC_STAT_LEFT]; by=stats[body,cv2.CC_STAT_TOP]
    bw=stats[body,cv2.CC_STAT_WIDTH]; bh=stats[body,cv2.CC_STAT_HEIGHT]
    print(f"  主体bbox x[{bx},{bx+bw}] y[{by},{by+bh}]")
    # 掩码是否与主体相交
    mask_in_body=(wm[by:by+bh+1, bx:bx+bw+1]).sum() if (by+bh<wm.shape[0] and bx+bw<wm.shape[1]) else -1
    print(f"  掩码落在主体bbox内的像素: {int(mask_in_body) if mask_in_body>=0 else '越界'}")
    # 掩码在左侧（刀侧）比例
    left_mask=(xs < c0.shape[1]//2).sum()
    print(f"  掩码在左半(刀侧)比例: {left_mask/len(xs)*100:.1f}%")
