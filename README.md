# C++ 版刀盾狗桌宠（cpp_pet）

![刀盾狗动作总览](docs/actions_preview.png)

## 概况
- 源码：`pet_ox.cpp`（约 1400 行，Win32 分层窗口 + GDI+，无第三方依赖）
- 素材：26 个动作的精灵图集打包为 `assets_blob.bin`，用 `ld -b binary` 内嵌进 exe，运行时不依赖任何外部素材目录（打包脚本：`_patch_knife_seam.py`）
- 图标：由 `icon.rc`（`1 ICON "daodundogdoing.ico"`）经 windres 编译进 exe，资源管理器中显示刀盾图标
- 构建（mingw64 工具链）：
  1. `windres icon.rc -O coff -o icon.o`
  2. `ld -r -b binary -o assets_data.o assets_blob.bin`
  3. `g++ -std=c++17 -O2 -municode -mwindows -static -static-libgcc -static-libstdc++ pet_ox.cpp assets_data.o icon.o -o daodundogdoing_embedded.exe -lgdiplus -lshell32 -lshlwapi -luser32 -lgdi32 -lwinmm`

## 性能对比（2026-08-22 实测）
| 版本 | exe 体积 | 后台内存 |
|---|---|---|
| Python v41 (PyQt5) | 50 MB | ~70 MB |
| C++ 版 | **~14 MB** | **~11.5 MB** |

## 功能清单
- 无边框透明置顶窗口，300×200，zoom 0.3~3.0（右键缩放保持中心）
- 精灵图集懒加载；idle/idle_breath/sleep 常驻，其余动作播完释放
- idle:idle_breath = 4:1 随机待机
- 闲置 30s → drowsy ×2 → sleep 循环后 60% 段
- 睡眠中单击唤醒 → 2~6s 后自动 random_action
- 长按 400ms → happy/happy2 随机循环
- 左右拖拽 → walk_left / walk_right（walk_right 为运行时镜像）
- 单击 → slash2:slash:click_action = 4:1:1
- 双击 → twerk
- 巡逻模式：50ms/tick 步进 4px，2.5~5s 随机换向，屏幕工作区边缘反弹（多显示器按当前屏）
- 乱跑模式：动画 ×3.0、移动 ×3.5，15~40 tick 换向
- 右键菜单：关机/重启（带确认框）/切换动作/巡逻/乱跑/放大/缩小/默认大小/退出/取消

## 操作方式
| 操作 | 反应 |
|---|---|
| 单击 | 随机挥刀 |
| 双击 | twerk |
| 长按 400ms | happy / happy2 随机循环 |
| 拖拽 | 走动跟随，左右方向自动切换 |
| 右键 | 菜单：关机 / 重启 / 切换动作 / 巡逻 / 乱跑 / 缩放 / 退出 |

## v43 画质增强
- **缩放感知**：按当前缩放档位动态决定贴图存储精度（0.5~1.0），放大到 2x / 3x 时自动换用高精度贴图，不再发糊
- **Bicubic 重采样**：下采样改用双三次插值，边缘更干净
- **双缓冲重解码 + 重解码在途仲裁**：缩放和拖拽过程中画面不撕裂、不出现半帧
- **刀缝修复**：修掉劈砍动作中刀身与狗爪之间的 4px 缝隙

## 运行要求
Windows 7 及以上，无需任何运行时环境。
