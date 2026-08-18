#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 idle_breath 中段帧的【刀区】轮廓打印成字符画，确认刀身是否有透明缺口。"""
import os, cv2, numpy as np

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"

cap=cv2.VideoCapture(SRC)
allf=[]
while True:
    r,fr=cap.read()
    if not r: break
    allf.append(fr)
cap.release()
fi=len(allf)//2
frame=allf[fi]
h,w=frame.shape[:2]
# 用顶部条带估计背景
margin=max(2,h//30)
top=frame[margin:margin*2, :].reshape(-1,3).astype(np.float32)
white=np.array([255,255,255],np.float32); black=np.array([0,0,0],np.float32)
dw=np.linalg.norm(top-white,axis=1); db=np.linalg.norm(top-black,axis=1)
nw=dw<db
bg=np.median(top[nw],axis=0) if nw.sum()>nw.size/2 else np.median(top[~nw],axis=0)
bg=bg.astype(np.float32)
print(f"背景 {tuple(bg.astype(int))}")

# 刀在左侧：扫描左半区域，找 alpha 轮廓
d=np.sqrt(((frame.astype(np.float32)-bg)**2).sum(axis=2))
alpha=(d>30)
# 打印左半区域字符画，分辨率每 10px 一格
y0,y1=80,h-60
x0,x1=0,int(w*0.45)
step=8
print(f"源帧 fi={fi}, 区域 x[{x0},{x1}] y[{y0},{y1}] step={step}px")
for y in range(y0,y1,step):
    line=""
    for x in range(x0,x1,step):
        if alpha[y,x]:
            line+="#"
        else:
            line+="."
    print(line)
