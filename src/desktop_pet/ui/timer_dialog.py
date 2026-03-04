import platform
from ctypes import c_void_p
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame, QGraphicsDropShadowEffect, QSlider, QSpinBox
from PyQt6.QtCore import Qt, pyqtSignal, QPoint, QEasingCurve, QPropertyAnimation
from PyQt6.QtGui import QColor, QFont
IS_MACOS = platform.system() == "Darwin"
if IS_MACOS:
    try:
        import objc
        from Cocoa import (
            NSWindowCollectionBehaviorCanJoinAllSpaces,
            NSWindowCollectionBehaviorFullScreenAuxiliary,
            NSWindowCollectionBehaviorMoveToActiveSpace,
            NSWindowCollectionBehaviorStationary,
        )
    except ImportError:
        IS_MACOS = False

class TimerDialog(QWidget):
    timer_set = pyqtSignal(int) # duration in minutes
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFixedSize(280, 220)
        
        # Shadow
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(0, 0, 0, 60))
        shadow.setOffset(0, 5)
        self.setGraphicsEffect(shadow)
        
        # Layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Frame
        self.frame = QFrame(self)
        self.frame.setStyleSheet("""
            QFrame {
                background-color: rgba(255, 255, 255, 0.95);
                border-radius: 16px;
                border: 1px solid rgba(255, 255, 255, 0.6);
            }
        """)
        layout.addWidget(self.frame)
        
        # Inner Layout
        self.content_layout = QVBoxLayout(self.frame)
        self.content_layout.setContentsMargins(20, 20, 20, 20)
        
        # Title
        title = QLabel("专注计时器 (Pomodoro)")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("""
            font-family: 'Microsoft YaHei';
            font-size: 16px;
            font-weight: bold;
            color: #333;
            margin-bottom: 10px;
        """)
        self.content_layout.addWidget(title)
        
        # Controls Layout
        controls_layout = QHBoxLayout()
        
        # SpinBox
        self.spin_box = QSpinBox()
        self.spin_box.setRange(1, 600)
        self.spin_box.setValue(25)
        self.spin_box.setSuffix(" min")
        self.spin_box.setFixedWidth(100)
        self.spin_box.setStyleSheet("""
            QSpinBox {
                border: 1px solid #ddd;
                border-radius: 6px;
                padding: 5px;
                font-size: 14px;
                background: white;
                color: #333;
                selection-background-color: #009688;
                selection-color: white;
                font-weight: bold;
            }
        """)
        controls_layout.addWidget(self.spin_box)
        
        self.content_layout.addLayout(controls_layout)
        
        # Slider
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(1, 120) # Slider keeps 120 max for fine control, spinbox allows more
        self.slider.setValue(25)
        self.slider.setStyleSheet("""
            QSlider::groove:horizontal {
                border: 1px solid #ddd;
                height: 8px;
                background: #f0f0f0;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: #009688;
                border: 1px solid #009688;
                width: 18px;
                height: 18px;
                margin: -5px 0;
                border-radius: 9px;
            }
        """)
        self.slider.valueChanged.connect(self.spin_box.setValue)
        self.spin_box.valueChanged.connect(self.slider.setValue)
        self.content_layout.addWidget(self.slider)
        
        # Description
        self.desc_label = QLabel("霍霍将监督你专注工作！")
        self.desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.desc_label.setStyleSheet("color: #666; font-size: 12px; margin-top: 5px;")
        self.content_layout.addWidget(self.desc_label)
        
        self.content_layout.addStretch()
        
        # Buttons
        btn_layout = QHBoxLayout()
        
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #f5f5f5;
                color: #666;
                border: none;
                border-radius: 8px;
                padding: 8px 15px;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #e0e0e0;
            }
        """)
        self.btn_cancel.clicked.connect(self.close)
        
        self.btn_start = QPushButton("开始专注")
        self.btn_start.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_start.setStyleSheet("""
            QPushButton {
                background-color: #009688;
                color: white;
                border: none;
                border-radius: 8px;
                padding: 8px 15px;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #00796b;
            }
        """)
        self.btn_start.clicked.connect(self._on_start)
        
        btn_layout.addWidget(self.btn_cancel)
        btn_layout.addWidget(self.btn_start)
        self.content_layout.addLayout(btn_layout)
        
        # Drag Logic
        self.is_dragging = False
        self.drag_start_pos = QPoint()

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
                if hasattr(ns_window, "setHidesOnDeactivate_"):
                    ns_window.setHidesOnDeactivate_(False)
        except Exception as e:
            print(f"Failed to apply macOS tweaks to timer dialog: {e}")

    def _on_start(self):
        minutes = self.spin_box.value()
        self.timer_set.emit(minutes)
        self.close()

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
