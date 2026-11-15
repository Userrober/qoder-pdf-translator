#!/usr/bin/env bash
# PDF 双语翻译一键入口。用法: ./translate.sh /path/to/paper.pdf [--out DIR] [--model qwen-max] ...
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$HOME/.local/share/uv/tools/babeldoc/bin/python"
if [[ ! -x "$PY" ]]; then
  echo "[setup] 未找到 BabelDOC venv，正在安装..." >&2
  uv tool install --python 3.12 BabelDOC >&2
fi
exec "$PY" "$DIR/translate_pdf.py" "$@"