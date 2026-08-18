#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""定位 idle_breath 刀身透明块的根因：源视频里刀身上是否有近背景(d<30)区域，
并判断它是「内部封闭高光」还是「连通到外缘的缺口」，以及是否与水印掩码重叠。"""
import os, cv2, numpy as np

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\ib"
os.makedirs(DIAG, exist_ok=True)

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

cap = cv2.VideoCapture(SRC)
allf=[]
while True:
    r,fr=cap.read()
    if not r: break
    allf.append(fr)
cap.release()
print(f"源帧 {len(allf)}")
box=compute_crop_box(allf[0])
t,b,l,r=box
print(f"裁剪框 {box}")

def bg_top(frame):
    margin=max(2,frame.shape[0]//30)
    top=frame[:margin,:].reshape(-1,3).astype(np.float32)
    white=np.array([255,255,255],np.float32); black=np.array([0,0,0],np.float32)
    dw=np.linalg.norm(top-white,axis=1); db=np.linalg.norm(top-black,axis=1)
    nw=dw<db
    return np.median(top[nw],axis=0) if nw.sum()>nw.size/2 else np.median(top[~nw],axis=0)
bgs=[bg_top(f[t:b+1,l:r+1]) for f in allf]
bg=np.median(np.array(bgs),axis=0).astype(np.float32)
print(f"背景(BGR) {tuple(bg.astype(int))}")

# 取中间帧分析刀
fi=len(allf)//2
c=allf[fi][t:b+1,l:r+1]
d=np.sqrt(((c.astype(np.float32)-bg)**2).sum(axis=2))
alpha=(d>30).astype(np.uint8)
n,labels,stats,_=cv2.connectedComponentsWithStats(alpha,8)
# 主体（最大块）
areas=stats[1:,cv2.CC_STAT_AREA]
body_idx=1+int(areas.argmax())
bx=stats[body_idx,cv2.CC_STAT_LEFT]; by=stats[body_idx,cv2.CC_STAT_TOP]
bw=stats[body_idx,cv2.CC_STAT_WIDTH]; bh=stats[body_idx,cv2.CC_STAT_HEIGHT]
print(f"主体bbox x[{bx},{bx+bw}] y[{by},{by+bh}]")
# 找刀：非主体的块里，x 在主体左侧或右侧、且细长的
sword=None
for i in range(1,n):
    if i==body_idx: continue
    x=stats[i,cv2.CC_STAT_LEFT]; y=stats[i,cv2.CC_STAT_TOP]
    w=stats[i,cv2.CC_STAT_WIDTH]; h=stats[i,cv2.CC_STAT_HEIGHT]
    a=int(stats[i,cv2.CC_STAT_AREA])
    if a<200: continue
    # 刀通常在主体左右两侧、细长
    if x+bw*0.5 < bx+bw or x > bx+bw*0.5:
        pass
    # 选离主体最近、且较细长的
    print(f"  非主体块#{i}: bbox x[{x},{x+w}] y[{y},{y+h}] area={a} 长宽比={w/max(1,h):.2f}")
# 简化：在整张图上找 d<30 的像素（会变透明），统计它们相对主体的位置
low=(d<30)
print(f"\n全图 d<30 像素: {int(low.sum())}")
# 这些像素里，有多少落在主体bbox内（即主体内部/边缘的高光）→ 透明块来源
inbody=np.zeros_like(low)
inbody[by:by+bh+1, bx:bx+bw+1]=True
print(f"  其中在主体bbox内: {int((low&inbody).sum())}")
ib=low&inbody
if ib.sum()>0:
    ys,xs=np.where(ib)
    y0,y1=ys.min(),ys.max(); x0,x1=xs.min(),xs.max()
    print(f"  主体内近背景像素包围盒: x[{x0},{x1}] y[{y0},{y1}]  大小 {(x1-x0+1)}x{(y1-y0+1)}")
    # 这些像素是否连通到图外（缺口）还是封闭（内部洞）
    inv=(alpha==0).astype(np.uint8)
    flood=inv.copy(); cv2.floodFill(flood,None,(0,0),1)
    outside=((inv==1)&(flood==1))
    inside_low=(ib)&(~outside)
    print(f"  其中封闭(内部洞): {int(inside_low.sum())}  连通到外缘(缺口): {int((ib&(outside)).sum())}")
    # 这些像素的颜色
    cols=c[ib]
    print(f"  这些像素平均BGR={cols.mean(axis=0).astype(int)}  平均距背景={np.sqrt(((cols-bg)**2).sum(1)).mean():.1f}")
    print(f"  相对主体：x0-bx={x0-bx} (负=在主体左/偏左刀侧), bx+bw-x1={bx+bw-x1}")
    # 把主体内近背景像素标成红保存
    vis=c.copy()
    vis[low]=[0,0,255]
    cv2.rectangle(vis,(bx,by),(bx+bw,by+bh),(0,255,0),2)
    cv2.rectangle(vis,(x0,y0),(x1,y1),(255,0,0),2)
    cv2.imwrite(os.path.join(DIAG,"ib_src_low_red.png"), vis)
    print("写出 ib_src_low_red.png")
else:
    print("  主体bbox内无近背景像素")

# 保存一张调试图：源帧(裁剪)上把 d<30 的像素标红、主体bbox标绿框、刀区标蓝框
vis=c.copy()
vis[low]=[0,0,255]
cv2.rectangle(vis,(bx,by),(bx+bw,by+bh),(0,255,0),2)
cv2.imwrite(os.path.join(DIAG,"ib_src_low_red.png"), vis)
print("写出 ib_src_low_red.png")
