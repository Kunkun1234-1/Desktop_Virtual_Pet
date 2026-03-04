import platform
from ctypes import c_void_p
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame, QGraphicsDropShadowEffect, QLCDNumber
from PyQt6.QtCore import Qt, pyqtSignal, QPoint, QTimer, pyqtSlot
from PyQt6.QtGui import QColor, QFont, QIcon, QPalette

IS_MACOS = platform.system() == "Darwin"
if IS_MACOS:
    try:
        import objc
        from Cocoa import (
            NSWindowCollectionBehaviorCanJoinAllSpaces,
            NSWindowCollectionBehaviorFullScreenAuxiliary,
            NSWindowCollectionBehaviorMoveToActiveSpace,
            NSWindowCollectionBehaviorStationary,
            NSWindowStyleMaskNonactivatingPanel,
        )
    except ImportError:
        IS_MACOS = False

class TimerStatusWindow(QWidget):
    pause_requested = pyqtSignal()
    resume_requested = pyqtSignal()
    stop_requested = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.Tool | 
            Qt.WindowType.WindowStaysOnTopHint | 
            Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        
        # Adjust size to be compact
        self.setFixedSize(220, 90)
        
        self.is_paused = False
        self.is_hovering = False
        
        # Shadow
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(15)
        shadow.setColor(QColor(0, 0, 0, 150))
        shadow.setOffset(0, 5)
        self.setGraphicsEffect(shadow)
        
        # Layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Main Container
        self.container = QFrame(self)
        self.container.setStyleSheet("""
            QFrame {
                background-color: black;
                border: 2px solid #333;
                border-radius: 10px;
            }
        """)
        layout.addWidget(self.container)
        
        # Inner Layout
        self.content_layout = QVBoxLayout(self.container)
        self.content_layout.setContentsMargins(10, 5, 10, 5)
        self.content_layout.setSpacing(0)
        
        # LCD Time Display
        self.lcd = QLCDNumber(self)
        self.lcd.setDigitCount(8) # HH:MM:SS
        self.lcd.setSegmentStyle(QLCDNumber.SegmentStyle.Flat)
        self.lcd.setStyleSheet("""
            QLCDNumber {
                border: none;
                color: white;
            }
        """)
        
        # LCD Palette
        palette = self.lcd.palette()
        palette.setColor(QPalette.ColorRole.WindowText, QColor(255, 255, 255))
        palette.setColor(QPalette.ColorRole.Window, QColor(0, 0, 0, 0))
        self.lcd.setPalette(palette)
        
        self.content_layout.addWidget(self.lcd)
        
        # Controls Layout (Initially Hidden or Subtle)
        self.controls_widget = QWidget()
        self.controls_layout = QHBoxLayout(self.controls_widget)
        self.controls_layout.setContentsMargins(0, 0, 0, 0)
        self.controls_layout.setSpacing(20)
        self.controls_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # Button Style
        btn_style = """
            QPushButton {
                background-color: transparent;
                color: #888;
                border: 1px solid #444;
                border-radius: 4px;
                padding: 2px 10px;
                font-size: 10px;
                font-family: Arial;
            }
            QPushButton:hover {
                color: white;
                border-color: #666;
                background-color: #222;
            }
        """
        
        # Pause/Resume Button
        self.pause_btn = QPushButton("PAUSE")
        self.pause_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pause_btn.setStyleSheet(btn_style)
        self.pause_btn.clicked.connect(self._toggle_pause)
        self.controls_layout.addWidget(self.pause_btn)
        
        # Stop Button
        self.stop_btn = QPushButton("STOP")
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_btn.setStyleSheet(btn_style.replace("hover {", "hover { color: #ff5555; border-color: #ff5555;"))
        self.stop_btn.clicked.connect(self._on_stop)
        self.controls_layout.addWidget(self.stop_btn)
        
        self.content_layout.addWidget(self.controls_widget)
        
        # Dragging support
        self.is_dragging = False
        self.drag_start_pos = QPoint()

    @pyqtSlot(int)
    def update_time(self, remaining_seconds):
        m, s = divmod(remaining_seconds, 60)
        h, m = divmod(m, 60)
        
        time_str = f"{h:02d}:{m:02d}:{s:02d}"
        self.lcd.display(time_str)
        
    def _toggle_pause(self):
        if self.is_paused:
            self.resume_requested.emit()
            self.pause_btn.setText("PAUSE")
            self.lcd.setStyleSheet("QLCDNumber { border: none; color: white; }")
        else:
            self.pause_requested.emit()
            self.pause_btn.setText("RESUME")
            self.lcd.setStyleSheet("QLCDNumber { border: none; color: #888; }")
        self.is_paused = not self.is_paused
        
    def _on_stop(self):
        self.stop_requested.emit()
        self.close()

    def showEvent(self, event):
        super().showEvent(event)
        self._apply_macos_tweaks()

    def _apply_macos_tweaks(self):
        if not IS_MACOS:
            return
        try:
            ns_view = objc.objc_object(c_void_p=int(self.winId()))
            ns_window = ns_view.window()
            if ns_window:
                ns_window.setLevel_(25)
                try:
                    import Quartz
                    ns_window.setLevel_(Quartz.CGShieldingWindowLevel() + 1)
                except Exception:
                    pass
                try:
                    ns_window.setCollectionBehavior_(
                        NSWindowCollectionBehaviorCanJoinAllSpaces
                        | NSWindowCollectionBehaviorFullScreenAuxiliary
                        | NSWindowCollectionBehaviorMoveToActiveSpace
                        | NSWindowCollectionBehaviorStationary
                    )
                except Exception:
                    ns_window.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces)
                
                # Apply non-activating style
                mask = ns_window.styleMask()
                ns_window.setStyleMask_(mask | NSWindowStyleMaskNonactivatingPanel)
                    
                if hasattr(ns_window, "setHidesOnDeactivate_"):
                    ns_window.setHidesOnDeactivate_(False)
        except Exception as e:
            print(f"Failed to apply macOS tweaks to timer status: {e}")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_dragging = True
            self.drag_start_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.is_dragging:
            self.move(event.globalPosition().toPoint() - self.drag_start_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self.is_dragging = False
        
    def enterEvent(self, event):
        # Could show controls on hover if we wanted to hide them by default
        # self.controls_widget.show()
        super().enterEvent(event)

    def leaveEvent(self, event):
        # self.controls_widget.hide()
        super().leaveEvent(event)
