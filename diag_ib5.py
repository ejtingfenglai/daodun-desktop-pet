#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""逐帧扫描 idle_breath 输出：找刀区内部的透明洞（瞬态/稳态），定位位置与面积。"""
import os, cv2, numpy as np
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath"
files = sorted([f for f in os.listdir(OUT) if f.startswith("frame_")])

# 全局主体 bbox
minx,miny,maxx,maxy=10**9,10**9,-1,-1
for f in files:
    im=np.array(Image.open(os.path.join(OUT,f)).convert("RGBA"))
    a=im[:,:,3]; ys,xs=np.where(a>10)
    if len(xs):
        minx=min(minx,xs.min()); maxx=max(maxx,xs.max())
        miny=min(miny,ys.min()); maxy=max(maxy,ys.max())
print(f"全局主体bbox x[{minx},{maxx}] y[{miny},{maxy}]  画布300x200")

# 刀在哪一侧？看不透明像素的质心偏向
im0=np.array(Image.open(os.path.join(OUT,files[0])).convert("RGBA"))
a0=im0[:,:,3]
ys,xs=np.where(a0>10)
cx=xs.mean(); cy=ys.mean()
print(f"首帧质心 ({cx:.0f},{cy:.0f}) -> 刀在{'左' if cx<150 else '右'}侧")

hole_frames=[]
for f in files:
    im=np.array(Image.open(os.path.join(OUT,f)).convert("RGBA"))
    a=im[:,:,3]
    h,w=a.shape
    op=(a>10).astype(np.uint8)
    # 外连通透明
    inv=(op==0).astype(np.uint8)
    flood=inv.copy(); cv2.floodFill(flood,None,(0,0),1)
    outside=((inv==1)&(flood==1))
    holes=(op==0)&(~outside)
    if holes.sum()==0:
        continue
    # 只关心刀区（cx<150 左侧）
    if cx<150:
        mask=holes[:, :150]
    else:
        mask=holes[:, 150:]
    ys_,xs_=np.where(mask)
    if len(xs_)==0:
        # 可能洞在另一侧，检查整张
        ys_,xs_=np.where(holes)
    if len(xs_)==0:
        continue
    x0,x1=int(xs_.min()),int(xs_.max())
    y0,y1=int(ys_.min()),int(ys_.max())
    area=int(mask.sum())
    hole_frames.append((f,area,(x0,y0,x1,y1)))

print(f"\n含刀区内部透明洞的帧: {len(hole_frames)}/{len(files)}")
for f,area,bb in hole_frames[:20]:
    print(f"  {f}: 面积{area:5d}  bbox x[{bb[0]},{bb[2]}] y[{bb[1]},{bb[3]}]")
if len(hole_frames)>20:
    print(f"  ... 共 {len(hole_frames)} 帧")

# 稳态洞：出现在 >=20% 帧的相同位置
if hole_frames:
    acc=np.zeros((200,300),np.float32)
    for f,area,bb in hole_frames:
        im=np.array(Image.open(os.path.join(OUT,f)).convert("RGBA"))
        a=im[:,:,3]; op=(a>10).astype(np.uint8)
        inv=(op==0).astype(np.uint8); flood=inv.copy(); cv2.floodFill(flood,None,(0,0),1)
        holes=(op==0)&(~((inv==1)&(flood==1)))
        if cx<150: holes=holes[:, :150]
        acc += holes.astype(np.float32)
    acc/=len(hole_frames)
    steady=acc>=0.5
    print(f"\n稳态刀区洞（>=50%含洞帧）像素: {int(steady.sum())}")
    if steady.sum():
        ys_,xs_=np.where(steady)
        print(f"  稳态洞 bbox x[{xs_.min()},{xs_.max()}] y[{ys_.min()},{ys_.max()}]")
