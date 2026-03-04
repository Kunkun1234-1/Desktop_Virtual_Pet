#!/bin/bash
# ============================================================
# AI Pet Buddy — 一键启动脚本
# macOS 双击 .command 文件即可运行
# ============================================================
set -euo pipefail

# ---- 定位项目目录 ----
PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$PROJECT_DIR"

echo "🐱 AI Pet Buddy 启动中..."
echo "   项目目录: $PROJECT_DIR"

# ---- 检查并激活虚拟环境 ----
VENV_ACTIVATE="$PROJECT_DIR/.venv/bin/activate"
if [[ ! -f "$VENV_ACTIVATE" ]]; then
    echo "❌ 找不到虚拟环境: $VENV_ACTIVATE"
    echo "   请先运行: python3 -m venv .venv && pip install -r requirements.txt"
    echo ""
    echo "按任意键退出..."
    read -n 1
    exit 1
fi

source "$VENV_ACTIVATE"
echo "✅ 虚拟环境已激活"

# ---- 设置环境变量 ----
export PYTHONPATH="$PROJECT_DIR/src${PYTHONPATH:+:$PYTHONPATH}"
export QTWEBENGINE_DISABLE_SANDBOX=1

# macOS MPS fallback for PyTorch
if [[ "$(uname)" == "Darwin" ]]; then
    export PYTORCH_ENABLE_MPS_FALLBACK=1
fi

# ---- 启动应用 (cli.py 自动管理语音服务 + UI) ----
echo "🚀 正在启动..."
python -m desktop_pet
EXIT_CODE=$?

if [[ $EXIT_CODE -ne 0 ]]; then
    echo ""
    echo "⚠️  应用退出，退出码: $EXIT_CODE"
    echo "按任意键关闭..."
    read -n 1
fi

exit $EXIT_CODE
