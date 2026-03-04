import sys
import os
import platform
from ctypes import c_void_p
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLineEdit, QPushButton, QHBoxLayout,
    QFrame, QGraphicsDropShadowEffect, QLabel, QListWidget,
    QListWidgetItem, QAbstractItemView, QSizePolicy, QToolButton
)
from PyQt6.QtCore import pyqtSignal, Qt, QPoint, QSize, QRect, QRectF, QPropertyAnimation, QEasingCurve, QTimer
from PyQt6.QtGui import QColor, QIcon, QFont, QCursor, QPainter, QPainterPath, QTextOption, QLinearGradient, QBrush, QPixmap

from ..utils.path_utils import get_resource_path

# macOS specific imports
IS_MACOS = platform.system() == "Darwin"
if IS_MACOS:
    try:
        import objc
        from Cocoa import NSWindow, NSWindowStyleMaskNonactivatingPanel, NSWindowCollectionBehaviorCanJoinAllSpaces, NSApplication
    except ImportError:
        pass

class MessageDelegate(QWidget):
    """Custom widget for rendering chat bubbles in the list."""
    def __init__(self, text, is_user=True, parent=None):
        super().__init__(parent)
        self.text = text
        self.is_user = is_user
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        # Layout
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(15, 5, 15, 5) # Margins
        self.layout.setSpacing(10)
        
        # Avatar (Pet Only)
        if not is_user:
            self.avatar = QLabel()
            self.avatar.setFixedSize(32, 32)
            # Try loading Huohuo avatar
            avatar_path = get_resource_path("assets/theme/icons/huohuo_avatar.png")
            if os.path.exists(avatar_path):
                pixmap = QPixmap(avatar_path)
                # Circular mask
                target = QPixmap(32, 32)
                target.fill(Qt.GlobalColor.transparent)
                painter = QPainter(target)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                path = QPainterPath()
                path.addEllipse(0, 0, 32, 32)
                painter.setClipPath(path)
                painter.drawPixmap(0, 0, 32, 32, pixmap)
                painter.end()
                self.avatar.setPixmap(target)
            else:
                # Fallback: colored circle with "H"
                self.avatar.setStyleSheet("background-color: #20B2AA; border-radius: 16px; color: white; font-weight: bold; qproperty-alignment: AlignCenter;")
                self.avatar.setText("H")
            
            self.layout.addWidget(self.avatar, alignment=Qt.AlignmentFlag.AlignTop)

        # Bubble Label
        self.bubble = QLabel(text)
        self.bubble.setWordWrap(True)
        self.bubble.setFont(QFont("Microsoft YaHei", 12)) 
        
        # Style based on sender
        if is_user:
            self.layout.addStretch()
            self.bubble.setStyleSheet("""
                QLabel {
                    background-color: #F0F2F5;
                    color: #333;
                    border-radius: 12px;
                    padding: 8px 12px;
                    border: 1px solid #E0E0E0;
                }
            """)
            self.layout.addWidget(self.bubble)
        else:
            self.bubble.setStyleSheet("""
                QLabel {
                    background-color: #E0F2F1; /* Pale Teal */
                    color: #00695C;
                    border-radius: 12px;
                    padding: 8px 12px;
                    border: 1px solid #B2DFDB;
                }
            """)
            self.layout.addWidget(self.bubble)
            self.layout.addStretch()
            
        # Shrink to fit text
        self.bubble.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        self.bubble.setMaximumWidth(280)

class GlassContainer(QFrame):
    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paintEvent(self, event):
        try:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect = QRectF(self.rect())
            gradient = QLinearGradient(0, 0, rect.width(), rect.height())
            gradient.setColorAt(0.0, QColor(255, 255, 255, 220))
            gradient.setColorAt(1.0, QColor(224, 242, 241, 220))
            painter.setBrush(QBrush(gradient))
            painter.setPen(Qt.PenStyle.NoPen)
            path = QPainterPath()
            path.addRoundedRect(rect.adjusted(0.0, 0.0, -1.0, -1.0), 20.0, 20.0)
            painter.drawPath(path)
        except Exception:
            try:
                p = QPainter(self)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                r = self.rect()
                p.setBrush(QColor(255, 255, 255, 220))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 20, 20)
            except Exception:
                pass

