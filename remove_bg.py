#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
视频背景去除（刀盾狗 daodun 版 · v24）
=======================================
v24 修复重点：
  1. 水印检测改为【全图角/边 + 连通块】：解决 happy2/idle_breath 等
     水印不在右下角固定区域的问题；
  2. 背景色取全视频顶部条带中位数，避免首帧闪屏/过渡帧导致色键偏移；
  3. 首尾增加【边缘伪影 + 计数跳变】裁剪，删掉走路等视频开头的闪现帧；
  4. 抠像后做一次 3×3 形态学闭运算 + 内部透明岛填充，修补刀身的空块。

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
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output_transparent")
WIDTH = 300
HEIGHT = 200

# 高清渲染倍率：源视频角色很大，1× 渲染后放大就糊。
# 用 2× 渲染 PNG（600×400），桌宠默认显示仍是 300×200（缩放显示），
# 放大时调用的是高清像素，不再模糊。
SS = 2
RENDER_W = WIDTH * SS        # 600
RENDER_H = HEIGHT * SS       # 400

# 色键：距离 > T_KEY 不透明。保持硬阈值，避免刀身半透明。
T_KEY = 30
SUBJECT_ALPHA = 10
TARGET_BODY_DIAM = 100 * SS  # 狗身直径统一基准（按 SS 放大）
GROUND_Y = 185 * SS          # 脚底锚定的画布 y（按 SS 放大）

# 近白高光恢复：剑身金属反光/白毛等接近白背景但带轻微 tint 的部分会被硬色键误删，
# 形成“透明块”。此处用一层“近白高光层”把它们并回主体。
# 关键：只在【主色键最大块膨胀足迹内】恢复，绝不让边框背景的近白像素并入主体。
NEAR_D_LO = 2                # 近白层下限：d>=此值才算“偏离背景的近白”(避开纯背景 d≈1.8)
NEAR_BRIGHT_MIN = 210       # 平均亮度阈值(0-255)，只恢复明亮像素（避开阴影）
NEAR_FOOT_DILATE = 10       # 主体膨胀足迹半径(像素,2×输出)，需覆盖剑身缺口半宽(~7px)
NEAR_CLOSE_K = 15            # 近白层闭运算核，填实缺口内部(低d中心)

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
    "单击动作.mp4": "click_action",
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


def _bg_from_top(frame):
    """对单帧顶部条带估计背景主色。"""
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


def detect_background_single(frame):
    """估计背景纯色：只取顶部边条带（底部有地面阴影干扰）。"""
    return _bg_from_top(frame)


def detect_background_global(frames, box):
    """取裁剪后所有帧顶部条带背景色的中位数，更稳健。"""
    bgs = []
    for f in frames:
        c = crop_with_box(f, box)
        bgs.append(_bg_from_top(c))
    bgs = np.array(bgs, dtype=np.float32)
    return np.median(bgs, axis=0).astype(np.float32)


def chroma_key(frame, bg):
    """单帧色键抠像 -> RGBA。

    主色键(d>T_KEY)取明确偏离背景的主体；近白高光层(d 在 [NEAR_D_LO, T_KEY] 且明亮)
    仅在【主色键最大块膨胀足迹内】恢复，并用闭运算填实缺口内部(剑身金属反光/白毛等
    颜色接近白背景但带轻微 tint 的部分)。这样既能补回剑身透明块，又绝不会把边框背景的
    近白像素并入主体。
    """
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    d = np.sqrt(((frame.astype(np.float32) - bg) ** 2).sum(axis=2))
    bright = rgb.mean(axis=2)

    # 1) 主色键 + 轻微闭运算
    alpha = np.where(d > T_KEY, 255, 0).astype(np.uint8)
    kernel3 = np.ones((3, 3), np.uint8)
    alpha = cv2.morphologyEx(alpha, cv2.MORPH_CLOSE, kernel3, iterations=1)

    # 2) 主体 = 最大连通块（明确偏离背景，绝不含边框背景）
    bin_a = (alpha > 0).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(bin_a, 8)
    subject = np.zeros_like(bin_a)
    if n > 1:
        largest_label = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        subject[labels == largest_label] = 1

    # 3) 近白高光层：仅在主体膨胀足迹内恢复，避免并入背景
    near = (d >= NEAR_D_LO) & (d <= T_KEY) & (bright >= NEAR_BRIGHT_MIN)
    foot = cv2.dilate(subject,
                      np.ones((NEAR_FOOT_DILATE, NEAR_FOOT_DILATE), np.uint8),
                      iterations=1)
    rec = (near & (foot == 1)).astype(np.uint8)
    # 闭运算填实缺口内部（低 d 中心），让剑身透明块彻底闭合
    rec = cv2.morphologyEx(rec, cv2.MORPH_CLOSE,
                           np.ones((NEAR_CLOSE_K, NEAR_CLOSE_K), np.uint8),
                           iterations=1)

    alpha = np.where((alpha > 0) | (rec > 0), 255, 0).astype(np.uint8)
    return np.dstack([rgb, alpha]).astype(np.uint8)


