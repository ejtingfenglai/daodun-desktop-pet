"""生成 README 用的动作总览图 docs/actions_preview.png。

把 output_transparent/ 下每个动作取中间一帧，拼成 4x3 网格，
每格带蓝灰底色 + 白边框 + 中文标签，避免透明 PNG 在白底 README 上看不清。
"""
import os
import glob
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(ROOT, "output_transparent")
OUTDIR = os.path.join(ROOT, "docs")
os.makedirs(OUTDIR, exist_ok=True)

ACTIONS = [
    ("idle", "待机浮动"),
    ("idle_breath", "呼吸(默认)"),
    ("happy", "开心"),
    ("happy2", "开心2"),
    ("sleep", "睡觉"),
    ("drowsy", "犯困"),
    ("random_action", "随机动作"),
    ("slash", "劈砍循环"),
    ("slash2", "劈砍2"),
    ("click_action", "单击动作"),
    ("walk_left", "向左走"),
    ("walk_right", "向右走"),
]

COLS, ROWS = 4, 3
CELL = 200
GAP = 16
LABEL_H = 28
PAD = 20
W = PAD * 2 + COLS * CELL + (COLS - 1) * GAP
H = PAD * 2 + ROWS * (CELL + LABEL_H) + (ROWS - 1) * GAP

# 底板：竖直渐变（天空蓝 -> 浅），模拟桌面背景
board = np.zeros((H, W, 3), dtype=np.uint8)
for y in range(H):
    t = y / max(1, H - 1)
    r = int(135 + t * (210 - 135))
    g = int(175 + t * (225 - 175))
    b = int(215 + t * (240 - 215))
    board[y, :] = (r, g, b)
board_img = Image.fromarray(board).convert("RGB")
draw = ImageDraw.Draw(board_img)

try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 18)
except Exception:
    font = ImageFont.load_default()


def load_frame(d):
    fs = sorted(glob.glob(os.path.join(ASSETS, d, "*.png")))
    if not fs:
        return None
    return fs[len(fs) // 2]


for idx, (d, label) in enumerate(ACTIONS):
    r = idx // COLS
    c = idx % COLS
    x0 = PAD + c * (CELL + GAP)
    y0 = PAD + r * (CELL + LABEL_H + GAP)
    draw.rectangle([x0, y0, x0 + CELL, y0 + CELL], fill=(74, 111, 165))
    draw.rectangle([x0, y0, x0 + CELL, y0 + CELL], outline=(255, 255, 255), width=2)
    fp = load_frame(d)
    if fp:
        im = Image.open(fp).convert("RGBA")
        im.thumbnail((CELL - 16, CELL - 16))
        px = x0 + (CELL - im.width) // 2
        py = y0 + (CELL - im.height) // 2
        board_img.paste(im, (px, py), im)
    tw = draw.textlength(label, font=font)
    draw.text((x0 + (CELL - tw) / 2, y0 + CELL + 4), label, fill=(20, 20, 20), font=font)

out = os.path.join(OUTDIR, "actions_preview.png")
board_img.save(out)
print("SAVED", out, "size=", board_img.size)
