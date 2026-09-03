#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Windows 桌面宠物主程序（PyQt5）—— 优化版
==========================================
无边框 / 透明背景 / 始终置顶的 300×200 窗口，逐帧播放透明 PNG 序列。

优化点（不影响任何功能和体感）：
    1. 精灵图集加载：每个动作仅 1 张 PNG 图集文件，启动时文件 I/O 从 2000+ 降到 12 个
    2. 透明边距裁剪：帧已裁剪到内容实际边界，减少内存占用和 PNG 体积
    3. walk_right 运行时镜像：消除重复素材，省 14MB
    4. twerk 懒加载保留（首次使用时才从图集提取帧）

交互逻辑（与原版完全一致）：
    默认        循环播放「呼吸浮动」(idle)；偶尔（约 1/5）切到「呼吸（默认状态）」稀有变体
    闲置 30s    自动进入「犯困」(drowsy)，犯困播两遍后，循环「蜷缩睡觉」(sleep) 的睡着段
    睡眠中单击  唤醒回待机；唤醒后随机延迟（2~6s）自动表演一次「随机动作」(random_action)
    长按        循环播放「开心摇动」(happy)：在 开心摇动 / 开心摇动2 间随机挑选
    向左拖拽    循环播放「向左走路」(walk_left) 并随鼠标左移
    向右拖拽    循环播放翻转版「向右走路」(walk_right) 并随鼠标右移
    单击        播放一次「劈砍」(slash2/slash)，完回待机
    双击        播放「扭屁股」，播完回待机；睡眠中双击唤醒
    右键菜单    关机 / 重启 / 切换动作 / 巡逻模式 / 乱跑模式 / 放大 / 缩小 / 默认大小 / 退出 / 取消

依赖：
    pip install PyQt5

用法：
    python desktop_pet.py
    python desktop_pet.py --assets <output_transparent 目录>
