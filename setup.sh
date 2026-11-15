#!/usr/bin/env bash
# 一键安装翻译流水线依赖：BabelDOC + waygate-qoder(qoc) + stream 补丁
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$HOME/.local/bin:/usr/local/bin:$PATH"

echo "==> 1/4 检查 uv"
command -v uv >/dev/null || { echo "安装 uv..."; curl -LsSf https://astral.sh/uv/install.sh | sh; export PATH="$HOME/.local/bin:$PATH"; }

echo "==> 2/4 安装 BabelDOC（Python 3.12）"
uv tool install --python 3.12 BabelDOC || echo "（已安装则跳过）"
BD_PY="$HOME/.local/share/uv/tools/babeldoc/bin/python"

echo "==> 3/4 安装 waygate-qoder（qoc，Qoder 直连反代）"
command -v npm >/dev/null || { echo "需要 Node.js≥20，请先安装 Node"; exit 1; }
npm i -g waygate-qoder || echo "（已安装则跳过）"

echo "==> 4/4 应用 BabelDOC stream=False 补丁"
"$BD_PY" "$DIR/apply_babeldoc_patch.py"

cat <<'EOF'

==> 安装完成。接下来：
  1. 配置 API：  cp .env.example .env  并填写（推荐 qoc 方案）
  2. Qoder 登录： qoc login        （浏览器选账号授权）
  3. 起反代：     qoc --port 8789  （后台运行）
  4. 翻译：       ./translate.sh /path/to/paper.pdf --qps 16

布局模型/字体首次运行自动从 hf-mirror / modelscope 下载（国内可达）。
EOF