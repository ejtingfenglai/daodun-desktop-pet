#!/usr/bin/env bash
# ============================================================
#  刀盾狗桌宠 —— 把最新 C++ 版源码推送到 GitHub
#  目标仓库: https://github.com/ejtingfenglai/daodun-desktop-pet
#  用法: bash push.sh
# ============================================================
set -e
cd "$(dirname "$0")"

REPO="https://github.com/ejtingfenglai/daodun-desktop-pet.git"
BRANCH="main"

echo "==> 目标: $REPO ($BRANCH)"
echo "==> 本次推送内容:"
git init -q 2>/dev/null || true
git checkout -q -B "$BRANCH" 2>/dev/null || true
git add -A 2>/dev/null
git --no-pager diff --cached --name-only | sed 's/^/      /'

echo ""
echo "!! 注意: 将使用 --force 覆盖远端 $BRANCH 分支。"
echo "   远端现有的旧 python 版内容(60 个 diag_*.py、remove_bg*.py、"
echo "   docs/、output_transparent/ 等)会从 $BRANCH 分支移除。"
echo "   旧提交仍可通过 SHA (c59b5c38) 在 GitHub 上访问，不会真正丢失。"
echo ""
read -r -p "确认覆盖推送? [y/N] " ANS
case "$ANS" in
  y|Y) ;;
  *) echo "已取消，未做任何推送。"; exit 1;;
esac

git -c user.name="ejtingfenglai" \
    -c user.email="ejtingfenglai@users.noreply.github.com" \
    commit -q -m "v43 C++ 桌宠: 刀缝修复 + 缩放感知全档高清 + 内嵌材质与刀盾图标

- pet_ox.cpp: store_scale 缩放感知(0.5~1.0)、Bicubic 下采样、双缓冲重解码
- 重解码在途仲裁(redecode_req/redecode_done)，缩放拖拽不再撕裂
- 刀缝 4px 修补(patch_disk_frames/patch_blob_atlas)
- 内嵌 assets_blob + 刀盾图标(icon.rc)，单 exe 无外部依赖
- 附带 python 完整版 desktop_pet.py (v41) 源码存档" || true

git remote remove origin 2>/dev/null || true
git remote add origin "$REPO"

echo ""
echo "==> 推送中(若弹出 GitHub 登录框，请用你的账号授权)..."
git push -f origin "$BRANCH"

echo ""
echo "==> 完成: https://github.com/ejtingfenglai/daodun-desktop-pet"