"""

import os
import sys
import json
import random
import argparse
from PyQt5.QtWidgets import (
    QApplication, QWidget, QMenu, QMessageBox, QAction,
)
from PyQt5.QtCore import Qt, QTimer, QPoint, QRect
from PyQt5.QtGui import QPixmap, QPainter, QImage, QTransform

SIZE = 200              # 窗口高度（像素）
WIDTH = 300             # 窗口宽度（像素，放得下最宽的刀盾动作）
IDLE_TIMEOUT = 30000    # 闲置多少毫秒后犯困入睡（30s）
LONG_PRESS = 400        # 长按判定阈值（毫秒）
CLICK_DELAY = 220       # 区分单击/双击的等待（毫秒）
DRAG_THRESHOLD = 5      # 触发拖拽的最小移动像素

# 内存优化（v41）：
# - RESIDENT_ACTIONS 中的动作帧常驻内存（待机相关，切换频繁）
# - 其余动作按需从图集提取，切走后释放；单次动作播完立即释放
RESIDENT_ACTIONS = {"idle", "idle_breath", "sleep"}

# 乱跑模式参数（巡逻加速版）
FRANTIC_ANIM_SPEED = 3.0    # 动画播放倍速
FRANTIC_MOVE_SPEED = 3.5    # 移动速度倍速
FRANTIC_TURN_MIN = 15       # 最短多少 tick（50ms）换向
FRANTIC_TURN_MAX = 40       # 最长多少 tick（50ms）换向

# 原始帧尺寸（2x 超采样）
ORIG_FRAME_W = 600
ORIG_FRAME_H = 400

DEFAULT_ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output_transparent")


def _resolve_assets():
    """打包成 exe（PyInstaller --onefile）时，资源被解压到 sys._MEIPASS；
    未打包则用源码同目录的绝对路径。"""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, "output_transparent")
    return DEFAULT_ASSETS


class PetWindow(QWidget):
    def __init__(self, assets_dir, zoom=1.0):
        super().__init__()
        self.assets_dir = assets_dir
        self.zoom = max(0.3, min(3.0, float(zoom)))
        self.sequences = {}   # key -> {'frames':[QPixmap], 'fps':float, 'crop_offset':(x,y)}

        self.load_sequences()

        # 播放状态
        self.state = "idle"
        self.current_key = None
        self.frames = []
        self.frame_index = 0
        self.fps = 24
        self.loop = True
        self.loop_start = 0
        self.on_finish = None
        self.busy = False      # 动画播放中、屏蔽其它交互（预留）

        # 交互中间状态
        self.pressing = False
        self.moved = False
        self.long_pressed = False
        self.suppress_release = False
        self.drag_offset = QPoint()
        self.press_pos = QPoint()
        self.drag_dir = None

        # 巡逻模式（随机方向）
        self.patrol = False
        self.patrol_dir = "left"
        self._patrol_ticks = 0
        self._patrol_next_turn = 60

        # 乱跑模式（巡逻加速版）
        self.frantic = False
        self.speed = 1.0       # 动画播放速度倍率（1.0 = 正常）

        # 窗口样式：无边框 + 置顶 + 不在任务栏 + 透明背景
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(int(WIDTH * self.zoom), int(SIZE * self.zoom))
        self.move(300, 300)

        # 帧定时器
        self.frame_timer = QTimer(self)
        self.frame_timer.timeout.connect(self.advance_frame)

        # 长按定时器（单次）
        self.long_press_timer = QTimer(self)
        self.long_press_timer.setSingleShot(True)
        self.long_press_timer.timeout.connect(self.on_long_press)

        # 单击去抖定时器（单次）
        self.click_timer = QTimer(self)
        self.click_timer.setSingleShot(True)
        self.click_timer.timeout.connect(self.on_single_click)

        # 闲置犯困定时器
        self.idle_timer = QTimer(self)
        self.idle_timer.setInterval(IDLE_TIMEOUT)
        self.idle_timer.timeout.connect(self.on_idle_timeout)

        # 唤醒后随机动作定时器（单次）
        self.random_timer = QTimer(self)
        self.random_timer.setSingleShot(True)
        self.random_timer.timeout.connect(self._play_random_action)

        # 巡逻定时器（50ms 一步）
        self.patrol_timer = QTimer(self)
        self.patrol_timer.setInterval(50)
        self.patrol_timer.timeout.connect(self.on_patrol_tick)

        self.go_idle()

    # ---------------- 资源加载（精灵图集版） ----------------
    def load_sequences(self):
        if not os.path.isdir(self.assets_dir):
            QMessageBox.critical(
                None, "错误",
                f"找不到透明素材目录：\n{self.assets_dir}\n",
            )
            sys.exit(1)

        # 优先加载 index.json
        index_path = os.path.join(self.assets_dir, "index.json")
        if os.path.exists(index_path):
            with open(index_path, encoding="utf-8") as f:
                index = json.load(f)
        else:
            # 回退：扫描所有 .meta.json 文件
            index = {}
            for fn in os.listdir(self.assets_dir):
                if fn.endswith(".meta.json"):
                    with open(os.path.join(self.assets_dir, fn), encoding="utf-8") as f:
                        meta = json.load(f)
                    index[meta["action"]] = meta

        for name, meta in sorted(index.items()):
            fps = meta.get("fps", 24)
            frame_count = meta.get("frames", 0)
            crop_offset = meta.get("crop_offset", [0, 0])
            cell_size = meta.get("cell_size", [ORIG_FRAME_W, ORIG_FRAME_H])
            cols = meta.get("atlas_cols", 1)
            rows = meta.get("atlas_rows", 1)
            flip = meta.get("flip", False)
            source = meta.get("source")  # 如果是镜像引用

            # v41：启动时只登记元数据，帧一律按需提取（内存优化）
            self.sequences[name] = {
                "frames": None,
                "fps": fps,
                "crop_offset": crop_offset,
                "cell_size": cell_size,
                "lazy": True,
                "atlas_path": os.path.join(self.assets_dir, f"{source or name}.png"),
                "atlas_cols": cols,
                "atlas_rows": rows,
                "frame_count": frame_count,
                # 镜像动作（walk_right）：绘制时实时翻转，不复制帧
                "mirror": bool(flip and source),
                # 常驻动作（idle 系）加载后不释放；其余切走即释放
                "resident": name in RESIDENT_ACTIONS or name == source,
            }
            if source:
                print(f"[懒加载] {name}: 镜像自 {source}，将按需提取")
            else:
                print(f"[懒加载] {name}: {frame_count} 帧，将按需提取")

        required = ["idle", "happy", "slash", "sleep", "walk_left", "walk_right"]
        missing = [r for r in required if r not in self.sequences]
        if missing:
            print(f"[警告] 缺少必要动作: {missing}（对应交互将无动画）")
        optional = ["idle_breath", "happy2", "drowsy", "random_action", "slash2", "click_action"]
        for o in optional:
            if o not in self.sequences:
                print(f"[提示] 可选动作 {o} 缺失（相关行为将跳过）")

    def _extract_frames_from_atlas(self, atlas_path, cols, rows, cell_size, frame_count, flip=False):
        """从精灵图集中提取各帧为 QPixmap；flip=True 时逐帧水平翻转（用于镜像动作）。"""
        # 加载图集为 QImage（比直接 QPixmap 更可控）
        atlas_img = QImage(atlas_path)
        if atlas_img.isNull():
            print(f"[错误] 无法加载图集: {atlas_path}")
            return []

        cell_w, cell_h = cell_size
        frames = []
        for i in range(frame_count):
            col = i % cols
            row = i // cols
            x = col * cell_w
            y = row * cell_h
            # 提取子图
            sub = QImage(cell_w, cell_h, QImage.Format_ARGB32)
            sub.fill(Qt.transparent)
            painter = QPainter(sub)
            painter.drawImage(0, 0, atlas_img, x, y, cell_w, cell_h)
            painter.end()
            pm = QPixmap.fromImage(sub)
            if flip:
                pm = pm.transformed(QTransform().scale(-1, 1))
            frames.append(pm)
        return frames

    def ensure_twerk_loaded(self):
        """兼容旧接口：确保 twerk 帧已提取。"""
        self._ensure_loaded("twerk")

    def _ensure_loaded(self, name):
        """按需从图集提取帧（v41 统一入口）。"""
        seq = self.sequences.get(name)
        if seq is None or seq.get("frames") is not None:
            return
        # 镜像动作：提取源图集后逐帧翻转（仅一次，之后常驻直到释放）
        if seq.get("mirror"):
            src_name = os.path.splitext(os.path.basename(seq["atlas_path"]))[0]
            frames = self._extract_frames_from_atlas(
                seq["atlas_path"], seq["atlas_cols"], seq["atlas_rows"],
                seq["cell_size"], seq["frame_count"],
                flip=True,
            )
            seq["frames"] = frames
            seq["lazy"] = False
            print(f"[懒加载完成] {name}: {len(frames)} 帧 (镜像自 {src_name})")
        else:
            self._load_atlas(name, seq)

    def _release(self, name):
        """释放非常驻动作的帧（v41 内存优化）。"""
        seq = self.sequences.get(name)
        if seq is None or seq.get("resident") or name in RESIDENT_ACTIONS:
            return
        if seq.get("frames") is None:
            return
        seq["frames"] = None
        seq["lazy"] = True
        print(f"[释放] {name}: 帧已释放")

    def _load_atlas(self, name, seq):
        """从图集文件加载帧到序列对象中。"""
        atlas_path = seq.get("atlas_path") or os.path.join(self.assets_dir, f"{name}.png")
        cols = seq.get("atlas_cols", 1)
        rows = seq.get("atlas_rows", 1)
        cell_size = seq.get("cell_size", [ORIG_FRAME_W, ORIG_FRAME_H])
        frame_count = seq.get("frame_count", 0)
        frames = self._extract_frames_from_atlas(
            atlas_path, cols, rows, cell_size, frame_count
        )
        seq["frames"] = frames
        seq["lazy"] = False

    # ---------------- 播放控制 ----------------
    def set_action(self, key, loop=True, on_finish=None, loop_start=0):
        if key not in self.sequences:
            print(f"[跳过] 未找到动作: {key}")
            if on_finish:
                on_finish()
            return
        prev_key = self.current_key
        self._ensure_loaded(key)          # v41：按需提取帧
        seq = self.sequences[key]
        self.current_key = key
        self.frames = seq["frames"]
        # v41：上一个动作若非常驻且已不再使用，释放其帧
        if prev_key and prev_key != key and prev_key not in RESIDENT_ACTIONS:
            self._release(prev_key)
        self.fps = seq["fps"] or 24
        self.loop = loop
        self.loop_start = loop_start
        self.on_finish = on_finish
        self.frame_index = 0
        self.frame_timer.stop()
        self.frame_timer.start(max(1, int(1000 / (self.fps * self.speed))))
        self.update()

    def advance_frame(self):
        if not self.frames:
            return
        self.frame_index += 1
        if self.frame_index >= len(self.frames):
            if self.loop:
                # 支持"从中间某帧开始循环"（睡觉：跳过入睡段）
                ls = self.loop_start if 0 < self.loop_start < len(self.frames) else 0
                self.frame_index = ls
            else:
                cb = self.on_finish
                self.on_finish = None
                done_key = self.current_key   # v41：记录播完的动作，便于释放
                if cb:
                    cb()
                else:
                    self.go_idle()
                # v41：单次动作（劈砍/单击动作/随机动作/扭屁股）播完即释放帧
                if done_key and done_key not in RESIDENT_ACTIONS:
                    self._release(done_key)
                    import gc
                    gc.collect()   # 立即回收位图内存，避免延迟增长
                return
        self.update()

    # ---------------- 待机 / 犯困 / 睡觉 ----------------
    def _pick_idle_key(self):
        """呼吸浮动(主) : 呼吸（默认状态）(稀有) = 4 : 1。"""
        cands = []
        if "idle" in self.sequences:
            cands += ["idle"] * 4
        if "idle_breath" in self.sequences:
            cands += ["idle_breath"] * 1
        return random.choice(cands) if cands else None

    def go_idle(self):
        self.state = "idle"
        self.busy = False
        self.speed = 1.0
        key = self._pick_idle_key()
        if key:
            self.set_action(key, loop=True)
        self.reset_idle()

    def reset_idle(self):
        self.idle_timer.stop()
        self.random_timer.stop()   # 取消挂起的「随机动作」
        self.idle_timer.start()

    def on_idle_timeout(self):
        if self.state != "idle":
            return
        self.idle_timer.stop()
        self.state = "drowsy"
        self._play_drowsy(times=2)

    def _play_drowsy(self, times):
        if "drowsy" not in self.sequences or times <= 0:
            self._enter_sleep()
            return
        self.set_action("drowsy", loop=False,
                        on_finish=lambda t=times: self._play_drowsy(t - 1))

    def _enter_sleep(self):
        """入睡动画只播一遍；入睡段播放完后，循环"睡着"的最后 3 秒。"""
        self.state = "sleep"
        n = len(self.sequences.get("sleep", {}).get("frames", []))
        start = int(n * 0.4) if n else 0
        self.set_action("sleep", loop=True, loop_start=start)

    def wake_from_sleep(self):
        self.go_idle()
        self._schedule_random_action()

    def _schedule_random_action(self):
        """唤醒后随机延迟 2~6 秒自动表演一次随机动作。"""
        if "random_action" not in self.sequences:
            return
        self.random_timer.stop()
        self.random_timer.setInterval(random.randint(2000, 6000))
        self.random_timer.start()

    def _play_random_action(self):
        if self.state != "idle":
            return
        self.state = "random"
        self.set_action("random_action", loop=False, on_finish=self.go_idle)

    # ---------------- 鼠标交互 ----------------
    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton or self.busy:
            return  # 右键交给 contextMenuEvent
        if self.patrol:
            self.set_patrol(False)   # 巡逻中单击 -> 退出巡逻
            return
        if self.frantic:
            self.set_frantic(False)  # 乱跑中单击 -> 退出乱跑
            return
        self.reset_idle()
        self.pressing = True
        self.moved = False
        self.long_pressed = False
        self.press_pos = e.globalPos()
        self.drag_offset = self.pos() - e.globalPos()
        self.drag_dir = None
        self.long_press_timer.start(LONG_PRESS)

    def mouseMoveEvent(self, e):
        if not self.pressing or self.busy:
            return
        self.reset_idle()
        if not self.moved:
            if (e.globalPos() - self.press_pos).manhattanLength() > DRAG_THRESHOLD:
                self.moved = True
                self.long_press_timer.stop()
                self.click_timer.stop()
                self.state = "drag"
        if self.moved:
            self.move(e.globalPos() + self.drag_offset)   # 跟随鼠标
            dx = e.globalPos().x() - self.press_pos.x()
            if dx < -DRAG_THRESHOLD:
                self.set_drag_dir("walk_left")
            elif dx > DRAG_THRESHOLD:
                self.set_drag_dir("walk_right")

    def set_drag_dir(self, direction):
        if self.drag_dir == direction:
            return
        self.drag_dir = direction
        self.set_action(direction, loop=True)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or self.busy:
            return
        self.long_press_timer.stop()
        self.pressing = False

        if self.suppress_release:        # 双击后的那次 release 直接忽略
            self.suppress_release = False
            return

        if self.moved:                   # 拖拽结束
            self.moved = False
            self.drag_dir = None
            self.go_idle()
            return

        if self.long_pressed:            # 长按结束
            self.long_pressed = False
            self.go_idle()
            return

        if self.state == "sleep":        # 睡眠中被单击 -> 唤醒
            self.wake_from_sleep()
            return

        # 短按：可能是单击，也可能即将变成双击，先等一小会儿
        self.click_timer.start(CLICK_DELAY)

    def mouseDoubleClickEvent(self, e):
        if e.button() != Qt.LeftButton or self.busy:
            return
        self.reset_idle()
        self.click_timer.stop()          # 取消挂起的单击
        self.long_press_timer.stop()
        self.pressing = False
        self.moved = False
        self.suppress_release = True     # 忽略紧随其后的那次 release
        if self.state == "sleep":
            self.wake_from_sleep()
            return
        # 双击 = 播放扭屁股（先退出巡逻/乱跑，播完回到 idle）
        if self.patrol:
            self.set_patrol(False)
        if self.frantic:
            self.set_frantic(False)
        if "twerk" in self.sequences:
            self.set_action("twerk", loop=False, on_finish=self.go_idle)
        else:
            self.set_patrol(not self.patrol)

    def on_long_press(self):
        if not self.pressing or self.moved:
            return
        self.long_pressed = True
        self.state = "happy"
        self.set_action(self._pick_happy(), loop=True)

    def _pick_happy(self):
        cands = [k for k in ("happy", "happy2") if k in self.sequences]
        return random.choice(cands) if cands else "happy"

    def _pick_slash(self):
        """单击动作池：劈砍循环(1)(默认) : 劈砍循环 : 单击动作(新) = 4 : 1 : 1。"""
        cands = []
        if "slash2" in self.sequences:
            cands += ["slash2"] * 4
        if "slash" in self.sequences:
            cands += ["slash"] * 1
        if "click_action" in self.sequences:
            cands += ["click_action"] * 1
        if cands:
            return random.choice(cands)
        return "slash" if "slash" in self.sequences else "slash2"

    def on_single_click(self):
        if "slash" in self.sequences or "slash2" in self.sequences:
            self.set_action(self._pick_slash(), loop=False, on_finish=self.go_idle)
        else:
            self.go_idle()

    def set_zoom(self, zoom):
        """调整桌宠显示大小（0.3x ~ 3.0x），缩放时保持中心位置不变。"""
        zoom = max(0.3, min(3.0, float(zoom)))
        # 以当前窗口中心为锚点，避免放大/缩小后桌宠"跳位"
        old = self.geometry()
        cx = old.x() + old.width() // 2
        cy = old.y() + old.height() // 2
        self.zoom = zoom
        new_w = int(WIDTH * self.zoom)
        new_h = int(SIZE * self.zoom)
        self.setFixedSize(new_w, new_h)
        self.move(int(cx - new_w / 2), int(cy - new_h / 2))
        self.update()

    # ---------------- 右键菜单 ----------------
    def contextMenuEvent(self, e):
        self.reset_idle()
        menu = QMenu(self)
        a_shutdown = QAction("关机", self)
        a_restart = QAction("重启", self)
        a_patrol = QAction("巡逻模式", self)
        a_patrol.setCheckable(True)
        a_patrol.setChecked(self.patrol)
        a_patrol.triggered.connect(lambda checked: self.set_patrol(checked))
        a_frantic = QAction("乱跑模式", self)
        a_frantic.setCheckable(True)
        a_frantic.setChecked(self.frantic)
        a_frantic.triggered.connect(lambda checked: self.set_frantic(checked))
        a_exit = QAction("退出（关闭桌宠）", self)
        a_cancel = QAction("取消", self)
        a_switch = QMenu("切换动作", self)
        a_zoom_in = QAction("放大", self)
        a_zoom_out = QAction("缩小", self)
        a_zoom_reset = QAction("默认大小(100%)", self)

        ACTION_LABELS = {
            "idle": "待机",
            "idle_breath": "待机（呼吸）",
            "happy": "开心",
            "happy2": "开心（二）",
            "sleep": "睡觉",
            "drowsy": "犯困",
            "random_action": "随机动作",
            "slash": "劈砍",
            "slash2": "劈砍（二）",
            "walk_left": "向左走",
            "walk_right": "向右走",
            "click_action": "单击动作",
            "twerk": "扭屁股",
        }
        for key in ["idle", "idle_breath", "happy", "happy2",
                    "sleep", "drowsy", "random_action", "slash", "slash2",
                    "walk_left", "walk_right", "click_action", "twerk"]:
            if key not in self.sequences:
                continue
            label = ACTION_LABELS.get(key, key)
            act = QAction(label, self)
            act.triggered.connect(lambda _checked, k=key: self.manual_switch(k))
            a_switch.addAction(act)

        a_shutdown.triggered.connect(lambda _checked: self.power_action("shutdown"))
        a_restart.triggered.connect(lambda _checked: self.power_action("restart"))
        a_exit.triggered.connect(self.close)   # 直接关闭桌宠本身，无动画
        a_cancel.triggered.connect(menu.close)
        a_zoom_in.triggered.connect(lambda _c: self.set_zoom(self.zoom * 1.4))
        a_zoom_out.triggered.connect(lambda _c: self.set_zoom(self.zoom / 1.4))
        a_zoom_reset.triggered.connect(lambda _c: self.set_zoom(1.0))

        menu.addAction(a_shutdown)
        menu.addAction(a_restart)
        menu.addMenu(a_switch)
        menu.addAction(a_patrol)
        menu.addAction(a_frantic)
        menu.addSeparator()
        menu.addAction(a_zoom_in)
        menu.addAction(a_zoom_out)
        menu.addAction(a_zoom_reset)
        menu.addSeparator()
        menu.addAction(a_exit)
        menu.addAction(a_cancel)
        menu.exec_(e.globalPos())

    def manual_switch(self, key):
        self.busy = False
        self.random_timer.stop()
        if self.patrol:
            self.set_patrol(False)
        if self.frantic:
            self.set_frantic(False)
        if key == "sleep":
            self._enter_sleep()
        elif key in ("idle", "idle_breath"):
            self.state = "idle"
            self.set_action(key, loop=True)
            self.reset_idle()
        elif key in ("happy", "happy2"):
            self.state = "happy"
            self.set_action(key, loop=True)
        elif key == "random_action":
            self.set_action("random_action", loop=False, on_finish=self.go_idle)
        elif key == "drowsy":
            self.state = "drowsy"
            self.set_action("drowsy", loop=False, on_finish=self.go_idle)
        elif key in ("slash", "slash2"):
            self.set_action(key, loop=False, on_finish=self.go_idle)
        elif key == "click_action":
            self.set_action("click_action", loop=False, on_finish=self.go_idle)
        elif key == "twerk":
            self.set_action("twerk", loop=False, on_finish=self.go_idle)
        elif key in ("walk_left", "walk_right"):
            self.set_action(key, loop=True)
        else:
            self.go_idle()

    def set_patrol(self, on):
        """开关巡逻模式：随机方向（左/右/上/下）自动走动，碰到边缘随机换向。"""
        on = bool(on)
        if on == self.patrol:
            return
        self.patrol = on
        if self.patrol:
            if self.frantic:
                self.set_frantic(False)
            self.busy = False
            self.state = "patrol"
            self.speed = 1.0
            self._patrol_ticks = 0
            self._patrol_next_turn = random.randint(50, 100)   # 2.5~5 秒后随机转向
            self._pick_patrol_dir()
            self.patrol_timer.start()
        else:
            self.patrol_timer.stop()
            self.go_idle()

    def set_frantic(self, on):
        """开关乱跑模式：与巡逻模式类似，但动画与移动都加速。"""
        on = bool(on)
        if on == self.frantic:
            return
        self.frantic = on
        if self.frantic:
            if self.patrol:
                self.set_patrol(False)
            self.busy = False
            self.state = "frantic"
            self.speed = FRANTIC_ANIM_SPEED
            self._patrol_ticks = 0
            self._patrol_next_turn = random.randint(FRANTIC_TURN_MIN, FRANTIC_TURN_MAX)
            self._pick_patrol_dir()
            self.patrol_timer.start()
        else:
            self.patrol_timer.stop()
            self.speed = 1.0
            self.go_idle()

    def _pick_patrol_dir(self, avoid=None):
        choices = [d for d in ("left", "right", "up", "down") if d != avoid]
        self.patrol_dir = random.choice(choices)
        self._apply_patrol_anim()

    def _apply_patrol_anim(self):
        # 上/下移动也复用侧向走路动画（左/上用 walk_left，右/下用 walk_right）
        anim = "walk_left" if self.patrol_dir in ("left", "up") else "walk_right"
        self.set_action(anim, loop=True)

    def on_patrol_tick(self):
        # 多显示器：用宠物当前所在的屏幕作为巡逻边界（而不是固定主屏）
        center = self.frameGeometry().center()
        screen = QApplication.screenAt(center) or QApplication.primaryScreen()
        geo = screen.availableGeometry() if screen else None
        if geo is None:
            self.set_patrol(False)
            return
        x, y = self.x(), self.y()
        step = int(4 * (FRANTIC_MOVE_SPEED if self.frantic else 1.0))
        nx, ny = x, y
        d = self.patrol_dir
        if d == "left":
            nx -= step
        elif d == "right":
            nx += step
        elif d == "up":
            ny -= step
        else:
            ny += step

        # 碰到屏幕边缘：随机换一个不会立刻撞墙的方向
        if nx <= geo.left():
            nx = geo.left()
            self._pick_patrol_dir(avoid="left")
        elif nx >= geo.right() - self.width():
            nx = geo.right() - self.width()
            self._pick_patrol_dir(avoid="right")
        if ny <= geo.top():
            ny = geo.top()
            self._pick_patrol_dir(avoid="up")
        elif ny >= geo.bottom() - self.height():
            ny = geo.bottom() - self.height()
            self._pick_patrol_dir(avoid="down")

        # 随机转向：普通 2.5~5 秒，乱跑更频繁
        self._patrol_ticks += 1
        if self._patrol_ticks >= self._patrol_next_turn:
            self._patrol_ticks = 0
            if self.frantic:
                self._patrol_next_turn = random.randint(FRANTIC_TURN_MIN, FRANTIC_TURN_MAX)
            else:
                self._patrol_next_turn = random.randint(50, 100)
            self._pick_patrol_dir()

        self.move(int(nx), int(ny))

    def power_action(self, mode):
        # 直接弹确认框（新视频集已不含告别动画）
        self.confirm_power(mode)

    def confirm_power(self, mode):
        text = "关机" if mode == "shutdown" else "重启"
        reply = QMessageBox.question(
            self, text, f"确定要{text}吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            cmd = "shutdown /s /t 1" if mode == "shutdown" else "shutdown /r /t 1"
            os.system(cmd)
        else:
            self.go_idle()

    # ---------------- 绘制 ----------------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)

        if self.frames and 0 <= self.frame_index < len(self.frames):
            # 裁剪后的帧需要还原到原始画布位置
            # 原始帧是 600x400，裁剪后的帧尺寸是 cell_size，偏移是 crop_offset
            # 窗口显示尺寸是 WIDTH x SIZE（按 zoom 缩放）
            # 需要把裁剪后的帧绘制到原始画布中 crop_offset 对应的位置
            seq = self.sequences.get(self.current_key, {}) if self.current_key else {}
            crop_offset = seq.get("crop_offset", [0, 0])

            # 原始画布 600x400 → 窗口 WIDTH×SIZE（按 zoom 缩放）
            scale_x = self.width() / ORIG_FRAME_W
            scale_y = self.height() / ORIG_FRAME_H

            # 裁剪帧在窗口中的目标位置
            dx = int(crop_offset[0] * scale_x)
            dy = int(crop_offset[1] * scale_y)
            dw = int(self.frames[self.frame_index].width() * scale_x)
            dh = int(self.frames[self.frame_index].height() * scale_y)

            p.drawPixmap(QRect(dx, dy, dw, dh),
                         self.frames[self.frame_index])

        p.end()


def main():
    ap = argparse.ArgumentParser(description="Windows 桌面宠物")
    ap.add_argument("--assets", default=_resolve_assets(),
                    help="透明 PNG 序列目录（默认 output_transparent）")
    ap.add_argument("--zoom", type=float, default=1.0,
                    help="初始显示大小倍率（0.3~3.0，默认 1.0）")
    args = ap.parse_args()

    app = QApplication(sys.argv)
    w = PetWindow(args.assets, zoom=args.zoom)
    w.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
