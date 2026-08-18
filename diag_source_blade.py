#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""显示 idle_breath 源视频剑身区域，看缺口是源视频自带还是抠像造成。"""
import cv2
import numpy as np
from PIL import Image

SRC = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\outputs\crop2\新建文件夹\daodun\呼吸（默认状态）.mp4"
DIAG = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\blade"

vc = cv2.VideoCapture(SRC)
for fi in [60, 80, 100]:
    vc.set(cv2.CAP_PROP_POS_FRAMES, fi)
    ok, frame = vc.read()
    if not ok:
        continue
    # 源视频 1280x704，剑在左侧 x[350,500], y[100,300]
    crop = frame[100:300, 350:500]
    crop_pil = Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)).resize(((500-350)*4, (300-100)*4), Image.NEAREST)
    crop_pil.save(f"{DIAG}/source_blade_f{fi}.png")
    print(f"saved source_blade_f{fi}.png")
vc.release()
