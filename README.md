# 刀盾狗透明桌面宠物（PyQt5）

把宠物动作视频逐帧去背景，做成可交互的透明桌面宠物。

![刀盾狗动作总览](docs/actions_preview.png)

---

## 目录结构

```
pet_project/
├── remove_bg.py        # 任务一：MP4 逐帧去背景 → 透明 PNG 序列
├── desktop_pet.py      # 任务二：PyQt5 透明桌宠主程序
├── requirements.txt    # 依赖清单
└── README.md
outputs/crop2/          # 原始动作 MP4（待机浮动.mp4 等 7 个）
output_transparent/     # 任务一产物：各动作的透明 PNG 序列
```

`output_transparent/` 下每个动作一个目录，内含 `frame_00000.png ...` 与 `meta.json`，
根目录另有 `index.json` 总索引。动作目录名固定为：

| 目录名 | 含义 |
|--------|------|
| `idle` | 待机浮动 |
| `idle_breath` | 呼吸（默认状态） |
| `happy` | 开心摇动 |
| `happy2` | 开心2 |
| `sleep` | 蜷缩睡觉 |
| `drowsy` | 犯困 |
| `random_action` | 随机动作 |
| `slash` | 劈砍循环 |
| `slash2` | 劈砍2 |
| `walk_left` | 向左迈步 |
| `walk_right` | 向右迈步（翻转） |
| `click_action` | 单击动作 |

---

## 一、安装依赖

```bash
pip install -r requirements.txt
```

任务一脚本**默认使用色键（chroma key）抠像**——本批视频背景是统一近白色纯色，
所以不需要任何 AI 模型或网络下载。如果以后换成复杂背景，可加 `--method rembg`
切换到 AI 抠图（仍需本地有 u2net 模型）。

---

## 二、任务一：生成透明素材

```bash
python remove_bg.py
# 或自定义路径
python remove_bg.py --src "outputs/crop2" --out "output_transparent" --size 200
# 换用 AI 抠图（需要本地有 u2net 模型）
python remove_bg.py --method rembg
```

脚本会：
1. 逐帧读取每个 MP4；
2. **色键抠像**（默认）：根据每帧四角自动检测纯色背景，按颜色距离生成软 alpha 蒙版；
   或 `--method rembg` 改用 AI 模型；
3. 统一缩放并居中裁剪到 `200×200`；
4. 输出 PNG 序列到 `output_transparent/<动作>/`；
5. 由 `向前迈步.mp4` 生成水平翻转的 `walk_right`；
6. 双击前进 `walk_fwd` 按优先级取素材：
   `向前走路.mp4` → `向左走路.mp4` → `向前迈步.mp4`
   （你的文件夹里没有需求指定的 `向前走路.mp4`，脚本会自动退回可用素材并在日志提示）。

输出示例：
```
=== 处理 待机浮动.mp4 -> idle ===
  idle: 已处理 30 帧/120
  [完成] idle: 120 帧, fps=25.00 -> output_transparent/idle
...
全部完成。动作索引已写入 output_transparent/index.json
```

---

## 三、任务二：运行桌宠

确保 `output_transparent/` 已生成后：

```bash
python desktop_pet.py
# 或指定素材目录
python desktop_pet.py --assets "output_transparent"
```

桌宠会作为一个 200×200、无边框、透明、置顶的小窗口出现在屏幕左上角附近。

### 交互一览

| 操作 | 效果 |
|------|------|
| 默认 | 循环播放待机动画 |
| 鼠标左键**单击** | 播放一次劈砍，完回待机 |
| 鼠标左键**双击** | 播放一次前进，完回待机 |
| 鼠标左键**长按** | 循环播放开心，松开回待机 |
| **向左拖拽** | 循环播放走路并左移，松开回待机 |
| **向右拖拽** | 循环播放翻转走路并右移，松开回待机 |
| 闲置 **30 秒** | 自动循环睡觉，单击唤醒 |
| **右键** | 菜单：关机 / 重启 / 切换动作 / 取消 |

> 关机/重启：先播放一次「挥刀告别」，再弹出系统确认框；确认后执行
> `shutdown /s /t 1`（关机）或 `shutdown /r /t 1`（重启）。

---

## 四、任务三（可选）：PyInstaller 打包成单文件 exe

```bash
pip install pyinstaller
pyinstaller --noconfirm --onefile --windowed ^
    --add-data "output_transparent;output_transparent" ^
    --name DesktopPet ^
    desktop_pet.py
```

参数说明：
- `--onefile`：打包成单个 exe；
- `--windowed`：无控制台窗口（桌宠程序不需要）；
- `--add-data "output_transparent;output_transparent"`：把透明素材一起打进 exe
  （分号 `;` 为 Windows 分隔符；Linux/macOS 用 `:`）；
- 打包后 exe 在 `dist/DesktopPet.exe`，运行时需同级携带 `output_transparent/`
  （--add-data 已内嵌则无需额外携带）。

> 提示：`remove_bg.py` 不必打进 exe（它只在准备素材时跑一次）。
> 如果希望在 exe 内用代码动态定位素材，可把 `DEFAULT_ASSETS` 改为
> `os.path.join(getattr(sys, '_MEIPASS', os.path.dirname(__file__)), 'output_transparent')`。

---

## 常见问题

- **宠物是黑块/不透明？** 确认 PNG 序列由 `remove_bg.py` 生成（MP4 本身无透明通道，
  桌宠只认 `output_transparent/` 下的透明 PNG）。
- **rembg 下载模型很慢/失败？** 挂代理或手动放置模型到 `~/.u2net/`，再重跑。
- **透明边缘有残留？** U-2-Net 对毛发边缘较好；若需更干净，可换 `rembg` 的
  `u2net_human_seg` / `isnet-general-use` 等模型（改 `remove()` 的 `session` 参数）。
- **想要 GIF/WebM 而不是 PNG 序列？** 任务一也可直接输出透明视频（如 `ffmpeg` 的
  `qtrle`/WebM alpha），但 PyQt5 透明播放以 PNG 序列最稳，故默认采用 PNG 序列。
