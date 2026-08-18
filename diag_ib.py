#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""诊断 idle_breath 刀身透明块（只看主体内部的透明洞），并回溯源视频颜色。"""
import os, cv2, numpy as np
from PIL import Image

OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\idle_breath"
SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\ib"
os.makedirs(DIAG, exist_ok=True)

files = sorted([f for f in os.listdir(OUT) if f.startswith("frame_")])
print(f"输出帧数: {len(files)}")

# 逐帧：主体内部透明洞 = 透明像素 且 通过 floodfill 不连到画布外
frame_holes = []
for f in files:
    im = np.array(Image.open(os.path.join(OUT, f)).convert("RGBA"))
    a = im[:, :, 3]
    h, w = a.shape
    bin_a = (a > 10).astype(np.uint8)
    # floodfill 从 (0,0) 淹掉"不透明=0"区域，得到外连通的透明
    inv = (bin_a == 0).astype(np.uint8)
    flood = inv.copy()
    cv2.floodFill(flood, None, (0, 0), 1)
    outside = (inv == 1) & (flood == 1)
    holes = (bin_a == 0) & (~outside)  # 透明且被主体包围
    frame_holes.append(holes)

# 稳态洞：>=50% 帧都出现的内部透明像素
acc = np.zeros(frame_holes[0].shape, np.float32)
for t in frame_holes:
    acc += t.astype(np.float32)
acc /= len(frame_holes)
steady = acc >= 0.5
print(f"稳态内部透明洞像素数: {int(steady.sum())}")

# 在首帧上标红并保存
im0 = np.array(Image.open(os.path.join(OUT, files[0])).convert("RGBA"))
vis = im0[:, :, :3].copy()
# 透明处先填黑，便于看洞
a0 = im0[:, :, 3]
vis[a0 < 10] = (0, 0, 0)
ys, xs = np.where(steady)
if len(ys):
    y0, y1 = ys.min(), ys.max()
    x0, x1 = xs.min(), xs.max()
    cv2.rectangle(vis, (x0, y0), (x1, y1), (0, 0, 255), 1)
    print(f"稳态洞包围盒: x[{x0},{x1}] y[{y0},{y1}]")
# 把洞本身标红
vis[steady] = (0, 0, 255)
cv2.imwrite(os.path.join(DIAG, "ib_steady_holes.png"), vis)
print("写出 ib_steady_holes.png")

# 回溯源视频：用同样的方式在源帧上跑色键，看刀那块是不是本来就近背景
cap = cv2.VideoCapture(SRC)
allf = []
while True:
    r, fr = cap.read()
    if not r:
        break
    allf.append(fr)
cap.release()
print(f"源帧: {len(allf)}")

# 复刻 compute_crop_box
def compute_crop_box(frame, max_ratio=0.25, black_thresh=50, black_ratio=0.90,
                     center_dark_thresh=120, corner_dark_thresh=60):
    h, w = frame.shape[:2]
    corners = np.array([frame[5,5], frame[5,w-5], frame[h-5,5], frame[h-5,w-5]], np.float32)
    center = frame[h//3:2*h//3, w//3:2*w//3]
    if np.mean(corners) >= corner_dark_thresh or np.mean(center) <= center_dark_thresh:
        return (0, h-1, 0, w-1)
    near_black = np.all(frame < black_thresh, axis=2)
    row_ratio = near_black.mean(axis=1); col_ratio = near_black.mean(axis=0)
    mt=int(h*max_ratio); mb=int(h*max_ratio); ml=int(w*max_ratio); mr=int(w*max_ratio)
    top=0
    while top<mt and row_ratio[top]>black_ratio: top+=1
    bottom=h-1
    while bottom>=h-mb and row_ratio[bottom]>black_ratio: bottom-=1
    left=0
    while left<ml and col_ratio[left]>black_ratio: left+=1
    right=w-1
    while right>=w-mr and col_ratio[right]>black_ratio: right-=1
    pad=max(2,min(h,w)//60)
    top=min(top+pad,h-1); bottom=max(bottom-pad,top)
    left=min(left+pad,w-1); right=max(right-pad,left)
    return (top,bottom,left,right)

box = compute_crop_box(allf[0])
t,b,l,r = box
print(f"裁剪框: {box}")

# 全局背景
def bg_top(frame):
    margin = max(2, frame.shape[0]//30)
    top = frame[:margin, :].reshape(-1,3).astype(np.float32)
    white=np.array([255,255,255],np.float32); black=np.array([0,0,0],np.float32)
    dw=np.linalg.norm(top-white,axis=1); db=np.linalg.norm(top-black,axis=1)
    nw=dw<db
    return np.median(top[nw],axis=0) if nw.sum()>nw.size/2 else np.median(top[~nw],axis=0)
bgs=[bg_top(f[t:b+1,l:r+1]) for f in allf]
bg=np.median(np.array(bgs),axis=0).astype(np.float32)
print(f"背景(BGR)={tuple(bg.astype(int))}")

# 在 6 个采样帧上找刀区域（右侧）的透明洞，并打印颜色
T_KEY=30
idxs = [int(len(allf)*p) for p in (0.1,0.3,0.5,0.7,0.9)]
for fi in idxs:
    c = allf[fi][t:b+1, l:r+1]
    d = np.sqrt(((c.astype(np.float32)-bg)**2).sum(axis=2))
    alpha = (d>30).astype(np.uint8)
    # 内部洞
    inv=(alpha==0).astype(np.uint8)
    flood=inv.copy(); cv2.floodFill(flood,None,(0,0),1)
    holes=(alpha==0)&(~((inv==1)&(flood==1)))
    ys,xs=np.where(holes)
    # 只看右半（刀）
    right_half = xs > c.shape[1]//2
    ys=ys[right_half]; xs=xs[right_half]
    if len(xs):
        # 取这些洞像素的平均颜色（源 BGR）和到背景距离
        cols=c[ys,xs].astype(np.float32)
        dmean=np.sqrt(((cols-bg)**2).sum(axis=1)).mean()
        print(f"帧{fi}: 右半内部洞 {len(xs)} 个, 平均距背景 {dmean:.1f}, 平均BGR={cols.mean(axis=0).astype(int)}")
    else:
        print(f"帧{fi}: 右半无内部洞")
