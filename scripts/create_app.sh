#!/bin/bash
# ============================================================
# 生成 macOS .app 应用 — 可拖到 Dock / 应用程序
# 用法: bash scripts/create_app.sh
#
# 核心: 使用编译的 C 二进制作为 app 入口（非 shell 脚本）
#       确保 macOS TCC 能正确将屏幕录制/麦克风等权限绑定到本 app
# ============================================================
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_NAME="AI Pet Buddy"
APP_DIR="$PROJECT_DIR/dist/$APP_NAME.app"
ICON_SRC="$PROJECT_DIR/assets/app_icon.icns"

echo "🔨 正在生成 $APP_NAME.app ..."

# ---- 清理旧版本 ----
rm -rf "$APP_DIR"

# ---- 创建 .app 目录结构 ----
mkdir -p "$APP_DIR/Contents/MacOS"
mkdir -p "$APP_DIR/Contents/Resources"

# ---- 创建启动 shell 脚本 (被 C wrapper 调用) ----
cat > "$APP_DIR/Contents/MacOS/launcher.sh" << 'LAUNCHER'
#!/bin/bash
# AI Pet Buddy — 内部启动脚本 (由编译后的 C wrapper 调用)

# 定位项目目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# 情况1: dist/AI Pet Buddy.app/Contents/MacOS/ → 项目根为 ../../..
CANDIDATE="$(cd "$SCRIPT_DIR/../../.." 2>/dev/null && pwd)"
if [[ -f "$CANDIDATE/start.command" ]]; then
    PROJECT_DIR="$CANDIDATE"
else
    # 情况2: app 被复制到别处，读取嵌入的项目路径
    EMBEDDED_PATH="$SCRIPT_DIR/../Resources/project_path.txt"
    if [[ -f "$EMBEDDED_PATH" ]]; then
        PROJECT_DIR="$(cat "$EMBEDDED_PATH")"
    else
        osascript -e 'display dialog "找不到 AI Pet Buddy 项目目录。\n请重新运行 create_app.sh 生成应用。" buttons {"OK"} default button 1 with icon stop with title "AI Pet Buddy"'
        exit 1
    fi
fi

# 检查项目目录有效性
if [[ ! -d "$PROJECT_DIR/src/desktop_pet" ]]; then
    osascript -e "display dialog \"项目目录无效: $PROJECT_DIR\n找不到 src/desktop_pet\" buttons {\"OK\"} default button 1 with icon stop with title \"AI Pet Buddy\""
    exit 1
fi

cd "$PROJECT_DIR"

