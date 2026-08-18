#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""放大 idle_breath 与 idle 的刀部，叠加标记透明像素，对比看差异。"""
import os, cv2, numpy as np
from PIL import Image

DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\ib"

# 刀区估计：主体bbox左侧一窄条
def subject_bbox(out_dir):
    files=sorted([f for f in os.listdir(out_dir) if f.startswith("frame_")])
    minx,miny,maxx,maxy=10**9,10**9,-1,-1
    for f in files:
        im=np.array(Image.open(os.path.join(out_dir,f)).convert("RGBA"))
        a=im[:,:,3]
        ys,xs=np.where(a>10)
        if len(xs):
            minx=min(minx,xs.min()); maxx=max(maxx,xs.max())
            miny=min(miny,ys.min()); maxy=max(maxy,ys.max())
    return minx,miny,maxx,maxy

def tile_sword(out_dir, name, sx0, sx1, sy0, sy1, frames=16):
    files=sorted([f for f in os.listdir(out_dir) if f.startswith("frame_")])
    step=max(1,len(files)//frames)
    cells=[]
    for i in range(0,len(files),step):
        f=files[i]
        im=np.array(Image.open(os.path.join(out_dir,f)).convert("RGBA"))
        vis=im[sy0:sy1, sx0:sx1].copy()
        a=vis[:,:,3]
        # 半透明/透明像素标红
        mask=(a<128)
        vis[mask]=np.array([0,0,255,255],np.uint8)
        # 放大 4x
        vis=np.repeat(np.repeat(vis,4,axis=0),4,axis=1)
        h,w=vis.shape[:2]
        # 加 1px 黑边
        cells.append(cv2.copyMakeBorder(vis,1,1,1,1,cv2.BORDER_CONSTANT,value=(0,0,0)))
    cols=4
    rows=(len(cells)+cols-1)//cols
    H=max(c.shape[0] for c in cells); W=max(c.shape[1] for c in cells)
    grid=np.zeros((rows*H, cols*W, 4), np.uint8)
    for i,c in enumerate(cells):
        r=i//cols; col=i%cols
        grid[r*H:r*H+c.shape[0], col*W:col*W+c.shape[1]]=c
    cv2.imwrite(os.path.join(DIAG,f"sword_{name}.png"), cv2.cvtColor(grid, cv2.COLOR_RGBA2BGR))
    print(f"写出 sword_{name}.png 帧数={len(cells)}")

# idle_breath
out_ib=r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath"
minx,miny,maxx,maxy=subject_bbox(out_ib)
print(f"idle_breath bbox x[{minx},{maxx}] y[{miny},{maxy}]")
sx0=max(0,minx-5); sx1=min(300,minx+60)  # 左侧刀区
sy0=max(0,miny-5); sy1=min(200,maxy-20)
tile_sword(out_ib, "idle_breath", sx0, sx1, sy0, sy1)

# idle
out_i=r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle"
minx,miny,maxx,maxy=subject_bbox(out_i)
print(f"idle bbox x[{minx},{maxx}] y[{miny},{maxy}]")
sx0=max(0,minx-5); sx1=min(300,minx+60)
sy0=max(0,miny-5); sy1=min(200,maxy-20)
tile_sword(out_i, "idle", sx0, sx1, sy0, sy1)