def fill_alpha_holes(rgba):
    """3×3 闭运算填小缝，再填充完全封闭的透明岛。"""
    a = rgba[:, :, 3]
    bin_a = (a > 0).astype(np.uint8)
    # 小闭运算：修补刀身/边缘的细小透明缺口（1-2px）
    kernel = np.ones((3, 3), np.uint8)
    closed = cv2.morphologyEx(bin_a, cv2.MORPH_CLOSE, kernel, iterations=1)
    # 填充被主体完全包围的透明岛
    inv = (closed == 0).astype(np.uint8)
    flood = inv.copy()
    cv2.floodFill(flood, None, (0, 0), 1)
    enclosed = (inv == 1) & (flood == 0)
    if enclosed.any():
        # 用周围不透明像素的颜色进行简单 inpaint（仅对闭合岛）
        mask = enclosed.astype(np.uint8) * 255
        rgb = rgba[:, :, :3]
        inp = cv2.inpaint(rgb, mask, 3, cv2.INPAINT_TELEA)
        rgba[:, :, :3] = inp
    rgba[:, :, 3] = np.where((closed == 1) | enclosed, 255, 0).astype(np.uint8)
    return rgba


def measure_body(rgba, erode_iter=8, min_alpha=10):
    """狗身大小 = 形态学腐蚀去掉细剑/盾边后，最大连通块的半边长。"""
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
    pad = erode_iter * 2
    body_cx = x + w / 2
    body_cy = y + h / 2
    body_r = max(w + 2 * pad, h + 2 * pad) / 2
    return (body_cx, body_cy, body_r)


