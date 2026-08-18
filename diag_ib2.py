#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 idle_breath 输出帧合成洋红底、裁到主体，逐帧平铺成 montage 供肉眼看透明块。"""
import os, cv2, numpy as np
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\ib"
os.makedirs(DIAG, exist_ok=True)

files = sorted([f for f in os.listdir(OUT) if f.startswith("frame_")])
print(f"帧数 {len(files)}")

# 全局主体 bbox（所有帧不透明像素并集）用于统一裁剪
minx,miny,maxx,maxy=10**9,10**9,-1,-1
for f in files:
    im=np.array(Image.open(os.path.join(OUT,f)).convert("RGBA"))
    a=im[:,:,3]
    ys,xs=np.where(a>10)
    if len(xs):
        minx=min(minx,xs.min()); maxx=max(maxx,xs.max())
        miny=min(miny,ys.min()); maxy=max(maxy,ys.max())
print(f"全局主体bbox x[{minx},{maxx}] y[{miny},{maxy}]")

# 每帧合成洋红底
def on_magenta(im):
    a=im[:,:,3:4]/255.0
    mag=np.zeros((*im.shape[:2],3),np.uint8)
    mag[:]= (255,0,255)
    return (im[:,:,:3].astype(np.float32)*a + mag*(1-a)).astype(np.uint8)

# 取 12 帧拼 3x4
sel=files[::max(1,len(files)//12)][:12]
pad=4
cells=[]
for f in sel:
    im=np.array(Image.open(os.path.join(OUT,f)).convert("RGBA"))
    vis=on_magenta(im)
    # 裁主体
    cell=vis[miny:maxy+1, minx:maxx+1]
    # 加黑边
    cell=cv2.copyMakeBorder(cell,pad,pad,pad,pad,cv2.BORDER_CONSTANT,value=(0,0,0))
    cells.append(cell)

cols=3
rows=(len(cells)+cols-1)//cols
# 统一每格尺寸
H=max(c.shape[0] for c in cells); W=max(c.shape[1] for c in cells)
grid=np.zeros((rows*H, cols*W, 3),np.uint8)
for i,c in enumerate(cells):
    r=i//cols; col=i%cols
    grid[r*H:r*H+c.shape[0], col*W:col*W+c.shape[1]]=c
cv2.imwrite(os.path.join(DIAG,"ib_montage.png"), grid)
print("写出 ib_montage.png", grid.shape)

# 额外：把最后一帧单独放大，标出透明像素（白）轮廓
im=np.array(Image.open(os.path.join(OUT,files[60])).convert("RGBA"))
vis=on_magenta(im)
a=im[:,:,3]
trans=(a<10)
ys,xs=np.where(trans)
if len(xs):
    y0,y1=ys.min(),ys.max(); x0,x1=xs.min(),xs.max()
    print(f"末帧透明像素范围 x[{x0},{x1}] y[{y0},{y1}]")
