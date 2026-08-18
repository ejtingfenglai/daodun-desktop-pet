#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v24 诊断 v3：精确渲染问题帧，定位 idle_breath 刀洞 / happy2 水印 / walk 闪现。"""
import os
import cv2, numpy as np

SRC_DIR = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\v24"
os.makedirs(DIAG, exist_ok=True)
T_KEY = 30

def crop_box(frame):
    h, w = frame.shape[:2]
    corners = np.array([frame[5,5], frame[5,w-5], frame[h-5,5], frame[h-5,w-5]], np.float32)
    center = frame[h//3:2*h//3, w//3:2*w//3]
    if np.mean(corners) >= 60 or np.mean(center) <= 120:
        return (0, h-1, 0, w-1)
    nb = np.all(frame < 50, axis=2)
    rr = nb.mean(axis=1); cr = nb.mean(axis=0)
    top=0
    while top < h*0.25 and rr[top] > 0.90: top+=1
    bottom=h-1
    while bottom >= h*0.75 and rr[bottom] > 0.90: bottom-=1
    left=0
    while left < w*0.25 and cr[left] > 0.90: left+=1
    right=w-1
    while right >= w*0.75 and cr[right] > 0.90: right-=1
    return (top, bottom, left, right)

def detect_bg(frame):
    h, w = frame.shape[:2]
    m = max(2, h//30)
    top = frame[:m, :].reshape(-1,3).astype(np.float32)
    white = np.array([255,255,255], np.float32); black = np.array([0,0,0], np.float32)
    dw = np.linalg.norm(top-white, axis=1); db = np.linalg.norm(top-black, axis=1)
    nw = dw < db
    return top[nw].mean(axis=0).astype(np.float32) if nw.sum()>nw.size//2 else top[~nw].mean(axis=0).astype(np.float32)

def load(path):
    cap = cv2.VideoCapture(path); frames=[]
    while True:
        r,f = cap.read()
        if not r: break
        frames.append(f)
    cap.release(); return frames

def alpha_of(frame, box, bg):
    t,b,l,r = box
    c = frame[t:b+1, l:r+1]
    d = np.sqrt(((c.astype(np.float32)-bg)**2).sum(axis=2))
    return (c, (d>T_KEY).astype(np.uint8))

def composite_magenta(c, a):
    out = np.zeros((c.shape[0],c.shape[1],3),np.uint8)
    out[:]=(255,0,255)
    out[a>0]=c[a>0]
    return out

# ---------- idle_breath：凸包内真洞 ----------
def diag_idle():
    frames = load(os.path.join(SRC_DIR,"呼吸（默认状态）.mp4"))
    box=crop_box(frames[0]); t,b,l,r=box
    bg=detect_bg(frames[0][t:b+1,l:r+1]); ph=b-t+1; pw=r-l+1
    hull_holes=np.zeros((ph,pw),np.uint8)
    # 看中间帧
    mid=frames[len(frames)//2]
    c,a=alpha_of(mid,box,bg)
    op=(a>0).astype(np.uint8)
    # 凸包
    pts=np.column_stack(np.where(op>0))[:,::-1].astype(np.int32)
    if len(pts)>10:
        hull=cv2.convexHull(pts)
        mask=np.zeros((ph,pw),np.uint8)
        cv2.fillPoly(mask,[hull],1)
        holes=((mask==1)&(op==0)).astype(np.uint8)
        hull_holes|=holes
    vis=composite_magenta(c,a)
    vis[hull_holes==1]=(0,255,255)
    cv2.imwrite(os.path.join(DIAG,"idle_breath_hull.png"),vis)
    print("idle_breath 凸包内真洞像素:",int(hull_holes.sum()))
    if hull_holes.sum()>0:
        ys,xs=np.where(hull_holes==1)
        # 报告最大的连通块
        n,_,stats,_=cv2.connectedComponentsWithStats(hull_holes,8)
        areas=stats[1:,cv2.CC_STAT_AREA]
        if len(areas):
            li=1+areas.argmax()
            x=stats[li,0];y=stats[li,1];w=stats[li,2];h=stats[li,3]
            print(f"  最大洞 bbox=({x},{y},{w},{h}) 面积={int(areas.max())}")
            # 该区域原图颜色
            region=c[y:y+h, x:x+w].reshape(-1,3).astype(np.float32)
            d=np.sqrt(((region-bg)**2).sum(axis=1))
            print(f"  该区域距背景 d: min={d.min():.1f} med={np.median(d):.1f} max={d.max():.1f}")
    # 全帧序列里，刀所在区域(右侧)洞分布
    return

# ---------- happy2：全角水印（含左上）----------
def diag_happy():
    frames=load(os.path.join(SRC_DIR,"开心摇动2.mp4"))
    box=crop_box(frames[0]); t,b,l,r=box
    bg=detect_bg(frames[0][t:b+1,l:r+1]); ph=b-t+1; pw=r-l+1; n=len(frames)
    fg=np.zeros((ph,pw),np.float32)
    for f in frames:
        c=f[t:b+1,l:r+1]
        d=np.sqrt(((c.astype(np.float32)-bg)**2).sum(axis=2))
        fg+=(d>40).astype(np.float32)
    fg/=n
    for th in (0.8,0.5):
        hi=(fg>th).astype(np.uint8)
        nlab,_,stats,centroids=cv2.connectedComponentsWithStats(hi,8)
        comps=[]
        for i in range(1,nlab):
            area=int(stats[i,cv2.CC_STAT_AREA]); cx=int(centroids[i][0]); cy=int(centroids[i][1])
            x=int(stats[i,0]);y=int(stats[i,1]);w=int(stats[i,2]);h=int(stats[i,3])
            comps.append((area,cx,cy,x,y,w,h))
        comps.sort(reverse=True)
        print(f"--- happy2 fg>{th} 前8分量 ---")
        for area,cx,cy,x,y,w,h in comps[:8]:
            pos="左上" if (cx<pw*0.4 and cy<ph*0.4) else ("右下" if (cx>pw*0.6 and cy>ph*0.6) else ("左下" if (cy>ph*0.6) else ("右上" if cy<ph*0.4 else "中")))
            print(f"  面积={area} 中心=({cx},{cy}) bbox=({x},{y},{w},{h}) 位置={pos}")
    # 可视化：第一帧 + 标注 fg>0.5 所有分量
    hi=(fg>0.5).astype(np.uint8)
    nlab,_,stats,centroids=cv2.connectedComponentsWithStats(hi,8)
    vis=frames[0][t:b+1,l:r+1].copy()
    for i in range(1,nlab):
        area=int(stats[i,cv2.CC_STAT_AREA])
        if area<ph*pw*0.2:
            x=int(stats[i,0]);y=int(stats[i,1]);w=int(stats[i,2]);h=int(stats[i,3])
            cv2.rectangle(vis,(x,y),(x+w,y+h),(0,0,255),2)
    cv2.imwrite(os.path.join(DIAG,"happy2_allcomp.png"),vis)
    return

# ---------- walk：找闪现帧 ----------
def diag_walk():
    frames=load(os.path.join(SRC_DIR,"向左走路.mp4"))
    box=crop_box(frames[0]); t,b,l,r=box
    bg=detect_bg(frames[0][t:b+1,l:r+1]); ph=b-t+1; pw=r-l+1; n=len(frames)
    counts=[]
    for f in frames:
        c=f[t:b+1,l:r+1]
        d=np.sqrt(((c.astype(np.float32)-bg)**2).sum(axis=2))
        counts.append(int((d>T_KEY).sum()))
    med=np.median(counts)
    print("walk 帧数",n,"median",med)
    for i,c0 in enumerate(counts):
        if c0<0.7*med or c0>1.3*med:
            print(f"  帧{i} 计数={c0} (偏差 {(c0-med)/med*100:+.0f}%)")
    # 保存前4帧与对应alpha，肉眼比对
    for i in range(4):
        c,a=alpha_of(frames[i],box,bg)
        cv2.imwrite(os.path.join(DIAG,f"walk_f{i}_raw.png"),c)
        cv2.imwrite(os.path.join(DIAG,f"walk_f{i}_alpha.png"),(a*255).astype(np.uint8))
    return

if __name__=="__main__":
    print("=== idle ==="); diag_idle()
    print("=== happy ==="); diag_happy()
    print("=== walk ==="); diag_walk()
    print("DONE")
