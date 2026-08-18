#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 idle_breath 输出若干帧的【刀区】打印成字符画，看用户实际看到的刀轮廓。"""
import os, numpy as np
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath"
files = sorted([f for f in os.listdir(OUT) if f.startswith("frame_")])
print(f"帧数 {len(files)}")

def ascii_sword(fname, x0=85, x1=160, y0=70, y1=200, step=3):
    im=np.array(Image.open(os.path.join(OUT,fname)).convert("RGBA"))
    a=im[:,:,3]
    rows=[]
    for y in range(y0,y1,step):
        line=""
        for x in range(x0,x1,step):
            line+= "#" if a[y,x]>10 else "."
        rows.append(line)
    return rows

X0,X1,Y0,Y1=85,160,70,200
for fi in [0,30,60,90,120]:
    if fi>=len(files): continue
    print(f"\n=== {files[fi]} (x[{X0},{X1}] y0=70 step=3) ===")
    for r in ascii_sword(files[fi], X0, X1, Y0, Y1):
        print(r)
