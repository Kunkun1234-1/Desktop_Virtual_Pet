from PyQt6.QtWidgets import QWidget, QLCDNumber, QVBoxLayout, QGraphicsDropShadowEffect
from PyQt6.QtGui import QPalette, QColor
from PyQt6.QtCore import Qt, QTime, QPoint
import platform
from ctypes import c_void_p

IS_MACOS = platform.system() == "Darwin"
if IS_MACOS:
    try:
        import objc
        from Cocoa import (
            NSWindowStyleMaskNonactivatingPanel,
            NSWindowCollectionBehaviorCanJoinAllSpaces,
            NSWindowCollectionBehaviorFullScreenAuxiliary,
            NSWindowCollectionBehaviorMoveToActiveSpace,
            NSWindowCollectionBehaviorStationary,
        )
    except ImportError:
        pass

class DigitalClockWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        
        # Frameless and translucent
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        
        # Dragging state
        self.is_dragging = False
        self.drag_start_pos = QPoint()
        
        # Layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # LCD Number
        self.lcd = QLCDNumber(self)
        self.lcd.setDigitCount(8) # HH:MM:SS
        self.lcd.setSegmentStyle(QLCDNumber.SegmentStyle.Flat)
        
        # Style
        # Black background, White text (segments)
        # QLCDNumber uses palette for colors
        palette = self.lcd.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(0, 0, 0)) # Background
        palette.setColor(QPalette.ColorRole.WindowText, QColor(255, 255, 255)) # Text/Segments
        palette.setColor(QPalette.ColorRole.Light, QColor(0, 0, 0, 0)) # Hide 3D effect
        palette.setColor(QPalette.ColorRole.Dark, QColor(0, 0, 0, 0))
        self.lcd.setPalette(palette)
        
        # Additional styling via StyleSheet to enforce background
        self.lcd.setStyleSheet("""
            QLCDNumber {
                background-color: black;
                border: 2px solid #333;
                border-radius: 10px;
                color: white;
            }
        """)
        
        # Shadow
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(15)
        shadow.setColor(QColor(0, 0, 0, 150))
        shadow.setOffset(0, 5)
        self.setGraphicsEffect(shadow)
        
        layout.addWidget(self.lcd)
        
        self.setFixedSize(220, 80)
        
    def showEvent(self, event):
        super().showEvent(event)
        self._apply_macos_tweaks()
        
    def _apply_macos_tweaks(self):
        if not IS_MACOS: return
        try:
            ns_view = objc.objc_object(c_void_p=int(self.winId()))
            ns_window = ns_view.window()
            if not ns_window: return
            
            # 1. Level = 25 (Floating/Status)
            ns_window.setLevel_(25)
            try:
                import Quartz
                ns_window.setLevel_(Quartz.CGShieldingWindowLevel() + 1)
            except Exception:
                pass
            
            # 2. Collection Behavior (All Spaces)
            try:
                ns_window.setCollectionBehavior_(
                    NSWindowCollectionBehaviorCanJoinAllSpaces
                    | NSWindowCollectionBehaviorFullScreenAuxiliary
                    | NSWindowCollectionBehaviorMoveToActiveSpace
                    | NSWindowCollectionBehaviorStationary
                )
            except Exception:
                ns_window.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces)
            
            # 3. Non-activating panel mask
            mask = ns_window.styleMask()
            ns_window.setStyleMask_(mask | NSWindowStyleMaskNonactivatingPanel)
            
            # 4. Do not hide on deactivate
            if hasattr(ns_window, 'setHidesOnDeactivate_'):
                ns_window.setHidesOnDeactivate_(False)
                
        except Exception as e:
            print(f"Error applying macOS tweaks to DigitalClock: {e}")

    def set_time(self, seconds):
        # Format seconds to HH:MM:SS
        m, s = divmod(seconds, 60)
        h, m = divmod(m, 60)
        
        time_str = f"{h:02d}:{m:02d}:{s:02d}"
        self.lcd.display(time_str)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_dragging = True
            self.drag_start_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.is_dragging and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_start_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_dragging = False
            event.accept()