# ---- 定位 Python ----
REAL_PYTHON="$(readlink -f "$PROJECT_DIR/.venv/bin/python" 2>/dev/null)"
if [[ -z "$REAL_PYTHON" || ! -f "$REAL_PYTHON" ]]; then
    LINK="$(readlink "$PROJECT_DIR/.venv/bin/python" 2>/dev/null)"
    if [[ -n "$LINK" ]]; then
        if [[ "$LINK" = /* ]]; then
            REAL_PYTHON="$LINK"
        else
            REAL_PYTHON="$PROJECT_DIR/.venv/bin/$LINK"
            REAL_PYTHON="$(cd "$(dirname "$REAL_PYTHON")" && pwd)/$(basename "$REAL_PYTHON")"
        fi
        LINK2="$(readlink "$REAL_PYTHON" 2>/dev/null)"
        if [[ -n "$LINK2" ]]; then
            if [[ "$LINK2" = /* ]]; then
                REAL_PYTHON="$LINK2"
            else
                REAL_PYTHON="$(cd "$(dirname "$REAL_PYTHON")" && pwd)/$LINK2"
            fi
        fi
    fi
fi
if [[ -z "$REAL_PYTHON" || ! -f "$REAL_PYTHON" ]]; then
    for p in /opt/homebrew/opt/python@3.13/bin/python3.13 \
             /opt/homebrew/bin/python3 \
             /usr/local/bin/python3 \
             /Library/Frameworks/Python.framework/Versions/3.13/bin/python3; do
        if [[ -f "$p" ]]; then REAL_PYTHON="$p"; break; fi
    done
fi
if [[ -z "$REAL_PYTHON" || ! -f "$REAL_PYTHON" ]]; then
    osascript -e 'display dialog "找不到 Python 3\n请先安装 Python。" buttons {"OK"} default button 1 with icon stop with title "AI Pet Buddy"'
    exit 1
fi

# ---- Python 版本检测 ----
PY_VER="$("$REAL_PYTHON" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>/dev/null || echo "3.13")"

# 设置环境变量
SITE_PACKAGES="$PROJECT_DIR/.venv/lib/python${PY_VER}/site-packages"
export PYTHONPATH="$PROJECT_DIR/src:$SITE_PACKAGES${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONNOUSERSITE=1
export QTWEBENGINE_DISABLE_SANDBOX=1
export PYTORCH_ENABLE_MPS_FALLBACK=1

# 日志
LOG_DIR="$PROJECT_DIR/logs"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/app_$(date +%Y%m%d_%H%M%S).log"

# ---- 启动应用 ----
"$REAL_PYTHON" -m desktop_pet >> "$LOG_FILE" 2>&1
EXIT_CODE=$?
if [[ $EXIT_CODE -ne 0 ]]; then
    ERROR_MSG=$(tail -5 "$LOG_FILE" 2>/dev/null | head -3)
    osascript -e "display dialog \"AI Pet Buddy 启动失败 (代码: $EXIT_CODE)\n\n$ERROR_MSG\n\n请查看日志: $LOG_FILE\" buttons {\"OK\"} default button 1 with icon stop with title \"AI Pet Buddy\"" 2>/dev/null
    exit $EXIT_CODE
fi
LAUNCHER

chmod +x "$APP_DIR/Contents/MacOS/launcher.sh"

# ---- 编译 C 二进制 wrapper ----
# macOS TCC (屏幕录制、麦克风等权限) 要求 .app 的主执行文件是真正的 Mach-O 二进制
# 而不是 shell 脚本。否则 TCC 无法将权限正确关联到 app bundle。
# 这个 C wrapper 的作用就是 execv launcher.sh，让 macOS 认为 .app 是一个
# 正规的 Cocoa 应用，TCC 权限可以正确传递到子进程。
echo "🔧 正在编译原生 launcher..."

cat > /tmp/aipb_launcher.m << 'OBJC_SRC'
#import <Foundation/Foundation.h>
#import <AppKit/AppKit.h>
#include <unistd.h>
#include <libgen.h>
#include <string.h>

int main(int argc, char *argv[]) {
    @autoreleasepool {
        // Get the directory of this binary
        char exe_path[4096];
        uint32_t size = sizeof(exe_path);
        _NSGetExecutablePath(exe_path, &size);
        
        char *dir = dirname(exe_path);
        
        // Build path to launcher.sh
        char script_path[4096];
        snprintf(script_path, sizeof(script_path), "%s/launcher.sh", dir);
        
        // Execute the shell script — this replaces the current process
        // but macOS TCC still sees the original Mach-O binary as the
        // "responsible process" for permission purposes
        char *args[] = {"/bin/bash", script_path, NULL};
        execv("/bin/bash", args);
        
        // If execv fails
        perror("execv failed");
        return 1;
    }
}
OBJC_SRC

# 编译为通用二进制 (arm64 + x86_64)
clang -framework Foundation -framework AppKit \
      -arch arm64 -arch x86_64 \
      -o "$APP_DIR/Contents/MacOS/$APP_NAME" \
      /tmp/aipb_launcher.m

rm -f /tmp/aipb_launcher.m
echo "✅ 原生 launcher 已编译"

# ---- 嵌入项目路径 ----
echo "$PROJECT_DIR" > "$APP_DIR/Contents/Resources/project_path.txt"

# ---- 创建 Info.plist ----
cat > "$APP_DIR/Contents/Info.plist" << PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>$APP_NAME</string>
    <key>CFBundleDisplayName</key>
    <string>$APP_NAME</string>
    <key>CFBundleIdentifier</key>
    <string>com.aipetbuddy.desktop-pet</string>
    <key>CFBundleVersion</key>
    <string>1.0.0</string>
    <key>CFBundleShortVersionString</key>
    <string>1.0.0</string>
    <key>CFBundleExecutable</key>
    <string>$APP_NAME</string>
    <key>CFBundleIconFile</key>
    <string>app_icon</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>LSMinimumSystemVersion</key>
    <string>12.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>NSDocumentsFolderUsageDescription</key>
    <string>AI Pet Buddy 需要访问文档文件夹来读取项目源代码和配置文件</string>
    <key>NSMicrophoneUsageDescription</key>
    <string>AI Pet Buddy 需要麦克风来进行语音交互</string>
    <key>NSScreenCaptureUsageDescription</key>
    <string>AI Pet Buddy 需要屏幕录制权限来进行截屏分析</string>
</dict>
</plist>
PLIST

# ---- 复制图标 ----
if [[ -f "$ICON_SRC" ]]; then
    cp "$ICON_SRC" "$APP_DIR/Contents/Resources/app_icon.icns"
    echo "✅ 图标已设置"
else
    echo "⚠️  未找到图标文件: $ICON_SRC (应用将使用默认图标)"
fi

echo ""
# ---- 签名应用 ----
echo "🔏 正在对应用进行签名..."
codesign --force --deep --sign - "$APP_DIR" || echo "⚠️ 签名失败 (但这可能不影响运行)"

echo "✅ 生成成功: $APP_DIR"
echo ""
echo "使用方法:"
echo "  1. 双击 dist/AI Pet Buddy.app 即可启动"
echo "  2. 拖到 Dock 栏方便快速启动"
echo "  3. 复制到 /Applications/:"
echo "     cp -r \"$APP_DIR\" /Applications/"
echo ""
