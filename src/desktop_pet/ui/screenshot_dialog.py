import sys
import platform
from ctypes import c_void_p
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QLabel, QTextEdit, 
                             QPushButton, QHBoxLayout, QWidget, QFrame, 
                             QGraphicsDropShadowEffect, QStackedWidget,
                             QSizePolicy, QScrollArea, QApplication)
from PyQt6.QtCore import Qt, pyqtSignal, QSize, QTimer, QPropertyAnimation, QEasingCurve, QRect, QRectF, QTime
from PyQt6.QtGui import QPixmap, QImage, QIcon, QColor, QFont, QPainter, QBrush, QPen, QPainterPath
from PIL import Image
from PIL.ImageQt import ImageQt
from ..core.config import ConfigManager

# macOS specific imports
IS_MACOS = platform.system() == "Darwin"
if IS_MACOS:
    try:
        import objc
        from Cocoa import NSWindow, NSWindowStyleMaskNonactivatingPanel, NSWindowCollectionBehaviorCanJoinAllSpaces, NSWindowCollectionBehaviorFullScreenAuxiliary, NSWindowCollectionBehaviorMoveToActiveSpace, NSApplication
    except ImportError:
        pass

class LightboxDialog(QDialog):
    """Full screen lightbox for viewing image."""
    def __init__(self, parent=None, pixmap=None):
        super().__init__(parent)
        self.pixmap = pixmap
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)
        
        # Full screen geometry
        if parent:
            screen = parent.screen()
            self.setGeometry(screen.availableGeometry())
        else:
            self.resize(800, 600)
            
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if self.pixmap:
            # Scale to fit screen with padding
            scaled = self.pixmap.scaled(self.size() * 0.9, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.image_label.setPixmap(scaled)
            
        layout.addWidget(self.image_label)
        
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setBrush(QColor(0, 0, 0, 200)) # Semi-transparent black
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRect(self.rect())
        
    def mousePressEvent(self, event):
        self.close()

class ThumbnailWidget(QWidget):
    clicked = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(100, 80) # Fixed thumbnail size
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pixmap = None
        self.is_loading = False
        
        # Loading animation
        self.loading_timer = QTimer(self)
        self.loading_timer.setInterval(50)
        self.loading_timer.timeout.connect(self._update_loading)
        self.loading_angle = 0
        
    def set_image(self, pixmap):
        self.pixmap = pixmap
        self.update()
        
    def set_loading(self, loading):
        self.is_loading = loading
        if loading:
            self.loading_timer.start()
        else:
            self.loading_timer.stop()
        self.update()
        
    def _update_loading(self):
        self.loading_angle = (self.loading_angle + 10) % 360
        self.update()
        
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Draw Background
        painter.setBrush(QColor(40, 40, 40))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(self.rect(), 8, 8)
        
        # Draw Image
        if self.pixmap:
            # Center crop or fit? Fit is better for preview.
            target_rect = QRect(2, 2, self.width()-4, self.height()-4)
            scaled = self.pixmap.scaled(target_rect.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            
            # Clip path for rounded corners
            path = QPainterPath()
            path.addRoundedRect(QRectF(target_rect), 6, 6)
            painter.setClipPath(path)
            
            # Draw centered
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)
            
            painter.setClipping(False)
            
        # Draw Loading Overlay
        if self.is_loading:
            painter.setBrush(QColor(0, 0, 0, 100))
            painter.drawRoundedRect(self.rect(), 8, 8)
            
            # Draw spinner
            pen = QPen(QColor(64, 158, 255))
            pen.setWidth(3)
            painter.setPen(pen)
            rect = QRect(self.width()//2 - 10, self.height()//2 - 10, 20, 20)
            painter.drawArc(rect, self.loading_angle * 16, 270 * 16)
            
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

class ScreenshotDialog(QDialog):
    analysis_requested = pyqtSignal(object, str) # image (PIL), prompt
    closed = pyqtSignal()
    model_toggle_requested = pyqtSignal()

    def __init__(self, parent=None, image=None):
        super().__init__(parent)
        self.image = image # PIL Image
        self.qimage_full = None # Keep reference for lightbox
        
        # 添加超时管理
        self.loading_timeout_timer = QTimer(self)
        self.loading_timeout_timer.setSingleShot(True)
        self.loading_timeout_timer.timeout.connect(self.on_loading_timeout)
        self.loading_start_time = None
        
        self.init_ui()
        
        # Fade animation
        self.fade_anim = QPropertyAnimation(self, b"windowOpacity")
        self.fade_anim.setDuration(500)
        self.fade_anim.setEasingCurve(QEasingCurve.Type.OutQuad)
        self.fade_anim.finished.connect(self._on_fade_finished)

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
                    ns_window.setCollectionBehavior_(
                        NSWindowCollectionBehaviorCanJoinAllSpaces
                        | NSWindowCollectionBehaviorFullScreenAuxiliary
                        | NSWindowCollectionBehaviorMoveToActiveSpace
                    )
                except Exception:
                    ns_window.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces)
                if hasattr(ns_window, "setHidesOnDeactivate_"):
                    ns_window.setHidesOnDeactivate_(False)
        except Exception as e:
            print(f"Failed to apply macOS tweaks to screenshot dialog: {e}")

    def init_ui(self):
        self.setWindowTitle("截屏分析 Pro (Screen Analysis Pro)")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose) # Ensure resources are freed
        self.resize(450, 600) # Slightly wider
        
        # Main Layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Container Frame (Dark Theme)
        self.frame = QFrame(self)
        self.frame.setStyleSheet("""
            QFrame {
                background-color: #1e1e1e;
                border-radius: 16px;
                border: 1px solid #333333;
            }
        """)
        
        # Shadow
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(0, 0, 0, 120))
        shadow.setOffset(0, 5)
        self.frame.setGraphicsEffect(shadow)
        
        layout.addWidget(self.frame)
        
        # Inner Layout
        inner_layout = QVBoxLayout(self.frame)
        inner_layout.setContentsMargins(15, 15, 15, 15)
        inner_layout.setSpacing(10)
        
        # --- Top Section: Thumbnail + Info ---
        top_layout = QHBoxLayout()
        top_layout.setSpacing(15)
        
        # 1. Thumbnail Widget (Left)
        self.thumbnail = ThumbnailWidget()
        self.thumbnail.clicked.connect(self.show_lightbox)
        top_layout.addWidget(self.thumbnail)
        
        # 2. Info / Header (Right)
        info_layout = QVBoxLayout()
        info_layout.setSpacing(5)
        
        # Title Row
        header_row = QHBoxLayout()
        title_label = QLabel("📸 截屏分析")
        title_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #eeeeee;")
        header_row.addWidget(title_label)
        header_row.addStretch()
        
        # Close Button
        close_btn = QPushButton("✕")
        close_btn.setFixedSize(24, 24)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                color: #888;
                font-size: 14px;
            }
            QPushButton:hover {
                color: #ff4d4f;
                background-color: rgba(255, 77, 79, 0.1);
                border-radius: 12px;
            }
        """)
        close_btn.clicked.connect(self.close_dialog)
        header_row.addWidget(close_btn)
        
        info_layout.addLayout(header_row)
        
        # Status Label
        self.status_label = QLabel("点击缩略图查看大图")
        self.status_label.setStyleSheet("color: #888; font-size: 12px;")
        info_layout.addWidget(self.status_label)
        
        info_layout.addStretch()
        top_layout.addLayout(info_layout)
        
        inner_layout.addLayout(top_layout)
        
        # Load Image
        if self.image:
            self.set_image(self.image)
            
        # Divider
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        line.setStyleSheet("background-color: #333; border: none; height: 1px;")
        inner_layout.addWidget(line)
        
        # --- Bottom Section: Content Area (Stack) ---
        self.stack = QStackedWidget()
        inner_layout.addWidget(self.stack, 1) # Ensure stack takes remaining space
        
        # Page 1: Input
        self.page_input = QWidget()
        input_layout = QVBoxLayout(self.page_input)
        input_layout.setContentsMargins(0, 0, 0, 0)
        
        # Quick Actions Grid
        quick_actions_layout = QHBoxLayout()
        quick_actions_layout.setSpacing(8)
        
        btn_fix = self.create_quick_action_btn("🛠️ 修复报错", "这是一段报错信息或代码，请分析问题原因并给出修复建议。")
        btn_explain = self.create_quick_action_btn("🤔 解释代码", "请详细解释图片中的代码或内容含义。")
        btn_trans = self.create_quick_action_btn("🇨🇳 翻译", "请将图片中的文字翻译成中文。")
        
        quick_actions_layout.addWidget(btn_fix)
        quick_actions_layout.addWidget(btn_explain)
        quick_actions_layout.addWidget(btn_trans)
        
        input_layout.addLayout(quick_actions_layout)
        input_layout.addSpacing(10)
        
        # Chat Input Area
        self.text_input = QTextEdit()
        self.text_input.setPlaceholderText("在此输入问题... (Shift+Enter 换行)")
        self.text_input.setStyleSheet("""
            QTextEdit {
                border: 1px solid #444;
                border-radius: 8px;
                padding: 10px;
                font-size: 13px;
                background-color: #2d2d2d;
                color: #ffffff;
            }
            QTextEdit:focus {
                border: 1px solid #409eff;
                background-color: #333;
            }
        """)
        self.text_input.installEventFilter(self)
        input_layout.addWidget(self.text_input)
        
        # Send Button
        send_layout = QHBoxLayout()
        send_layout.addStretch()
        self.send_btn = QPushButton("开始分析")
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.setFixedSize(100, 32)
        self.send_btn.setStyleSheet("""
            QPushButton {
                background-color: #409eff;
                color: white;
                border: none;
                border-radius: 16px;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #66b1ff;
            }
            QPushButton:pressed {
                background-color: #3a8ee6;
            }
        """)
        self.send_btn.clicked.connect(self.on_analyze)
        send_layout.addWidget(self.send_btn)
        
        input_layout.addLayout(send_layout)
        
        self.stack.addWidget(self.page_input)
        
        # Page 2: Result
        self.page_result = QWidget()
        result_layout = QVBoxLayout(self.page_result)
        result_layout.setContentsMargins(0, 0, 0, 0)
        
        self.result_text = QTextEdit()
        self.result_text.setReadOnly(True)
        self.result_text.setStyleSheet("""
            QTextEdit {
                border: none;
                border-radius: 8px;
                padding: 5px;
                font-size: 13px;
                line-height: 1.5;
                background-color: transparent;
                color: #dddddd;
            }
        """)
        result_layout.addWidget(self.result_text)
        
        # Actions for result
        res_btn_layout = QHBoxLayout()
        res_btn_layout.addStretch()
        
        res_copy_btn = QPushButton("复制")
        res_copy_btn.clicked.connect(self.copy_result)
        self._style_secondary_btn(res_copy_btn)
        
        res_close_btn = QPushButton("关闭")
        res_close_btn.clicked.connect(self.close_dialog)
        self._style_secondary_btn(res_close_btn)
        
        res_btn_layout.addWidget(res_copy_btn)
        res_btn_layout.addWidget(res_close_btn)
        result_layout.addLayout(res_btn_layout)
        
        # Model toggle bar (above follow-up)
        model_bar = QHBoxLayout()
        model_bar.addStretch()
        try:
            from ..utils.icon_factory import get_icon
            self.model_btn = QPushButton()
            self.model_btn.setIcon(get_icon("model", False))
            self.model_btn.setIconSize(QSize(20, 20))
        except Exception:
            self.model_btn = QPushButton("⚡️")
        self._style_secondary_btn(self.model_btn)
        self.model_btn.setFixedWidth(120)
        self.model_btn.setToolTip("切换模型 (Simple/Complex)")
        self.model_btn.clicked.connect(self._on_model_toggle_clicked)
        # Initialize icon based on config
        try:
            is_complex = ConfigManager().get("ai_model_type", "simple") == "complex"
            self.update_model_icon(is_complex)
        except Exception:
            pass
        model_bar.addWidget(self.model_btn)
        result_layout.addLayout(model_bar)
        
        # Follow-up input area (for multi-turn)
        follow_layout = QHBoxLayout()
        self.follow_input = QTextEdit()
        self.follow_input.setPlaceholderText("继续提问... (Shift+Enter 换行)")
        self.follow_input.setStyleSheet("""
            QTextEdit {
                border: 1px solid #444;
                border-radius: 8px;
                padding: 8px;
                font-size: 12px;
                background-color: #2d2d2d;
                color: #ffffff;
            }
            QTextEdit:focus {
                border: 1px solid #409eff;
                background-color: #333;
            }
        """)
        follow_layout.addWidget(self.follow_input, 1)
        self.follow_send_btn = QPushButton("继续分析")
        self._style_secondary_btn(self.follow_send_btn)
        self.follow_send_btn.setFixedWidth(100)
        self.follow_send_btn.clicked.connect(self.on_followup_analyze)
        follow_layout.addWidget(self.follow_send_btn)
        result_layout.addLayout(follow_layout)
        
        self.stack.addWidget(self.page_result)
        
        # Drag support
        self._drag_pos = None
        self._session_started = False

    def update_model_icon(self, is_complex):
        try:
            from ..utils.icon_factory import get_icon
            self.model_btn.setIcon(get_icon("model", is_complex))
            self.model_btn.setIconSize(QSize(20, 20))
            self.model_btn.setToolTip("当前模型: 困难 (Complex/Pro)" if is_complex else "当前模型: 简单 (Simple/Flash)")
        except Exception:
            if is_complex:
                self.model_btn.setText("🧠")
                self.model_btn.setToolTip("当前模型: 困难 (Complex/Pro)")
            else:
                self.model_btn.setText("⚡️")
                self.model_btn.setToolTip("当前模型: 简单 (Simple/Flash)")

    def _style_secondary_btn(self, btn):
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet("""
             QPushButton {
                background-color: #333;
                color: #ccc;
                border: 1px solid #444;
                padding: 5px 15px;
                border-radius: 6px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #444;
                color: #fff;
                border-color: #666;
            }
        """)

    def eventFilter(self, obj, event):
        if obj is self.text_input and event.type() == 6: # QEvent.KeyPress
            if event.key() == Qt.Key.Key_Return or event.key() == Qt.Key.Key_Enter:
                if not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                    self.on_analyze()
                    return True
        return super().eventFilter(obj, event)

    def set_image(self, pil_image):
        try:
            # Robust conversion using PIL.ImageQt to avoid channel/order issues
            qim = ImageQt(pil_image.convert("RGBA"))
            pixmap = QPixmap.fromImage(qim)
            if pixmap.isNull():
                raise RuntimeError("Pixmap conversion returned null")
            self.qimage_full = pixmap
            self.thumbnail.set_image(pixmap)
        except Exception as e:
            print(f"Thumbnail conversion failed: {e}")
            # Fallback: create a placeholder pixmap to prevent crash
            placeholder = QPixmap(100, 80)
            placeholder.fill(QColor(60, 60, 60))
            self.qimage_full = placeholder
            self.thumbnail.set_image(placeholder)

    def show_lightbox(self):
        if self.qimage_full:
            lb = LightboxDialog(self, self.qimage_full)
            lb.exec()

    def on_analyze(self):
        prompt = self.text_input.toPlainText().strip()
        if not prompt:
            prompt = "请详细分析这张图片的内容。(Please analyze this image in detail.)"
        
        # Switch to result page and show loading
        self.show_loading()
        
        self.analysis_requested.emit(self.image, prompt)
        self._session_started = True
        
    def on_followup_analyze(self):
        prompt = self.follow_input.toPlainText().strip()
        if not prompt:
            return
        self.show_loading()
        # Emit with None image to continue session context
        self.analysis_requested.emit(None if self._session_started else self.image, prompt)
    
    def _on_model_toggle_clicked(self):
        self.model_toggle_requested.emit()
        
    def show_loading(self):
        self.stack.setCurrentWidget(self.page_result)
        self.status_label.setText("⏳ 正在分析中... (Analyzing...)")
        self.status_label.setStyleSheet("color: #409eff; font-size: 12px; font-weight: bold;")
        self.thumbnail.set_loading(True)
        
        # 记录开始时间并启动超时计时器
        self.loading_start_time = QTime.currentTime()
        self.loading_timeout_timer.start(45000)  # 45秒超时
        
        if not self.result_text.toPlainText():
            self.result_text.setPlaceholderText("正在等待 AI 响应，请稍候...")
        
    def display_result(self, text):
        # 停止超时计时器
        self.loading_timeout_timer.stop()
        
        self.status_label.setText("✅ 分析完成")
        self.status_label.setStyleSheet("color: #67c23a; font-size: 12px; font-weight: bold;")
        self.thumbnail.set_loading(False)
        if self.result_text.toPlainText():
            self.result_text.append("\n" + text)
        else:
            self.result_text.setPlainText(text)
        
    def copy_result(self):
        clipboard = QApplication.clipboard()
        clipboard.setText(self.result_text.toPlainText())
        self.status_label.setText("📋 已复制到剪贴板")
    
    def on_loading_timeout(self):
        """处理分析超时"""
        self.thumbnail.set_loading(False)
        self.status_label.setText("⏰ 分析超时，请重试")
        self.status_label.setStyleSheet("color: #f56c6c; font-size: 12px; font-weight: bold;")
        
        if not self.result_text.toPlainText():
            self.result_text.setPlaceholderText("分析超时，可能是网络问题或服务响应缓慢。请检查网络连接后重试。")
        else:
            self.result_text.append("\n⚠️ 分析超时，可能是网络问题或服务响应缓慢。")

    def close_dialog(self):
        self.closed.emit()
        self.close()

    def start_fade_out(self):
        self.fade_anim.setStartValue(1.0)
        self.fade_anim.setEndValue(0.0)
        self.fade_anim.start()
        
    def _on_fade_finished(self):
        if self.windowOpacity() == 0:
            self.close_dialog()

    # Enable window dragging
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton and self._drag_pos:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            
    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        
    def create_quick_action_btn(self, text, prompt):
        btn = QPushButton(text)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet("""
            QPushButton {
                background-color: #333;
                color: #ccc;
                border: 1px solid #444;
                padding: 6px 10px;
                border-radius: 8px;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #444;
                color: #fff;
                border-color: #555;
            }
        """)
        # Use lambda to capture prompt
        btn.clicked.connect(lambda: self.apply_quick_action(prompt))
        return btn
        
    def apply_quick_action(self, prompt):
        self.text_input.setPlainText(prompt)
        self.on_analyze()