class ChatInputWidget(QWidget):
    message_sent = pyqtSignal(str)
    screenshot_requested = pyqtSignal()
    voice_requested = pyqtSignal()
    voice_toggled = pyqtSignal(bool)
    zoom_requested = pyqtSignal()
    model_toggle_requested = pyqtSignal() # New signal
    new_chat_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        # Frameless and Tool
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.Tool | 
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        # Dragging state
        self.is_dragging = False
        self.drag_start_pos = QPoint()
        self.window_start_pos = QPoint()
        
        # Zoom state
        self.is_zoomed_out = True # Default to wide/flat
        
        # Main Layout
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(15, 15, 15, 15) # Outer margin for shadow
        
        # Container (The visible window)
        # Instead of styling QFrame, we use paintEvent for gradient background
        self.container = GlassContainer() 
        self.container.setObjectName("ChatContainer")
        
        # Drop Shadow (Soft)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(0, 150, 136, 60)) # Teal shadow
        shadow.setOffset(0, 5)
        self.container.setGraphicsEffect(shadow)
        
        self.container_layout = QVBoxLayout(self.container)
        self.container_layout.setContentsMargins(0, 0, 0, 0)
        self.container_layout.setSpacing(0)
        
        # 1. Header (Custom)
        header_widget = QWidget()
        header_widget.setFixedHeight(30)
        header_layout = QHBoxLayout(header_widget)
        header_layout.setContentsMargins(10, 5, 10, 0)
        
        # Centered Title
        header_layout.addStretch()
        title_label = QLabel("与藿藿对话中")
        title_label.setStyleSheet("color: #00897B; font-weight: bold; font-size: 11px;")
        header_layout.addWidget(title_label)
        header_layout.addStretch()
        
        btn_new_chat = QPushButton("🆕")
        btn_new_chat.setFixedSize(24, 24)
        btn_new_chat.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_new_chat.setToolTip("新建对话")
        btn_new_chat.clicked.connect(self.new_chat_requested.emit)
        btn_new_chat.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: 1px solid #B2DFDB;
                border-radius: 12px;
                color: #00897B;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #E0F2F1;
            }
            QPushButton:pressed {
                background-color: #B2DFDB;
            }
        """)
        header_layout.addWidget(btn_new_chat)
        
        # Close Button (Floating Right)
        close_btn = QPushButton("×")
        close_btn.setFixedSize(20, 20)
        close_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        close_btn.clicked.connect(self.hide)
        close_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                color: #80CBC4;
                font-size: 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                color: #FF6F61;
            }
        """)
        # We overlay close button manually or just put it in layout? 
        # Layout is safer.
        # But we added stretches around title. Let's adjust layout.
        # title is centered, close is right.
        # Actually, header_layout already has title centered by stretches.
        # We can just add close_btn at the end, but that pushes center to left.
        # Let's use a Stacked layout or absolute positioning if we really want strict center.
        # For simplicity: [Stretch] [Title] [Stretch] [Close]
        # This keeps title mostly centered if Close is small.
        header_layout.addWidget(close_btn)
        
        self.container_layout.addWidget(header_widget)
        
        # 2. Chat History Area
        self.chat_history = QListWidget()
        self.chat_history.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.chat_history.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.chat_history.setStyleSheet("""
            QListWidget {
                background-color: transparent;
                border: none;
                outline: none;
            }
            QScrollBar:vertical {
                border: none;
                background: transparent;
                width: 6px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background: #B2DFDB; /* Light Teal */
                min-height: 20px;
                border-radius: 3px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """)
        self.container_layout.addWidget(self.chat_history)
        
        # 3. Input Area & Function Bar
        input_widget = QWidget()
        # input_widget.setStyleSheet("background-color: transparent;") # Handled by container paint
        
        input_layout = QHBoxLayout(input_widget)
        input_layout.setContentsMargins(15, 10, 15, 15)
        input_layout.setSpacing(10)
        
        # Helper for icon buttons
        def create_tool_btn(icon, tooltip):
            btn = QPushButton()
            from PyQt6.QtGui import QIcon as _QIcon
            if isinstance(icon, _QIcon):
                btn.setIcon(icon)
                btn.setIconSize(QSize(24, 24))
            else:
                btn.setText(icon)
            btn.setFixedSize(32, 32)
            btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            btn.setToolTip(tooltip)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: transparent;
                    color: #00897B; /* Teal Text */
                    border-radius: 16px;
                    font-size: 16px;
                    border: 1px solid transparent;
                }
                QPushButton:hover {
                    background-color: #E0F2F1;
                    border: 1px solid #B2DFDB;
                }
                QPushButton:pressed {
                    background-color: #B2DFDB;
                }
            """)
            return btn

        try:
            from ..utils.icon_factory import get_icon
            self.btn_screenshot = create_tool_btn(get_icon("screenshot"), "截屏 (Screenshot)")
        except Exception:
            self.btn_screenshot = create_tool_btn("✂️", "截屏 (Screenshot)")
        self.btn_screenshot.clicked.connect(self.screenshot_requested.emit)
        
        try:
            from ..utils.icon_factory import get_icon
            self.btn_voice = create_tool_btn(get_icon("voice"), "语音通话 (Voice Call)")
        except Exception:
            self.btn_voice = create_tool_btn("🎙️", "语音通话 (Voice Call)")
        self.btn_voice.clicked.connect(self.toggle_voice_state)
        self.is_recording = False
        
        try:
            from ..utils.icon_factory import get_icon
            self.btn_model = create_tool_btn(get_icon("model", False), "切换模型 (Toggle Model: Simple/Complex)")
        except Exception:
            self.btn_model = create_tool_btn("⚡️", "切换模型 (Toggle Model: Simple/Complex)")
        self.btn_model.clicked.connect(self._on_model_btn_clicked)
        # Force opaque for mouse events to ensure it catches clicks
        self.btn_model.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)

        try:
            from ..utils.icon_factory import get_icon
            self.btn_zoom = create_tool_btn(get_icon("zoom"), "放大/缩小 (Zoom)")
        except Exception:
            self.btn_zoom = create_tool_btn("🔍", "放大/缩小 (Zoom)")
        self.btn_zoom.clicked.connect(self.toggle_zoom)

        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("想问藿藿什么呢...")
        self.input_field.returnPressed.connect(self.send_message)
        self.input_field.setMinimumHeight(36)
        self.input_field.setStyleSheet("""
            QLineEdit {
                border: none;
                border-radius: 18px; /* Capsule */
                padding: 0 15px;
                background-color: rgba(255, 255, 255, 0.6);
                font-size: 13px;
                color: #004D40;
            }
            QLineEdit:focus {
                background-color: #FFFFFF;
                border: 1px solid #80CBC4;
            }
        """)
        
        self.send_btn = QPushButton("➤") 
        self.send_btn.setFixedSize(36, 36)
        self.send_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.send_btn.clicked.connect(self.send_message)
        self.send_btn.setToolTip("发送 (Send)")
        self.send_btn.setStyleSheet("""
            QPushButton {
                background-color: #20B2AA; /* LightSeaGreen */
                color: white;
                border-radius: 18px;
                font-size: 16px;
                border: none;
            }
            QPushButton:hover {
                background-color: #48D1CC; /* MediumTurquoise */
            }
            QPushButton:pressed {
                background-color: #00897B;
            }
        """)
        
        # Add to layout
        input_layout.addWidget(self.btn_screenshot)
        input_layout.addWidget(self.btn_voice)
        input_layout.addWidget(self.btn_model)
        input_layout.addWidget(self.btn_zoom)
        input_layout.addWidget(self.input_field)
        input_layout.addWidget(self.send_btn)
        
        self.container_layout.addWidget(input_widget)
        
        self.main_layout.addWidget(self.container)
        
        # Initial size (Flat Rectangle: Wider, Shorter)
        self.resize(420, 240)
        
        # Show Animation
        self.anim_show = QPropertyAnimation(self, b"windowOpacity")
        self.anim_show.setDuration(300)
        self.anim_show.setStartValue(0.0)
        self.anim_show.setEndValue(1.0)
        self.anim_show.setEasingCurve(QEasingCurve.Type.OutCubic)

    # No custom paint/eventFilter on ChatInputWidget; GlassContainer handles painting

    def show_at(self, pos: QPoint):
        """Show the input widget at specific global position"""
        # Center horizontally relative to the point
        x = pos.x() - self.width() // 2
        # Position ABOVE the anchor point with some spacing
        y = pos.y() - self.height() - 20 
        
        # Ensure it's on screen
        screen = self.screen()
        if screen:
            geo = screen.availableGeometry()
            if x < geo.left(): x = geo.left() + 10
            elif x + self.width() > geo.right(): x = geo.right() - self.width() - 10
            
            if y < geo.top():
                if pos.y() + self.height() + 20 < geo.bottom():
                    y = pos.y() + 20
                else:
                    y = geo.top() + 10
        
        self.move(x, y)
        
        # Animation - use delayed show to reduce UI blocking
        self.setWindowOpacity(0)
        self.show()
        # Delay animation start to allow window system to process
        QTimer.singleShot(10, self.anim_show.start)
        
        # Delay macOS tweaks to reduce immediate UI blocking
        QTimer.singleShot(50, self._apply_macos_tweaks)
        
        # Use delayed window operations to reduce blocking
        QTimer.singleShot(0, self.raise_)
        QTimer.singleShot(0, self.activateWindow)
        QTimer.singleShot(0, self.input_field.setFocus)
        
        # Painting is handled by GlassContainer

    def toggle_zoom(self):
        """Toggle between compact and normal size."""
        if self.is_zoomed_out:
            # Zoom In (Taller)
            self.resize(420, 450)
            self.is_zoomed_out = False
        else:
            # Zoom Out (Wide/Flat)
            self.resize(420, 240)
            self.is_zoomed_out = True
        self.zoom_requested.emit()

    def _on_model_btn_clicked(self):
        print("Model button clicked!")
        self.model_toggle_requested.emit()

    def update_model_icon(self, is_complex):
        try:
            from ..utils.icon_factory import get_icon
            self.btn_model.setIcon(get_icon("model", is_complex))
            self.btn_model.setIconSize(QSize(24, 24))
        except Exception:
            if is_complex:
                self.btn_model.setText("🧠")
                self.btn_model.setToolTip("当前模型: 困难 (Current: Complex/Pro)")
            else:
                self.btn_model.setText("⚡️")
                self.btn_model.setToolTip("当前模型: 简单 (Current: Simple/Flash)")

    def toggle_voice_state(self):
        self.is_recording = not self.is_recording
        self.update_voice_icon()
        self.voice_toggled.emit(self.is_recording)
        # We don't emit voice_requested anymore as we rely on voice_toggled

    def set_recording_state(self, is_recording):
        """External control to force state (e.g. timeout)"""
        if self.is_recording != is_recording:
            self.is_recording = is_recording
            self.update_voice_icon()
    
    def update_voice_icon(self):
        if self.is_recording:
            self.btn_voice.setStyleSheet("""
                QPushButton {
                    background-color: #FFCDD2; /* Red tint */
                    color: #C62828;
                    border-radius: 16px;
                    font-size: 16px;
                    border: 1px solid #EF9A9A;
                }
                QPushButton:hover {
                    background-color: #EF9A9A;
                }
            """)
            self.btn_voice.setToolTip("停止录音 (Stop Recording)")
        else:
            self.btn_voice.setStyleSheet("""
                QPushButton {
                    background-color: transparent;
                    color: #00897B; /* Teal Text */
                    border-radius: 16px;
                    font-size: 16px;
                    border: 1px solid transparent;
                }
                QPushButton:hover {
                    background-color: #E0F2F1;
                    border: 1px solid #B2DFDB;
                }
                QPushButton:pressed {
                    background-color: #B2DFDB;
                }
            """)
            self.btn_voice.setToolTip("语音通话 (Voice Call)")

    def send_message(self):
        text = self.input_field.text().strip()
        if text:
            self.add_message(text, is_user=True)
            self.message_sent.emit(text)
            self.input_field.clear()

    MAX_MESSAGES = 100  # Limit chat history to prevent memory leak

    def add_message(self, text, is_user=True):
        """Add a message bubble to the list."""
        # Trim old messages to prevent unbounded growth
        while self.chat_history.count() >= self.MAX_MESSAGES:
            old_item = self.chat_history.takeItem(0)
            del old_item
        
        item = QListWidgetItem(self.chat_history)
        widget = MessageDelegate(text, is_user)
        item.setSizeHint(widget.sizeHint())
        self.chat_history.setItemWidget(item, widget)
        self.chat_history.scrollToBottom()
        return item # Return item for reference

    def show_loading(self):
        """Show a temporary loading indicator."""
        if hasattr(self, '_loading_item') and self._loading_item:
            return
            
        self._loading_item = QListWidgetItem(self.chat_history)
        # Use a simple "Thinking..." message for now, or a custom widget
        widget = MessageDelegate("思考中... (Thinking...)", is_user=False)
        # Make it look slightly different?
        widget.bubble.setStyleSheet("""
            QLabel {
                background-color: #F5F5F5;
                color: #888;
                font-style: italic;
                border-radius: 12px;
                padding: 8px 12px;
                border: 1px dashed #CCC;
            }
        """)
        self._loading_item.setSizeHint(widget.sizeHint())
        self.chat_history.setItemWidget(self._loading_item, widget)
        self.chat_history.scrollToBottom()

    def hide_loading(self):
        """Remove the loading indicator."""
        if hasattr(self, '_loading_item') and self._loading_item:
            row = self.chat_history.row(self._loading_item)
            if row >= 0:
                self.chat_history.takeItem(row)
            self._loading_item = None

    def clear_chat_history(self):
        """清空聊天记录"""
        self.chat_history.clear()
        
    def _apply_macos_tweaks(self):
        if not IS_MACOS:
            return
        try:
            ns_view = objc.objc_object(c_void_p=int(self.winId()))
            ns_window = ns_view.window()
            if ns_window:
                ns_window.setLevel_(25) # Status Level
                try:
                    ns_window.setCollectionBehavior_(
                        NSWindowCollectionBehaviorCanJoinAllSpaces
                        | NSWindowCollectionBehaviorFullScreenAuxiliary
                        | NSWindowCollectionBehaviorMoveToActiveSpace
                    )
                except Exception:
                    ns_window.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces)
                    
                if hasattr(ns_window, 'setHidesOnDeactivate_'):
                    ns_window.setHidesOnDeactivate_(False)
        except Exception as e:
            print(f"Failed to apply macOS tweaks: {e}")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_dragging = True
            self.drag_start_pos = event.globalPosition().toPoint()
            self.window_start_pos = self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.is_dragging and event.buttons() & Qt.MouseButton.LeftButton:
            # Use event position directly to reduce globalPosition() calls
            delta = event.globalPosition().toPoint() - self.drag_start_pos
            new_pos = self.window_start_pos + delta
            # Use move() directly without checking boundaries every time
            self.move(new_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_dragging = False
            event.accept()