def detect_watermark(frames, bg, box):
    """全图水印检测：找角/边上的稳定非主体小连通块。

    逻辑：
      1. 在裁剪后的多帧上，统计每个像素“距背景 3~80”的帧占比；
      2. 占比高（≥0.55）的像素说明是画面上固定不动的非背景物；
      3. 连通块中最大的一块通常是狗身；其他小块若贴边/贴角且
         *不*与主体（狗身）轮廓重叠，才视为水印。
         —— 这样可避免把狗身/刀/盾的稳定近背景边缘误判成水印。
    """
    if len(frames) < 3:
        return None
    all_c = [crop_with_box(f, box) for f in frames]
    h, w = all_c[0].shape[:2]
    n_sample = min(12, len(frames))
    sample_idx = np.linspace(0, len(frames) - 1, n_sample).astype(int)
    fg = np.zeros((h, w), dtype=np.float32)
    for c in [all_c[i] for i in sample_idx]:
        d = np.sqrt(((c.astype(np.float32) - bg) ** 2).sum(axis=2))
        fg += ((d > 3) & (d < 80)).astype(np.float32)
    fg /= n_sample
    hi = (fg >= 0.55).astype(np.uint8)
    n, labels, stats, centroids = cv2.connectedComponentsWithStats(hi, 8)
    if n < 2:
        return None
    areas = stats[1:, cv2.CC_STAT_AREA]
    largest_idx = 1 + int(areas.argmax())
    total = h * w
    margin_x = int(w * 0.12)
    margin_y = int(h * 0.12)

    # 主体掩码（中帧色键得到的最大连通块，膨胀 12px 容差），用于剔除与主体重叠的误判
    mid = all_c[len(all_c) // 2]
    dm = np.sqrt(((mid.astype(np.float32) - bg) ** 2).sum(axis=2))
    subj = (dm > T_KEY).astype(np.uint8)
    nS, labS, statS, _ = cv2.connectedComponentsWithStats(subj, 8)
    subject_mask = None
    if nS >= 2:
        aS = statS[1:, cv2.CC_STAT_AREA]
        si = 1 + int(aS.argmax())
        subject_mask = (labS == si).astype(np.uint8)
        subject_mask = cv2.dilate(subject_mask, np.ones((25, 25), np.uint8),
                                  iterations=1)

    wm = np.zeros((h, w), dtype=bool)
    kept = 0
    for i in range(1, n):
        if i == largest_idx:
            continue
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area < 30 or area > total * 0.15:
            continue
        # 与主体轮廓重叠的（狗身/刀/盾边缘）→ 不是水印，跳过
        if subject_mask is not None:
            comp = (labels == i)
            if (comp & subject_mask).sum() > area * 0.05:
                continue
        x = int(stats[i, cv2.CC_STAT_LEFT])
        y = int(stats[i, cv2.CC_STAT_TOP])
        ww = int(stats[i, cv2.CC_STAT_WIDTH])
        hh = int(stats[i, cv2.CC_STAT_HEIGHT])
        cx = int(centroids[i][0])
        cy = int(centroids[i][1])
        # 贴边/贴角才认为是水印（狗身在中间）
        near_border = (x < margin_x or x + ww > w - margin_x or
                       y < margin_y or y + hh > h - margin_y)
        near_corner = (cx < w * 0.20 and cy < h * 0.20) or \
                      (cx > w * 0.80 and cy < h * 0.20) or \
                      (cx < w * 0.20 and cy > h * 0.80) or \
                      (cx > w * 0.80 and cy > h * 0.80)
        if near_border or near_corner:
            mask = (labels == i)
            wm |= mask
            kept += area
    if kept == 0:
        return None
    # 轻微膨胀，覆盖水印边缘的淡色/闪烁部分
    wm = cv2.dilate(wm.astype(np.uint8), np.ones((7, 7), np.uint8),
                    iterations=1).astype(bool)
    print(f"  水印掩码: {int(wm.sum())} 像素（全图连通块检测，已剔除主体重叠）")
    return wm


def _border_artifact_score(frame, box, bg):
    """返回边缘伪影分数：外层 4px 边框中，d 在 (T_KEY,60) 的像素占比。
    这些像素既不是背景也不是清晰主体，通常是过渡帧残留的杂色。"""
    c = crop_with_box(frame, box)
    h, w = c.shape[:2]
    d = np.sqrt(((c.astype(np.float32) - bg) ** 2).sum(axis=2))
    border = np.zeros((h, w), dtype=bool)
    m = 4
    border[:m, :] = True
    border[-m:, :] = True
    border[:, :m] = True
    border[:, -m:] = True
    weird = (d > T_KEY) & (d < 60)
    if border.sum() == 0:
        return 0.0
    return float((weird & border).sum()) / float(border.sum())


def trim_with_artifacts(frames, bg, box, counts, med):
    """在稳定段基础上，再剔除首尾有边缘伪影或计数跳变的过渡帧。"""
    n = len(counts)
    # 先用较宽稳定带得到候选区间（复现原逻辑）
    lo_band, hi_band = 0.55 * med, 1.45 * med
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

    # 收紧：从 start 向右，删计数偏差 >12% 或边缘伪影 >2% 的帧
    while start < end:
        c0 = counts[start]
        art = _border_artifact_score(frames[start], box, bg)
        if (c0 < 0.88 * med or c0 > 1.12 * med) or art > 0.02:
            start += 1
        else:
            break
    # 从 end 向左 likewise
    while end > start:
        c0 = counts[end]
        art = _border_artifact_score(frames[end], box, bg)
        if (c0 < 0.88 * med or c0 > 1.12 * med) or art > 0.02:
            end -= 1
        else:
            break
    return start, end


def analyze_video(path, method):
    """第一遍：裁剪框 + 背景色 + 逐帧主体 + 狗身 + 水印 + 过渡帧裁剪。"""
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

    # 一次性读全部帧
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

    # 全局背景
    bg = detect_background_global(all_frames, box)
    panel = crop_with_box(frame0, box)
    ph, pw = panel.shape[:2]
    print(f"  背景色(BGR)={tuple(bg.astype(int))} 裁剪框={box} 面板{pw}x{ph}")

    counts = []
    bodies = []
    for f in all_frames:
        c = crop_with_box(f, box)
        rgba = chroma_key(c, bg)
        rgba = fill_alpha_holes(rgba)
        counts.append(int((rgba[:, :, 3] > SUBJECT_ALPHA).sum()))
        bodies.append(measure_body(rgba))

    M = float(np.median(counts))
    start, end = trim_with_artifacts(all_frames, bg, box, counts, M)

    valid = [b for b in bodies[start:end + 1] if b is not None]
    if not valid:
        return None
    body_cx = float(np.median([b[0] for b in valid]))
    body_cy = float(np.median([b[1] for b in valid]))
    body_r = float(np.median([b[2] for b in valid]))
    scale = TARGET_BODY_DIAM / (2 * body_r) if body_r > 0 else 1.0

    wm_mask = detect_watermark(all_frames[start:end + 1], bg, box)
    print(f"  帧数={n} 保留[{start},{end}] 狗身r={int(body_r)} scale={scale:.3f}")
    return {
        "fps": fps, "bg": bg, "box": box, "trim": (start, end),
        "scale": scale, "body_cx": body_cx, "body_cy": body_cy, "body_r": body_r,
        "wm_mask": wm_mask, "pw": pw, "ph": ph, "total": n,
    }


def render_video(path, action, out_root, method, flip,
                 scale, body_cx, body_cy, body_r, trim, box, wm_mask):
    """第二遍：擦水印 -> 抠像 -> 固定缩放+偏移贴到画布。"""
    start, end = trim
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        return None
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    ret0, frame0 = cap.read()
    if not ret0:
        cap.release()
        return None
    bg = detect_background_global([frame0], box)  # 单帧时退化为单帧估计
    panel = crop_with_box(frame0, box)
    pw = panel.shape[1]

    out_dir = os.path.join(out_root, action)
    os.makedirs(out_dir, exist_ok=True)

    body_cx_anchor = (pw - body_cx) if flip else body_cx
    offset_x = RENDER_W / 2.0 - body_cx_anchor * scale
    offset_y = GROUND_Y - (body_cy + body_r) * scale
    ox, oy = int(round(offset_x)), int(round(offset_y))

    cap.set(cv2.CAP_PROP_POS_FRAMES, start)
    k = 0
    for _ in range(end - start + 1):
        ret, frame = cap.read()
        if not ret:
            break
        # 1) 裁剪
        c = crop_with_box(frame, box)
        # 2) 擦水印：在裁剪后的面板上，只在掩码区域内且像素颜色接近背景（3~80距离）时才涂
        if wm_mask is not None:
            d_wm = np.sqrt(((c.astype(np.float32) - bg) ** 2).sum(axis=2))
            actual = wm_mask & (d_wm > 3) & (d_wm < 80)
            c[actual] = bg
        # 3) 可选翻转
        if flip:
            c = cv2.flip(c, 1)
        # 3) 抠像 + 填洞
        rgba = chroma_key(c, bg)
        rgba = fill_alpha_holes(rgba)
        ph2, pw2 = rgba.shape[:2]
        nw = max(1, int(round(pw2 * scale)))
        nh = max(1, int(round(ph2 * scale)))
        pil = Image.fromarray(rgba, "RGBA").resize((nw, nh), Image.LANCZOS)
        canvas = Image.new("RGBA", (RENDER_W, RENDER_H), (0, 0, 0, 0))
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
