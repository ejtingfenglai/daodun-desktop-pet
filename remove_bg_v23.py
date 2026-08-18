#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
视频背景去除（刀盾狗 daodun 版 · 狗身锚定）
================================================
本批宠物视频背景为统一近白色纯色，使用色键 chroma-key 抠像。

修复 v18 及之前存在的问题：
  1. 右下角水印（Pavo / 千问AI生成）—— 自动检测"稳定非背景"像素，标记为背景后
     在抠像前擦除；
  2. 各状态大小不一致 —— 之前用【全主体包围盒】做缩放，被刀/盾伸出的极端宽度
     撑大（slash/slash2）或推高（随机动作的细刀把狗身撑小）。现改用【狗身的
     75% 质心半径】作为大小基准，绕开刀盾干扰，让所有状态的狗身一致；
  3. 睡姿是竖屏 704×1280 —— 自动按裁剪框统一处理；
  4. 刀半透明 —— 不做中值滤波（它会把细刀当噪点抹掉），用距离场本身
     + 单像素膨胀保留细刀细腿。

输出：每个动作一个子目录，含 frame_00000.png ... 与 meta.json，
并在 output_transparent/ 根目录写 index.json 总索引。
"""

import os
import json
import time
import shutil
import argparse
import cv2
import numpy as np
from PIL import Image

# ---------------- 配置 ----------------
SRC_DIR = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun"
OUT_DIR = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent"
WIDTH = 300
HEIGHT = 200

# 色键参数：硬阈值（无渐变区）。距离 > T_KEY 完全不透明，否则完全透明。
# 实测：浅色刀身离背景色有 100+，用 30 作阈值能让刀/狗身核心完全实心，
# 只有最贴近背景的边缘（< 30 距离）才透明。避免了"渐变阈值"导致细刀变半透明的 bug。
T_KEY = 30

SUBJECT_ALPHA = 10
TARGET_BODY_DIAM = 100       # 狗身直径统一基准（px）。刀/盾在此之外自然展开
GROUND_Y = 185               # 脚底锚定的画布 y，所有状态共用同一条地面线

# 源文件名 -> 动作目录名
FILE_TO_ACTION = {
    "呼吸浮动.mp4": "idle",
    "呼吸（默认状态）.mp4": "idle_breath",
    "犯困.mp4": "drowsy",
    "蜷缩睡觉.mp4": "sleep",
    "开心摇动.mp4": "happy",
    "开心摇动2.mp4": "happy2",
    "随机动作.mp4": "random_action",
    "劈砍循环.mp4": "slash",
    "劈砍循环 (1).mp4": "slash2",
}

WALK_LEFT_SRC = "向左走路.mp4"


def compute_crop_box(frame, max_ratio=0.25, black_thresh=50, black_ratio=0.90,
                     center_dark_thresh=120, corner_dark_thresh=60):
    """检测黑边/letterbox，返回 (top,bottom,left,right)。只对首帧算一次。"""
    h, w = frame.shape[:2]
    corners = np.array([
        frame[5, 5], frame[5, w - 5],
        frame[h - 5, 5], frame[h - 5, w - 5]
    ], dtype=np.float32)
    center = frame[h // 3:2 * h // 3, w // 3:2 * w // 3]
    if np.mean(corners) >= corner_dark_thresh or np.mean(center) <= center_dark_thresh:
        return (0, h - 1, 0, w - 1)
    near_black = np.all(frame < black_thresh, axis=2)
    row_ratio = near_black.mean(axis=1)
    col_ratio = near_black.mean(axis=0)
    mt = int(h * max_ratio); mb = int(h * max_ratio)
    ml = int(w * max_ratio); mr = int(w * max_ratio)
    top = 0
    while top < mt and row_ratio[top] > black_ratio: top += 1
    bottom = h - 1
    while bottom >= h - mb and row_ratio[bottom] > black_ratio: bottom -= 1
    left = 0
    while left < ml and col_ratio[left] > black_ratio: left += 1
    right = w - 1
    while right >= w - mr and col_ratio[right] > black_ratio: right -= 1
    pad = max(2, min(h, w) // 60)
    top = min(top + pad, h - 1); bottom = max(bottom - pad, top)
    left = min(left + pad, w - 1); right = max(right - pad, left)
    return (top, bottom, left, right)


def crop_with_box(frame, box):
    t, b, l, r = box
    return frame[t:b + 1, l:r + 1]


def detect_background(frame):
    """估计背景纯色：只取【顶部】边条带，避开底部地面阴影干扰。

    部分视频（走路、随机等）底部有浅灰"地面阴影"，若同时取上下条带
    会把背景色估成"白+灰"的中间色，导致水印检测在右下角大面积误报。"""
    h, w = frame.shape[:2]
    margin = max(2, h // 30)
    top = frame[:margin, :]
    border = top.reshape(-1, 3).astype(np.float32)
    white = np.array([255, 255, 255], dtype=np.float32)
    black = np.array([0, 0, 0], dtype=np.float32)
    d_w = np.linalg.norm(border - white, axis=1)
    d_b = np.linalg.norm(border - black, axis=1)
    near_white = d_w < d_b
    if near_white.sum() > near_white.size / 2:
        return border[near_white].mean(axis=0).astype(np.float32)
    return border[~near_white].mean(axis=0).astype(np.float32)


def chroma_key(frame, bg):
    """单帧色键抠像 -> RGBA。硬阈值：无渐变区，距离 > T_KEY 不透明，否则透明。
    不做 medianBlur（细刀细腿会变透明），不做 dilation（会引入半透明边缘）。"""
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    d = np.sqrt(((frame.astype(np.float32) - bg) ** 2).sum(axis=2))
    alpha = np.where(d > T_KEY, 255, 0).astype(np.uint8)
    return np.dstack([rgb, alpha]).astype(np.uint8)


def measure_body(rgba, erode_iter=8, min_alpha=10):
    """【狗身大小】= 形态学腐蚀去掉细剑/盾边后，最大连通块的 bbox 半边长。

    比 75% 质心半径更稳：质心会被伸出的剑带偏，最大连通块（身体）在
    形态学开口后能可靠分离剑/盾这类细分支。返回 (cx, cy, r) 或 None。"""
    a = rgba[:, :, 3]
    bin_a = (a > min_alpha).astype(np.uint8)
    kernel = np.ones((3, 3), np.uint8)
    eroded = cv2.erode(bin_a, kernel, iterations=erode_iter)
    n, _, stats, _ = cv2.connectedComponentsWithStats(eroded)
    if n < 2:
        return None
    areas = stats[1:, cv2.CC_STAT_AREA]
    li = 1 + areas.argmax()
    x = stats[li, cv2.CC_STAT_LEFT]
    y = stats[li, cv2.CC_STAT_TOP]
    w = stats[li, cv2.CC_STAT_WIDTH]
    h = stats[li, cv2.CC_STAT_HEIGHT]
    # 还原原尺寸（腐蚀缩了 2*erode_iter，再向外扩 2*erode_iter 找回）
    pad = erode_iter * 2
    body_cx = x + w / 2
    body_cy = y + h / 2
    body_r = max(w + 2 * pad, h + 2 * pad) / 2
    return (body_cx, body_cy, body_r)


def detect_watermark(frames, bg_color, h_pct=0.20, w_pct=0.25,
                     dist_lo=5, dist_hi=70):
    """右下角水印检测。

    在右下 20%×25% 区域（狗的盾/剑不会伸到这里），统计 N 帧间
    "距背景 5~70"的像素出现次数，≥(N-1) 帧的视为水印。狗在某些
    帧进入区域造成的不一致会少于 N-1 帧，自动排除。"""
    if len(frames) < 3:
        return None
    h, w = frames[0].shape[:2]
    region_y = slice(int(h * (1 - h_pct)), h)
    region_x = slice(int(w * (1 - w_pct)), w)
    rh = region_y.stop - region_y.start
    rw = region_x.stop - region_x.start
    n_sample = min(8, len(frames))
    sample_idx = np.linspace(0, len(frames) - 1, n_sample).astype(int)
    accum = np.zeros((rh, rw), dtype=np.int32)
    for f in [frames[i] for i in sample_idx]:
        region = f[region_y, region_x].astype(np.float32)
        d = np.sqrt(((region - bg_color) ** 2).sum(axis=2))
        accum += ((d > dist_lo) & (d < dist_hi)).astype(np.int32)
    threshold = max(2, n_sample - 3)
    wm_region = accum >= threshold
    if wm_region.sum() < 30:
        return None
    # 安全检查：水印像素不能超过区域的 20%，多了大概率是底部地面被误判
    if wm_region.sum() > rh * rw * 0.20:
        return None
    full_mask = np.zeros((h, w), dtype=bool)
    full_mask[region_y, region_x] = wm_region
    print(f"  水印掩码: {int(wm_region.sum())} 像素（≥{threshold}/{n_sample}帧）")
    return full_mask


def analyze_video(path, method):
    """第一遍：裁剪框 + 背景色 + 逐帧主体像素数 + 稳定段 + 狗身 + 水印。"""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        print(f"  [跳过] 无法打开: {path}")
        return None
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    ret0, frame0 = cap.read()
    if not ret0:
        cap.release()
        return None
    box = compute_crop_box(frame0)
    bg = detect_background(crop_with_box(frame0, box))
    panel = crop_with_box(frame0, box)
    ph, pw = panel.shape[:2]
    print(f"  背景色(BGR)={tuple(bg.astype(int))} 裁剪框={box} 面板{pw}x{ph}")

    # 一次性读全部帧到内存（视频不大）
    all_frames = []
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    while True:
        ret, f = cap.read()
        if not ret:
            break
        all_frames.append(f)
    cap.release()
    n = len(all_frames)
    if n == 0:
        return None

    counts = []
    bodies = []
    for f in all_frames:
        c = crop_with_box(f, box)
        rgba = chroma_key(c, bg)
        counts.append(int((rgba[:, :, 3] > SUBJECT_ALPHA).sum()))
        bodies.append(measure_body(rgba))

    M = float(np.median(counts))
    lo_band, hi_band = 0.55 * M, 1.45 * M
    stable = [lo_band <= c <= hi_band for c in counts]
    best_start, best_len = 0, 0
    cur_start, cur_len = 0, 0
    for i, s in enumerate(stable + [False]):
        if s:
            cur_len += 1
        else:
            if cur_len > best_len:
                best_start, best_len = cur_start, cur_len
            cur_start, cur_len = i + 1, 0
    if best_len < max(2, n // 10):
        start, end = 0, n - 1
    else:
        start, end = best_start, best_start + best_len - 1

    valid = [b for b in bodies[start:end + 1] if b is not None]
    if not valid:
        return None
    body_cx = float(np.median([b[0] for b in valid]))
    body_cy = float(np.median([b[1] for b in valid]))
    body_r = float(np.median([b[2] for b in valid]))
    scale = TARGET_BODY_DIAM / (2 * body_r) if body_r > 0 else 1.0

    wm_mask = detect_watermark(all_frames[start:end + 1], bg)
    print(f"  帧数={n} 保留[{start},{end}] 狗身r={int(body_r)} scale={scale:.3f}")
    return {
        "fps": fps, "bg": bg, "box": box, "trim": (start, end),
        "scale": scale, "body_cx": body_cx, "body_cy": body_cy, "body_r": body_r,
        "wm_mask": wm_mask, "pw": pw, "ph": ph, "total": n,
    }


def render_video(path, action, out_root, method, flip,
                 scale, body_cx, body_cy, body_r, trim, box, wm_mask):
    """第二遍：擦水印 -> 抠像 -> 整帧按【固定缩放+固定偏移】贴到画布。"""
    start, end = trim
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        return None
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    ret0, frame0 = cap.read()
    if not ret0:
        cap.release()
        return None
    bg = detect_background(crop_with_box(frame0, box))
    panel = crop_with_box(frame0, box)
    pw = panel.shape[1]  # 裁剪后宽度，walk_right 镜像用

    out_dir = os.path.join(out_root, action)
    os.makedirs(out_dir, exist_ok=True)

    # 固定偏移：翻转后狗身中心 x 镜像；未翻转用原值
    body_cx_anchor = (pw - body_cx) if flip else body_cx
    offset_x = WIDTH / 2.0 - body_cx_anchor * scale
    offset_y = GROUND_Y - (body_cy + body_r) * scale
    ox, oy = int(round(offset_x)), int(round(offset_y))

    cap.set(cv2.CAP_PROP_POS_FRAMES, start)
    k = 0
    for _ in range(end - start + 1):
        ret, frame = cap.read()
        if not ret:
            break
        # 1) 擦水印：仅当该像素距背景 8~70 时才涂（避免误擦狗/刀盾的远距离像素）
        if wm_mask is not None:
            d_wm = np.sqrt(((frame.astype(np.float32) - bg) ** 2).sum(axis=2))
            actual = wm_mask & (d_wm > 8) & (d_wm < 70)
            frame[actual] = bg
        # 2) 裁剪 + 可选翻转
        c = crop_with_box(frame, box)
        if flip:
            c = cv2.flip(c, 1)
        # 3) 抠像
        rgba = chroma_key(c, bg)
        ph2, pw2 = rgba.shape[:2]
        nw = max(1, int(round(pw2 * scale)))
        nh = max(1, int(round(ph2 * scale)))
        pil = Image.fromarray(rgba, "RGBA").resize((nw, nh), Image.LANCZOS)
        canvas = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        canvas.paste(pil, (ox, oy), pil)
        canvas.save(os.path.join(out_dir, f"frame_{k:05d}.png"))
        k += 1
    cap.release()

    if k == 0:
        print(f"  [警告] {action} 未产出任何帧")
        return None
    meta = {
        "action": action, "fps": round(float(fps), 3), "frames": k,
        "size": [WIDTH, HEIGHT], "flip": flip, "method": method,
        "scale": round(float(scale), 4),
    }
    with open(os.path.join(out_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"  [完成] {action}: {k} 帧, fps={fps:.2f} -> {out_dir}")
    return meta


def main():
    ap = argparse.ArgumentParser(description="MP4 去背景 -> 透明 PNG 序列")
    ap.add_argument("--src", default=SRC_DIR)
    ap.add_argument("--out", default=OUT_DIR)
    ap.add_argument("--method", choices=["chroma", "rembg"], default="chroma")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    # 沙箱禁止删除，用"移走"代替清空
    trash_root = os.path.join(os.path.dirname(os.path.abspath(args.out)), "_stale_trash")
    run_trash = os.path.join(trash_root, f"run_{int(time.time())}")
    os.makedirs(run_trash, exist_ok=True)
    for entry in os.listdir(args.out):
        src_p = os.path.join(args.out, entry)
        dst = os.path.join(run_trash, entry)
        try:
            if os.path.exists(dst):
                dst = f"{dst}_{int(time.time() * 1000)}"
            shutil.move(src_p, dst)
        except Exception as e:
            print(f"  [跳过移动] {entry}: {e}")
    print(f"源目录 : {args.src}")
    print(f"输出目录: {args.out}")

    # ---------- 第一遍 ----------
    analysis = {}
    for fname, action in FILE_TO_ACTION.items():
        p = os.path.join(args.src, fname)
        if not os.path.exists(p):
            print(f"\n[缺失] 找不到 {fname}，跳过（对应动作: {action}）")
            continue
        print(f"\n=== 分析 {fname} -> {action} ===")
        a = analyze_video(p, args.method)
        if a:
            analysis[action] = a
    p_walk = os.path.join(args.src, WALK_LEFT_SRC)
    if os.path.exists(p_walk):
        print(f"\n=== 分析 {WALK_LEFT_SRC} -> walk_left/walk_right ===")
        a = analyze_video(p_walk, args.method)
        if a:
            analysis["walk_left"] = a
            analysis["walk_right"] = a
    else:
        print(f"\n[缺失] 找不到 {WALK_LEFT_SRC}")

    # ---------- 第二遍 ----------
    overall = {}
    for fname, action in FILE_TO_ACTION.items():
        if action not in analysis:
            continue
        p = os.path.join(args.src, fname)
        a = analysis[action]
        print(f"\n=== 渲染 {fname} -> {action} ===")
        m = render_video(p, action, args.out, args.method, flip=False,
                         scale=a["scale"], body_cx=a["body_cx"],
                         body_cy=a["body_cy"], body_r=a["body_r"],
                         trim=a["trim"], box=a["box"], wm_mask=a["wm_mask"])
        if m:
            overall[action] = m
    if "walk_left" in analysis:
        a = analysis["walk_left"]
        print(f"\n=== 渲染 {WALK_LEFT_SRC} -> walk_left ===")
        m = render_video(p_walk, "walk_left", args.out, args.method,
                         flip=False, scale=a["scale"], body_cx=a["body_cx"],
                         body_cy=a["body_cy"], body_r=a["body_r"],
                         trim=a["trim"], box=a["box"], wm_mask=a["wm_mask"])
        if m:
            overall["walk_left"] = m
        print(f"\n=== 渲染 {WALK_LEFT_SRC}(水平翻转) -> walk_right ===")
        m = render_video(p_walk, "walk_right", args.out, args.method,
                         flip=True, scale=a["scale"], body_cx=a["body_cx"],
                         body_cy=a["body_cy"], body_r=a["body_r"],
                         trim=a["trim"], box=a["box"], wm_mask=a["wm_mask"])
        if m:
            overall["walk_right"] = m

    with open(os.path.join(args.out, "index.json"), "w", encoding="utf-8") as f:
        json.dump(overall, f, ensure_ascii=False, indent=2)
    print("\n全部完成。")


if __name__ == "__main__":
    main()
