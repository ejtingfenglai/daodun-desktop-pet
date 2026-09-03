# C++ 版刀盾狗桌宠（cpp_pet）

## 概况
- 源码：`pet.cpp`（约 900 行，Win32 分层窗口 + GDI+，无第三方依赖）
- 编译：`./mingw64/bin/g++.exe -std=c++17 -O2 -municode -mwindows -static -static-libgcc -static-libstdc++ pet.cpp -o daodundogdoing_cpp.exe -lgdiplus -lshell32 -lshlwapi -luser32 -lgdi32`
- 发行目录：`dist_cpp/`（daodundogdoing_cpp.exe + output_transparent 素材，素材与 Python v41 完全同源）

## 性能对比（2026-08-22 实测）
| 版本 | exe 体积 | 后台内存 |
|---|---|---|
| Python v41 (PyQt5) | 50 MB | ~70 MB |
| C++ 版 | **0.83 MB** | **~11.5 MB** |

## 功能对齐清单（与 v41 一致）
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

## 踩坑记录
1. MinGW 的 gdiplus.h 需要 PROPID：不要用 WIN32_LEAN_AND_MEAN 裁剪过头，需 `typedef DWORD PROPID;` 兜底
2. 常量 SIZE 与 windows.h 的 SIZE 类型冲突 → 改名 WND_H_BASE
3. GET_X_LPARAM 需要 <windowsx.h>
4. GdiplusStartup 的 token 是 ULONG_PTR 不是 ULONG
5. 默认动态链接缺 libstdc++-6.dll → 必须 -static 全静态链接（exe 200KB→833KB）
6. py7zr 不支持 BCJ2 压缩的 7z → 用 7-Zip 官方独立解压器 7zr.exe（588KB 单文件）解压 winlibs 包
7. 【致命bug，2026-08-22已修复】JsonView::num() 连续解析数组 [a, b]：解析完第一个数后
   pos 停在逗号上，第二次调用跳不过逗号，wcstod(',') 返回 0 → cell_size.cy=0 →
   帧位图高度为 0 → DrawImage 返回 InvalidParameter(2) → 窗口全透明不可见。
   修复：num() 先跳过所有非数字前导字符（逗号/空白/括号）再收集数字
8. Bitmap::FromStream 的流生命周期：GDI+ 不保证复制数据，保险做法是 Clone() 出独立
   副本后立即释放流；或直接用系统 CreateStreamOnHGlobal（需链接 -lole32）
9. 排查透明窗口问题的有效手段：Paint() 分阶段统计 DIB alpha（Clear后/DrawImage后），
   并打印 DrawImage 返回的 Gdiplus::Status——status=2 (InvalidParameter) 直接指向
   参数错误（如帧尺寸 0x0）
10. 【致命bug，2026-08-22已修复】PARGB 帧位图导致整窗鼠标穿透：帧用
    PixelFormat32bppPARGB 时 ULW 显示完全正常（GetPixel 可见狗像素），但系统 hit-test
    表面失效，WindowFromPoint 对全窗任意点都不命中 → 点击/拖拽/右键全部无响应。
    通过 8 轮二分实验定位（纯色版命中正常→ARGB 版命中 283 点正常）。修复：帧格式改
    PixelFormat32bppARGB。教训：显示正常 ≠ 交互正常，必须双重验证。
11. 【启动静态帧bug，2026-08-22已修复】构造函数里 GoIdle() 后又 SetTimer+KillTimer
    "占位"，把 GoIdle 内部 SetAction 设置好的帧定时器杀掉了 → 启动后第一帧永远静止。
    修复：删掉多余的 SetTimer/KillTimer 两行。
12. 验证方法论：BitBlt/PrintWindow 抓屏对 topmost layered window 不可靠；可靠手段是
    (a) GetPixel 读屏幕像素验证显示 (b) WindowFromPoint 验证命中 (c) SendInput 真实
    鼠标事件验证交互。另外测试前务必确认狗在屏幕工作区内——鼠标被系统钳制在屏幕内，
    狗在屏外时点击必然失败（这是环境问题不是 bug）。

## 待完善（如需要）
- exe 图标已嵌入（assets.rc 第1行 daodundogdoing.ico）
