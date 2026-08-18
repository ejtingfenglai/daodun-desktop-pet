#!/usr/bin/env python
# -*- coding: utf-8 -*-
import os, cv2, numpy as np
SRC_DIR = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\v24"
T_KEY=30
def crop_box(frame):
    h,w=frame.shape[:2]
    c=np.array([frame[5,5],frame[5,w-5],frame[h-5,5],frame[h-5,w-5]],np.float32)
    cen=frame[h//3:2*h//3,w//3:2*w//3]
    if np.mean(c)>=60 or np.mean(cen)<=120: return (0,h-1,0,w-1)
    nb=np.all(frame<50,axis=2); rr=nb.mean(1); cr=nb.mean(0)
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
def comp(c,a):
    o=np.zeros((c.shape[0],c.shape[1],3),np.uint8); o[:]=(255,0,255); o[a>0]=c[a>0]; return o

# idle_breath: 看中段的几帧，找刀洞
fr=load(os.path.join(SRC_DIR,"呼吸（默认状态）.mp4")); box=crop_box(fr[0]); t,b,l,r=box
bg=detect_bg(fr[0][t:b+1,l:r+1]); ph=b-t+1; pw=r-l+1
idxs=[len(fr)//2, len(fr)//2+5, len(fr)//2-5]
for k,i in enumerate(idxs):
    cc=fr[i][t:b+1,l:r+1]
    dd=np.sqrt(((cc.astype(np.float32)-bg)**2).sum(2))
    aa=(dd>T_KEY).astype(np.uint8)
    o=comp(cc,aa)
    # 高亮"被包围的透明岛"
    mask=(aa==0).astype(np.uint8); fl=mask.copy()
    cv2.floodFill(fl,None,(0,0),1); enc=(mask==1)&(fl==0)
    o[enc]= (0,255,255)
    cv2.imwrite(os.path.join(DIAG,f"idle_view{k}.png"),o)
    print(f"idle frame {i}: enclosed holes px =", int(enc.sum()))

# happy2: 标注水印分量
fr=load(os.path.join(SRC_DIR,"开心摇动2.mp4")); box=crop_box(fr[0]); t,b,l,r=box
bg=detect_bg(fr[0][t:b+1,l:r+1]); ph=b-t+1; pw=r-l+1; n=len(fr)
fg=np.zeros((ph,pw),np.float32)
for f in fr:
    c=f[t:b+1,l:r+1]; d=np.sqrt(((c.astype(np.float32)-bg)**2).sum(2)); fg+=(d>40).astype(np.float32)
fg/=n
hi=(fg>0.6).astype(np.uint8)
nlab,_,stats,cent=cv2.connectedComponentsWithStats(hi,8)
vis=fr[0][t:b+1,l:r+1].copy()
print("happy2 fg>0.6 分量:")
for i in range(1,nlab):
    area=int(stats[i,cv2.CC_STAT_AREA]); cx=int(cent[i][0]); cy=int(cent[i][1])
    x=int(stats[i,0]); y=int(stats[i,1]); w=int(stats[i,2]); h=int(stats[i,3])
    if area<ph*pw*0.2:
        cv2.rectangle(vis,(x,y),(x+w,y+h),(0,0,255),3)
        print(f"  面积={area} bbox=({x},{y},{w},{h})")
cv2.imwrite(os.path.join(DIAG,"happy2_mark.png"),vis)

# walk 闪现：frame0/1 raw + alpha
fr=load(os.path.join(SRC_DIR,"向左走路.mp4")); box=crop_box(fr[0]); t,b,l,r=box
bg=detect_bg(fr[0][t:b+1,l:r+1])
for i in (0,1,2):
    c=fr[i][t:b+1,l:r+1]; d=np.sqrt(((c.astype(np.float32)-bg)**2).sum(2)); a=(d>T_KEY).astype(np.uint8)
    o=comp(c,a); cv2.imwrite(os.path.join(DIAG,f"walk_view{i}.png"),o)
print("walk 已保存 frame0/1/2 视图")
print("DONE")
