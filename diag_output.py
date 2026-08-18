#!/usr/bin/env python
# -*- coding: utf-8 -*-
import os
import numpy as np
from PIL import Image
OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\v24"

def comp(frames, bg=(255,0,255), cols=8):
    rows=(len(frames)+cols-1)//cols
    cell=128
    out=np.full((rows*cell, cols*cell, 3), bg, np.uint8)
    for i,fr in enumerate(frames):
        rgba=np.array(fr.convert('RGBA'))
        # downscale to fit cell preserving aspect (200x150 or 150x200)
        h,w=rgba.shape[:2]
        s=max(w,h); scale=cell/s
        nw=max(1,int(w*scale)); nh=max(1,int(h*scale))
        rgb=cv2.resize(rgba[:,:,:3],(nw,nh))
        a=cv2.resize(rgba[:,:,3],(nw,nh))
        rr=i//cols; cc=i%cols
        y=rr*cell+(cell-nh)//2; x=cc*cell+(cell-nw)//2
        patch=out[y:y+nh,x:x+nw]
        patch[a>0]=rgb[a>0]
    return out

import cv2
for action in ["idle_breath","happy2","walk_left","walk_right"]:
    d=os.path.join(OUT, action)
    if not os.path.isdir(d): continue
    files=sorted([f for f in os.listdir(d) if f.endswith('.png')])[:24]
    frames=[Image.open(os.path.join(d,f)) for f in files]
    img=comp(frames, cols=8)
    cv2.imwrite(os.path.join(DIAG,f"out_{action}.png"), cv2.cvtColor(img,cv2.COLOR_RGB2BGR))
    print(action, "frames", len(files))
print("DONE")
