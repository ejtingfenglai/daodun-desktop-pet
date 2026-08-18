#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""逐帧在 idle_breath 源视频里找【刀(最左部件)上出现的近背景像素】，判断是否稳定形成透明块。"""
import os, cv2, numpy as np

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"

cap=cv2.VideoCapture(SRC)
allf=[]
while True:
    r,fr=cap.read()
    if not r: break
    allf.append(fr)
cap.release()
n=len(allf)
box=(0, allf[0].shape[0]-1, 0, allf[0].shape[1]-1)  # 无letterbox
t,b,l,r=box
def bg_top(frame):
    margin=max(2,frame.shape[0]//30)
    top=frame[:margin,:].reshape(-1,3).astype(np.float32)
    white=np.array([255,255,255],np.float32); black=np.array([0,0,0],np.float32)
    dw=np.linalg.norm(top-white,axis=1); db=np.linalg.norm(top-black,axis=1)
    nw=dw<db
    return np.median(top[nw],axis=0) if nw.sum()>nw.size/2 else np.median(top[~nw],axis=0)
bgs=[bg_top(f[t:b+1,l:r+1]) for f in allf]
bg=np.median(np.array(bgs),axis=0).astype(np.float32)
print(f"背景 {tuple(bg.astype(int))} 帧数 {n}")

T_KEY=30
report=[]
for fi in range(n):
    c=allf[fi][t:b+1,l:r+1]
    d=np.sqrt(((c.astype(np.float32)-bg)**2).sum(axis=2))
    alpha=(d>T_KEY).astype(np.uint8)
    nlab,labels,stats,_=cv2.connectedComponentsWithStats(alpha,8)
    if nlab<2:
        continue
    areas=stats[1:,cv2.CC_STAT_AREA]
    body=1+int(areas.argmax())
    bx=stats[body,cv2.CC_STAT_LEFT]
    # 最左的大部件=刀
    best=-1;bestx=10**9
    for i in range(1,nlab):
        if i==body: continue
        if stats[i,cv2.CC_STAT_AREA]<400: continue
        x=stats[i,cv2.CC_STAT_LEFT]
        if x<bestx:
            bestx=x; best=i
    if best<0:
        continue
    sword=labels==best
    # 膨胀 2px，含刀边缘
    k=np.ones((5,5),np.uint8)
    sd=cv2.dilate(sword.astype(np.uint8),k,iterations=1)
    # 刀上的近背景像素（d<30 且落在刀膨胀区内，且原本不透明）
    cand=(d<T_KEY)&(sd>0)&(alpha==0)
    cnt=int(cand.sum())
    if cnt>0:
        ys,xs=np.where(cand)
        report.append((fi,cnt,(int(xs.min()),int(ys.min()),int(xs.max()),int(ys.max()))))

print(f"\n含「刀上近背景像素」的帧: {len(report)}/{n}")
from collections import Counter
# 稳定区域：看各帧 bbox 的分布
if report:
    for fi,cnt,bb in report[:30]:
        print(f"  帧{fi}: {cnt}px bbox x[{bb[0]},{bb[2]}] y[{bb[1]},{bb[3]}]")
    # 这些像素相对主体的位置（是否偏左=刀）
    xs=[bb[0] for _,_,bb in report]
    print(f"  所有含刀帧的近背景像素 x_min 范围: {min(xs)}~{max(xs)} (主体左侧 x={bx})")
