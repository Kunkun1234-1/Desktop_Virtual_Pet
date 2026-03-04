import sys
import os

try:
    from .utils.path_utils import get_app_path
except ImportError:
    def get_app_path():
        if hasattr(sys, "_MEIPASS"):
            return sys._MEIPASS
        else:
            return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 设置项目根目录（支持打包和开发环境）
PROJECT_ROOT = get_app_path()
try:
    os.chdir(PROJECT_ROOT)
    print(f"Working directory set to: {PROJECT_ROOT}")
except Exception as e:
    print(f"Warning: Could not change to project root: {e}")

if sys.platform == "darwin":
    os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

from PyQt6.QtWidgets import QApplication
from .ui.window import PetWindow

def main():
    print("🚀 AI Pet Buddy 启动中...")
    
    try:
        # macOS Specific: Prevent "Reopen windows?" crash dialog by clearing saved state
        app = QApplication(sys.argv)
        app.setApplicationName("Desktop Pet")
        app.setApplicationDisplayName("Desktop Pet")
        print("✅ Qt应用初始化成功")
    except Exception as e:
        print(f"❌ Qt应用初始化失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    # macOS Specific: Hide from Dock and Menu Bar (Accessory Mode)
    if sys.platform == "darwin":
        try:
            from AppKit import NSApplication, NSApplicationActivationPolicyAccessory
            # Set policy AFTER QApplication creation to ensure it overrides Qt defaults
            NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
            print("Successfully set macOS activation policy to Accessory.")
        except ImportError:
            print("Warning: PyObjC not installed. App will appear in Dock/Menu bar.")
        except Exception as e:
            print(f"Error setting activation policy: {e}")

    # Prevent app from quitting when the last window is closed
    # This is essential for desktop pets/system tray apps where windows (like chat, settings) 
    # might be closed while the pet itself is still running (or in sleep mode/hidden).
    app.setQuitOnLastWindowClosed(False)
    
    try:
        # Create and show the pet window
        print("🐱 创建宠物窗口...")
        window = PetWindow()
        print("✅ 宠物窗口创建成功")
        
        print("📱 显示宠物窗口...")
        window.show()
        print("✅ 宠物窗口显示成功")
        
        print("🎯 进入事件循环...")
        sys.exit(app.exec())
    except Exception as e:
        print(f"❌ 应用运行失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
