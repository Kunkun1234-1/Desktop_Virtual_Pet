#!/bin/bash
# ============================================================
# macOS 开机自启 — 安装 / 卸载
# 用法:
#   bash scripts/setup_autostart.sh --install    # 注册开机自启
#   bash scripts/setup_autostart.sh --uninstall  # 取消开机自启
# ============================================================
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PLIST_NAME="com.aipetbuddy.desktop-pet"
PLIST_DIR="$HOME/Library/LaunchAgents"
PLIST_PATH="$PLIST_DIR/$PLIST_NAME.plist"
START_COMMAND="$PROJECT_DIR/start.command"

install_agent() {
    echo "📦 安装开机自启..."

    if [[ ! -f "$START_COMMAND" ]]; then
        echo "❌ 找不到启动脚本: $START_COMMAND"
        exit 1
    fi

    mkdir -p "$PLIST_DIR"

    cat > "$PLIST_PATH" << PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$PLIST_NAME</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/bash</string>
        <string>$START_COMMAND</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$PROJECT_DIR</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <false/>
    <key>StandardOutPath</key>
    <string>$PROJECT_DIR/logs/autostart.log</string>
    <key>StandardErrorPath</key>
    <string>$PROJECT_DIR/logs/autostart_error.log</string>
</dict>
</plist>
PLIST

    # 创建日志目录
    mkdir -p "$PROJECT_DIR/logs"

    # 加载 LaunchAgent
    launchctl unload "$PLIST_PATH" 2>/dev/null || true
    launchctl load "$PLIST_PATH"

    echo ""
    echo "✅ 开机自启已安装!"
    echo "   配置文件: $PLIST_PATH"
    echo "   日志目录: $PROJECT_DIR/logs/"
    echo ""
    echo "   下次登录时 AI Pet Buddy 将自动启动。"
    echo "   如需立即启动: bash $START_COMMAND"
    echo "   如需卸载: bash $0 --uninstall"
    echo ""
}

uninstall_agent() {
    echo "🗑️  卸载开机自启..."

    if [[ -f "$PLIST_PATH" ]]; then
        launchctl unload "$PLIST_PATH" 2>/dev/null || true
        rm -f "$PLIST_PATH"
        echo "✅ 开机自启已卸载: $PLIST_PATH"
    else
        echo "ℹ️  未找到配置文件，无需卸载。"
    fi
    echo ""
}

# ---- 主逻辑 ----
case "${1:-}" in
    --install|-i)
        install_agent
        ;;
    --uninstall|-u)
        uninstall_agent
        ;;
    *)
        echo "用法:"
        echo "  bash $0 --install     # 注册开机自启"
        echo "  bash $0 --uninstall   # 取消开机自启"
        exit 1
        ;;
esac
