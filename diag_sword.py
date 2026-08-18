#!/usr/bin/env python
# -*- coding: utf-8 -*-
import os, cv2, numpy as np
SRC_DIR = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\v24"
T_KEY=30
def crop_box(f):
    h,w=f.shape[:2]
    c=np.array([f[5,5],f[5,w-5],f[h-5,5],f[h-5,w-5]],np.float32)
    cen=f[h//3:2*h//3,w//3:2*w//3]
    if np.mean(c)>=60 or np.mean(cen)<=120: return (0,h-1,0,w-1)
    nb=np.all(f<50,axis=2); rr=nb.mean(1); cr=nb.mean(0)
    t=0
    while t<h*0.25 and rr[t]>0.9: t+=1
    b=h-1
    while b>=h*0.75 and rr[b]>0.9: b-=1
    l=0
    while l<w*0.25 and cr[l]>0.9: l+=1
    r=w-1
    while r>=w*0.75 and cr[r]>0.9: r-=1
    return (t,b,l,r)
def detect_bg(f):
    h,w=f.shape[:2]; m=max(2,h//30)
    top=f[:m,:].reshape(-1,3).astype(np.float32)
    w_=np.array([255,255,255],np.float32); b_=np.array([0,0,0],np.float32)
    dw=np.linalg.norm(top-w_,axis=1); db=np.linalg.norm(top-b_,axis=1); nw=dw<db
    return top[nw].mean(0).astype(np.float32) if nw.sum()>nw.size//2 else top[~nw].mean(0).astype(np.float32)
def load(p):
    cap=cv2.VideoCapture(p); fr=[]
    while True:
        r,f=cap.read()
        if not r: break
        fr.append(f)
    cap.release(); return fr

def montage(frames, cols=8, cell=100, bg=(200,0,200)):
    rows=(len(frames)+cols-1)//cols
    m=np.full((rows*cell, cols*cell, 3), bg, np.uint8)
    for i,im in enumerate(frames):
        rr=i//cols; cc=i%cols
        s=max(im.shape[0],im.shape[1])
        scale=cell/s
        nw=max(1,int(im.shape[1]*scale)); nh=max(1,int(im.shape[0]*scale))
        r=cv2.resize(im,(nw,nh))
        y=rr*cell+(cell-nh)//2; x=cc*cell+(cell-nw)//2
        m[y:y+nh,x:x+nw]=r
    return m

# idle_breath 刀区域裁剪 (根据图像手动定 ROI)
fr=load(os.path.join(SRC_DIR,"呼吸（默认状态）.mp4")); box=crop_box(fr[0]); t,b,l,r=box
bg=detect_bg(fr[0][t:b+1,l:r+1])
rois=[]
for i,f in enumerate(fr[:32]):
    c=f[t:b+1,l:r+1]
    d=np.sqrt(((c.astype(np.float32)-bg)**2).sum(2))
    a=(d>T_KEY).astype(np.uint8)
    # 只取刀区域
    x1,y1,x2,y2 = 80,40,320,400  # 在裁剪后坐标系大致范围
    x1=max(0,x1); y1=max(0,y1); x2=min(c.shape[1],x2); y2=min(c.shape[0],y2)
    crop=c[y1:y2,x1:x2]
    aa=a[y1:y2,x1:x2]
    o=np.zeros_like(crop); o[:]=(255,0,255); o[aa>0]=crop[aa>0]
    # 高亮透明像素
    o[aa==0]=(0,255,255)
    rois.append(o)
cv2.imwrite(os.path.join(DIAG,"idle_sword_crop.png"), montage(rois, cols=8, cell=160))

# happy2 底部水印区域裁剪
fr=load(os.path.join(SRC_DIR,"开心摇动2.mp4")); box=crop_box(fr[0]); t,b,l,r=box
bg=detect_bg(fr[0][t:b+1,l:r+1]); ph=b-t+1; pw=r-l+1
rois=[]
for i,f in enumerate(fr[:32]):
    c=f[t:b+1,l:r+1]
    d=np.sqrt(((c.astype(np.float32)-bg)**2).sum(2))
    a=(d>T_KEY).astype(np.uint8)
    # 底部区域
    y1=int(ph*0.75); x1=0; x2=pw; y2=ph
    crop=c[y1:y2,x1:x2]; aa=a[y1:y2,x1:x2]
    o=np.zeros_like(crop); o[:]=(255,0,255); o[aa>0]=crop[aa>0]
    o[aa==0]=(0,255,255)
    rois.append(o)
cv2.imwrite(os.path.join(DIAG,"happy2_bottom_crop.png"), montage(rois, cols=8, cell=120))

print("DONE")
