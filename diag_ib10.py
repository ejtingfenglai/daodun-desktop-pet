#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""打印 idle_breath 水印检测中被标记的每个连通块，定位误判来源。"""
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
box=rb.compute_crop_box(allf[0])
bg=rb.detect_background_global(allf, box)
crop_frames=[rb.crop_with_box(f,box) for f in allf]
h,w=crop_frames[0].shape[:2]
n_sample=min(12,len(crop_frames))
idx=np.linspace(0,len(crop_frames)-1,n_sample).astype(int)
fg=np.zeros((h,w),np.float32)
for i in idx:
    c=crop_frames[i]
    d=np.sqrt(((c.astype(np.float32)-bg)**2).sum(axis=2))
    fg+=((d>3)&(d<80)).astype(np.float32)
fg/=n_sample
hi=(fg>=0.55).astype(np.uint8)
n,labels,stats,centroids=cv2.connectedComponentsWithStats(hi,8)
print(f"连通块总数(含背景): {n}  面板 {w}x{h}")
areas=stats[1:,cv2.CC_STAT_AREA]
largest=1+int(areas.argmax())
total=h*w
margin_x=int(w*0.12); margin_y=int(h*0.12)
for i in range(1,n):
    area=int(stats[i,cv2.CC_STAT_AREA])
    if area<30 or area>total*0.15: continue
    x=int(stats[i,cv2.CC_STAT_LEFT]); y=int(stats[i,cv2.CC_STAT_TOP])
    ww=int(stats[i,cv2.CC_STAT_WIDTH]); hh=int(stats[i,cv2.CC_STAT_HEIGHT])
    cx=int(centroids[i][0]); cy=int(centroids[i][1])
    near_border=(x<margin_x or x+ww>w-margin_x or y<margin_y or y+hh>h-margin_y)
    near_corner=(cx<w*0.20 and cy<h*0.20) or (cx>w*0.80 and cy<h*0.20) or (cx<w*0.20 and cy>h*0.80) or (cx>w*0.80 and cy>h*0.80)
    flag="WATERMARK" if (near_border or near_corner) else "-"
    tag="(最大=主体)" if i==largest else ""
    print(f"  #{i} area={area:5d} bbox x[{x},{x+ww}] y[{y},{y+hh}] cx,cy=({cx},{cy}) border={near_border} corner={near_corner} -> {flag} {tag}")
