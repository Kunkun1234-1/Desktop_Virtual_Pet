import sys
import platform
import re
from ctypes import c_void_p
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QLabel, QHBoxLayout, QFrame, QGraphicsDropShadowEffect, QApplication
from PyQt6.QtCore import Qt, pyqtSignal, QPoint, QPropertyAnimation, QEasingCurve, QRect
from PyQt6.QtGui import QColor, QFont, QCursor

# macOS specific imports
IS_MACOS = platform.system() == "Darwin"
if IS_MACOS:
    try:
        import objc
        from Cocoa import NSWindow, NSWindowStyleMaskNonactivatingPanel, NSWindowCollectionBehaviorCanJoinAllSpaces, NSApplication
    except ImportError:
        pass

class MenuItem(QPushButton):
    def __init__(self, text, icon="•", parent=None, is_danger=False):
        super().__init__(parent)
        self.setText(f"{icon}   {text}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(38)
        
        # Colors
        text_color = "#333333"
        hover_bg = "rgba(0, 150, 136, 0.1)" # Teal tint
        hover_text = "#009688" # Teal
        
        if is_danger:
            hover_bg = "rgba(255, 77, 79, 0.1)"
            hover_text = "#ff4d4f"

        self.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                border: none;
                border-radius: 8px;
                padding-left: 15px;
                text-align: left;
                font-family: 'Segoe UI', 'Microsoft YaHei', sans-serif;
                font-size: 13px;
                color: {text_color};
            }}
            QPushButton:hover {{
                background-color: {hover_bg};
                color: {hover_text};
                padding-left: 18px; /* Slight movement */
                font-weight: 600;
            }}
            QPushButton:pressed {{
                background-color: {hover_bg};
                padding-left: 20px;
            }}
        """)

class UnifiedMenu(QWidget):
    # Signals
    chat_requested = pyqtSignal()
    screen_analysis_requested = pyqtSignal()
    timer_requested = pyqtSignal()
    settings_requested = pyqtSignal()
    hide_requested = pyqtSignal()
    quit_requested = pyqtSignal()
    clipboard_action_triggered = pyqtSignal(str, str)
    style_change_requested = pyqtSignal()
    hidden = pyqtSignal()  # Emitted when menu is hidden
    
    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedSize(240, 320)
        
        # Shadow
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(0, 0, 0, 60))
        shadow.setOffset(0, 5)
        self.setGraphicsEffect(shadow)
        
        # Main Layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        
        # Background Frame (Glassmorphism effect simulation)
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
        self.content_layout.setContentsMargins(10, 15, 10, 15)
        self.content_layout.setSpacing(5)
        
        # --- Header ---
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(5, 0, 5, 10)
        
        title = QLabel("Huohuo Helper")
        title.setStyleSheet("""
            font-family: 'Segoe UI', sans-serif;
            font-size: 14px;
            font-weight: bold;
            color: #009688; /* Teal */
            letter-spacing: 1px;
        """)
        header_layout.addWidget(title)
        header_layout.addStretch()
        
        # Close Button
        btn_close = QPushButton("✕")
        btn_close.setFixedSize(24, 24)
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border-radius: 12px;
                color: #999;
                font-size: 14px;
                font-weight: bold;
                border: none;
            }
            QPushButton:hover {
                background-color: rgba(0, 0, 0, 0.1);
                color: #666;
            }
        """)
        btn_close.clicked.connect(self.hide_animated)
        header_layout.addWidget(btn_close)
        
        self.content_layout.addLayout(header_layout)
        
        # --- Menu Items ---
        
        # 0. Smart Clipboard Action (Dynamic)
        self.btn_clipboard = MenuItem("Action", "📋")
        self.btn_clipboard.clicked.connect(self._on_clipboard_action)
        self.content_layout.addWidget(self.btn_clipboard)
        self.btn_clipboard.hide()
        
        self.clipboard_divider = self._create_divider()
        self.content_layout.addWidget(self.clipboard_divider)
        self.clipboard_divider.hide()
        
        # 1. Chat
        self.btn_chat = MenuItem("对话 (Chat)", "💬")
        self.btn_chat.clicked.connect(self._on_chat)
        self.content_layout.addWidget(self.btn_chat)
        
        # 2. Vision
        self.btn_vision = MenuItem("识屏 (Vision)", "📸")
        self.btn_vision.clicked.connect(self._on_vision)
        self.content_layout.addWidget(self.btn_vision)
        
        # Divider
        self._add_divider()
        
        # 3. Tools (Submenu placeholder - for now just direct actions or disabled)
        # For this iteration, I'll add them as items
        self.btn_timer = MenuItem("番茄钟 (Timer)", "🍅")
        self.btn_timer.clicked.connect(self._on_timer)
        self.content_layout.addWidget(self.btn_timer)
        
        # 4. Settings
        self.btn_settings = MenuItem("设置 (Config)", "⚙️")
        self.btn_settings.clicked.connect(self._on_settings)
        self.content_layout.addWidget(self.btn_settings)

        # 4.1 Switch Style
        self.btn_style = MenuItem("切换气泡 (Style)", "🎨")
        self.btn_style.clicked.connect(self._on_switch_style)
        self.content_layout.addWidget(self.btn_style)
        
        self.content_layout.addStretch()
        
        # Divider
        self._add_divider()
        
        # 5. Hide/Quit
        self.btn_hide = MenuItem("休眠 (Hide)", "🌙")
        self.btn_hide.clicked.connect(self._on_hide)
        self.content_layout.addWidget(self.btn_hide)
        
        self.btn_quit = MenuItem("退出 (Quit)", "❌", is_danger=True)
        self.btn_quit.clicked.connect(self._on_quit)
        self.content_layout.addWidget(self.btn_quit)
        
        # Animation
        self.opacity_anim = QPropertyAnimation(self, b"windowOpacity")
        self.opacity_anim.setDuration(200)
        self.opacity_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _create_divider(self):
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        line.setStyleSheet("background-color: rgba(0,0,0,0.05); border: none; max-height: 1px;")
        return line

    def _add_divider(self):
        line = self._create_divider()
        self.content_layout.addWidget(line)

    def _apply_macos_tweaks(self):
        if not IS_MACOS:
            return
            
        try:
            # Get NSWindow from winId
            # winId() returns the NSView pointer on macOS
            ns_view = objc.objc_object(c_void_p=int(self.winId()))
            ns_window = ns_view.window()
            
            if ns_window:
                # Set level to match PetWindow (Status Level = 25)
                # This ensures it shows above full screen apps
                ns_window.setLevel_(25)
                
                # Join all spaces to match parent
                ns_window.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces)
                
                # Non-activating panel and do not hide on deactivate
                try:
                    mask = ns_window.styleMask()
                    ns_window.setStyleMask_(mask | NSWindowStyleMaskNonactivatingPanel)
                except Exception:
                    pass
                if hasattr(ns_window, "setHidesOnDeactivate_"):
                    ns_window.setHidesOnDeactivate_(False)
                if hasattr(ns_window, "setIgnoresMouseEvents_"):
                    ns_window.setIgnoresMouseEvents_(False)
        except Exception as e:
            print(f"Failed to apply macOS tweaks to menu: {e}")

    def _check_clipboard_content(self):
        clipboard = QApplication.clipboard()
        text = clipboard.text().strip()
        
        self.clipboard_content = None
        self.clipboard_type = None

        if not text:
            self.btn_clipboard.hide()
            self.clipboard_divider.hide()
            return

        # Heuristics
        is_code = False
        is_english = False
        
        # Code detection (simple)
        code_indicators = [
            r'\bdef\s+\w+\(', r'\bclass\s+\w+', r'\bimport\s+\w+', 
            r'\bfunction\s+\w+', r'\bvar\s+\w+', r'\bconst\s+\w+', 
            r'[{};=]\s*$', r'=>', r'#include'
        ]
        if any(re.search(pattern, text) for pattern in code_indicators) and len(text.splitlines()) > 1:
            is_code = True
            
        # English detection
        # Check if > 80% of characters are ASCII and not just numbers/symbols
        clean_text = re.sub(r'[\s\d\W]', '', text)
        if len(clean_text) > 5 and all(ord(c) < 128 for c in clean_text):
            is_english = True
            
        self.clipboard_content = text
        
        if is_code:
            self.btn_clipboard.setText("💻   解释代码 (Explain Code)")
            self.clipboard_type = "code"
            self.btn_clipboard.show()
            self.clipboard_divider.show()
        elif is_english:
            self.btn_clipboard.setText("🌐   翻译 (Translate)")
            self.clipboard_type = "translate"
            self.btn_clipboard.show()
            self.clipboard_divider.show()
        else:
            self.btn_clipboard.hide()
            self.clipboard_divider.hide()

    def show_at(self, pos: QPoint):
        self._check_clipboard_content()
        # Adjust position to keep on screen
        screen = QApplication.primaryScreen().geometry()
        x = pos.x()
        y = pos.y()
        
        if x + self.width() > screen.right():
            x = x - self.width()
        if y + self.height() > screen.bottom():
            y = y - self.height()
            
        self.move(x, y)
        self._apply_macos_tweaks()
        self.show_animated()

    def show_animated(self):
        self.setWindowOpacity(0)
        self.show()
        self.opacity_anim.setStartValue(0)
        self.opacity_anim.setEndValue(1)
        self.opacity_anim.start()

    def hide_animated(self):
        self.opacity_anim.setStartValue(1)
        self.opacity_anim.setEndValue(0)
        self.opacity_anim.finished.connect(self.hide)
        self.opacity_anim.finished.connect(lambda: self.hidden.emit())  # Emit signal when hidden
        self.opacity_anim.start()
        self.opacity_anim.finished.connect(lambda: self.opacity_anim.finished.disconnect())
    
    def hideEvent(self, event):
        """Override hideEvent to ensure hidden signal is emitted"""
        super().hideEvent(event)
        self.hidden.emit()

    # Enable window dragging
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton and hasattr(self, '_drag_pos') and self._drag_pos:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            
    def mouseReleaseEvent(self, event):
        self._drag_pos = None

    # Handlers
    def _on_clipboard_action(self):
        self.hide_animated()
        if self.clipboard_type and self.clipboard_content:
            self.clipboard_action_triggered.emit(self.clipboard_type, self.clipboard_content)

    def _on_chat(self):
        self.hide_animated()
        self.chat_requested.emit()
        
    def _on_vision(self):
        self.hide_animated()
        self.screen_analysis_requested.emit()
        
    def _on_timer(self):
        self.hide_animated()
        self.timer_requested.emit()

    def _on_settings(self):
        self.hide_animated()
        self.settings_requested.emit()

    def _on_switch_style(self):
        self.hide_animated()
        self.style_change_requested.emit()
        
    def _on_hide(self):
        self.hide_animated()
        self.hide_requested.emit()
        
    def _on_quit(self):
        self.hide_animated()
        self.quit_requested.emit()
