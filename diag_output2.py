#!/usr/bin/env python
# -*- coding: utf-8 -*-
import os, cv2, numpy as np
from PIL import Image
OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\v24"

def comp(frames, bg=(255,0,255), cols=8):
    rows=(len(frames)+cols-1)//cols
    cell=128
    out=np.full((rows*cell, cols*cell, 3), bg, np.uint8)
    for i,fr in enumerate(frames):
        rgba=np.array(fr.convert('RGBA'))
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

# all actions
for action in ["sleep","random_action","drowsy","happy","slash","slash2","idle"]:
    d=os.path.join(OUT, action)
    if not os.path.isdir(d): continue
    files=sorted([f for f in os.listdir(d) if f.endswith('.png')])[:24]
    frames=[Image.open(os.path.join(d,f)) for f in files]
    img=comp(frames, cols=8)
    cv2.imwrite(os.path.join(DIAG,f"out_{action}.png"), cv2.cvtColor(img,cv2.COLOR_RGB2BGR))
    print(action, len(files))

# idle_breath sword zoom
ib=os.path.join(OUT,"idle_breath")
files=sorted([f for f in os.listdir(ib) if f.endswith('.png')])
rois=[]
for fn in files[:32]:
    fr=Image.open(os.path.join(ib,fn))
    rgba=np.array(fr.convert('RGBA'))
    # output is 300x200; sword roughly left side x=10-80, y=20-120
    x1,y1,x2,y2=5,10,95,140
    crop=rgba[y1:y2,x1:x2]
    o=np.zeros((crop.shape[0],crop.shape[1],3),np.uint8); o[:]=(255,0,255)
    o[crop[:,:,3]>0]=crop[crop[:,:,3]>0,:3]
    # mark transparent pixels as yellow for visibility
    o[(crop[:,:,3]==0)]=(0,255,255)
    rois.append(o)
cv2.imwrite(os.path.join(DIAG,"out_idle_breath_swordzoom.png"), comp([Image.fromarray(cv2.cvtColor(r,cv2.COLOR_BGR2RGB)) for r in rois], cols=8))
print("sword zoom done")
print("DONE")
