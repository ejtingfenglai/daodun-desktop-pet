#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""无界面冒烟测试：确认所有动作 PNG 序列能被加载、状态机可正常 set_action。"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import desktop_pet as dp
from PyQt5.QtWidgets import QApplication


def main():
    app = QApplication(sys.argv)
    w = dp.PetWindow(dp._resolve_assets())
    keys = sorted(w.sequences.keys())
    print("LOADED ACTIONS:", keys)
    print("INITIAL STATE:", w.state, "| current_key:", w.current_key)

    expected = ["idle", "idle_breath", "drowsy", "sleep",
                "happy", "happy2", "random_action", "slash", "slash2",
                "click_action", "walk_left", "walk_right"]
    missing = [k for k in expected if k not in w.sequences]
    if missing:
        print("MISSING:", missing)
        sys.exit(2)

    # 逐一触发 set_action，确认不抛异常
    for k in expected:
        w.set_action(k, loop=False)
        w.advance_frame()
    print("ALL ACTIONS SET OK")

    # 模拟单击劈砍 / 双击巡逻开关 / 唤醒后随机动作
    w.on_single_click()
    w.set_patrol(True)
    print("PATROL:", w.patrol, "dir:", w.patrol_dir)
    w.set_patrol(False)
    w.wake_from_sleep()
    print("AFTER WAKE STATE:", w.state)

    w.close()
    app.quit()
    print("SMOKE TEST PASSED")


if __name__ == "__main__":
    main()
