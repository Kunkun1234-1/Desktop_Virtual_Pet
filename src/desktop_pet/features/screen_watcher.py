"""
ScreenWatcher — 后台定时截屏缓存，为屏幕感知功能提供最新帧。
"""
from PyQt6.QtCore import QObject, QTimer
from ..utils.screen_capture import ScreenCapture
from ..core.config import ConfigManager


class ScreenWatcher(QObject):
    """Periodically captures the screen and caches the latest frame."""

    INTERVAL_MS = 5000  # 5 seconds

    def __init__(self, parent=None):
        super().__init__(parent)
        self.config = ConfigManager()
        self._latest_frame = None
        self._fail_count = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._capture)

        # Auto-start if config says enabled
        if self.config.get("screen_awareness_enabled", False):
            self.start()

    # ------ Public API ------

    def set_enabled(self, enabled: bool):
        """Toggle screen awareness on/off."""
        print(f"👁️ ScreenWatcher: set_enabled({enabled})")
        self.config.set("screen_awareness_enabled", enabled)
        if enabled:
            self.start()
        else:
            self.stop()

    def is_enabled(self) -> bool:
        return self.config.get("screen_awareness_enabled", False)

    def start(self):
        if not self._timer.isActive():
            print("👁️ ScreenWatcher: 已启动 (每5秒截屏)")
            self._capture()  # immediate first capture
            self._timer.start(self.INTERVAL_MS)
        else:
            print("👁️ ScreenWatcher:Timer already active")

    def stop(self):
        if self._timer.isActive():
            print("👁️ ScreenWatcher: 已停止")
            self._timer.stop()
            self._latest_frame = None

    def get_latest_frame(self):
        """Return the latest cached PIL Image, or None."""
        return self._latest_frame

    # ------ Internal ------

    def _capture(self):
        try:
            frame = ScreenCapture.capture_silent()
            if frame is not None:
                # Explicitly close old frame to release memory
                old_frame = self._latest_frame
                self._latest_frame = frame
                if old_frame is not None:
                    try:
                        old_frame.close()
                    except Exception:
                        pass
                    del old_frame
                # Reset fail counter on success
                self._fail_count = 0
            else:
                self._fail_count += 1
                if self._fail_count <= 3 or self._fail_count % 12 == 0:
                    print(f"👁️ ScreenWatcher: Capture failed (None) [count={self._fail_count}]")
                # After 6 consecutive failures (30s), pause to avoid wasting resources
                if self._fail_count >= 6 and self._timer.isActive():
                    print("👁️ ScreenWatcher: Too many failures, pausing. "
                          "Will retry in 60s. Please grant Screen Recording permission.")
                    self._timer.stop()
                    QTimer.singleShot(60000, self._retry_after_pause)
        except Exception as e:
            self._fail_count += 1
            print(f"👁️ ScreenWatcher capture error: {e}")
            if self._fail_count >= 6 and self._timer.isActive():
                print("👁️ ScreenWatcher: Too many errors, pausing. Will retry in 60s.")
                self._timer.stop()
                QTimer.singleShot(60000, self._retry_after_pause)

    def _retry_after_pause(self):
        """Retry after a pause period. Reset fail counter and restart timer."""
        print("👁️ ScreenWatcher: Retrying after pause...")
        self._fail_count = 0
        if not self._timer.isActive():
            self._timer.start(self.INTERVAL_MS)
