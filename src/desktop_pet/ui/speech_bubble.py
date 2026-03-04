from PyQt6.QtWidgets import QWidget, QLabel, QVBoxLayout, QGraphicsDropShadowEffect, QPushButton
from PyQt6.QtCore import Qt, QPoint, QTimer, pyqtSignal, QRectF, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QColor, QFont, QCursor, QPainter, QPainterPath, QPen, QBrush, QFontMetrics, QFontDatabase
from enum import Enum
import random
import platform
from ctypes import c_void_p

IS_MACOS = platform.system() == "Darwin"
if IS_MACOS:
    try:
        import objc
        from Cocoa import NSWindowStyleMaskNonactivatingPanel, NSWindowCollectionBehaviorCanJoinAllSpaces
    except ImportError:
        pass

class BubbleStyle(Enum):
    SCI_FI = 1
    COMIC = 2

class Particle:
    def __init__(self, x_range, y_range):
        self.reset(x_range, y_range)
        # Random start opacity
        self.opacity = random.random()
        
    def reset(self, x_range, y_range):
        self.x = random.randint(0, x_range)
        self.y = random.randint(0, y_range)
        self.speed_y = random.uniform(-0.5, -1.5) # Float up
        self.size = random.randint(1, 3)
        self.opacity = 1.0
        self.fade_speed = random.uniform(0.01, 0.03)

    def update(self, x_range, y_range):
        self.y += self.speed_y
        self.opacity -= self.fade_speed
        if self.opacity <= 0 or self.y < 0:
            self.reset(x_range, y_range)
            self.y = y_range # Start from bottom when resetting

class SpeechBubbleWidget(QWidget):
    closed = pyqtSignal()

    def __init__(self, parent=None, style=BubbleStyle.SCI_FI):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        
        self.current_style = style
        self.full_text = ""
        self.current_text = ""
        self.char_index = 0
        self.max_width = 300
        self.padding = 20
        self.button_height = 30
        self.buttons = []
        
        # 语音播放完成标志
        self.wait_for_voice_finish = False
        
        # Typewriter Timer - optimized to reduce UI blocking
        self.typewriter_timer = QTimer(self)
        self.typewriter_timer.setInterval(30) # Reduced to 30ms per char for smoother typing
        self.typewriter_timer.timeout.connect(self._update_typewriter)
        
        # Auto-close timer
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.hide_bubble)
        
        # Animation
        self.opacity_anim = QPropertyAnimation(self, b"windowOpacity")
        self.opacity_anim.setDuration(300)
        self.opacity_anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        
        # Particles (for Sci-Fi) - optimized to reduce UI blocking
        self.particles = []
        self.particle_timer = QTimer(self)
        self.particle_timer.setInterval(50) # Reduced to 20 FPS to reduce CPU usage
        self.particle_timer.timeout.connect(self._update_particles)
        
        # Font
        self.font = QFont("Microsoft YaHei", 12)
        if self.current_style == BubbleStyle.COMIC:
            self.font.setBold(True)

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
            
            # 2. Collection Behavior (All Spaces)
            ns_window.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces)
            
            # 3. Non-activating panel mask
            mask = ns_window.styleMask()
            ns_window.setStyleMask_(mask | NSWindowStyleMaskNonactivatingPanel)
            
            # 4. Do not hide on deactivate
            if hasattr(ns_window, 'setHidesOnDeactivate_'):
                ns_window.setHidesOnDeactivate_(False)
                
        except Exception as e:
            print(f"Error applying macOS tweaks to SpeechBubble: {e}")

    def set_style(self, style: BubbleStyle):
        self.current_style = style
        if style == BubbleStyle.SCI_FI:
            self.font.setBold(False)
            self.font.setFamily("Microsoft YaHei")
        else:
            self.font.setBold(True)
            # Prefer rounded fonts; fall back safely if unavailable
            db = QFontDatabase()
            preferred = [
                "Comic Sans MS",
                "Arial Rounded MT Bold",
                "Microsoft YaHei",
                "Helvetica"
            ]
            for fam in preferred:
                if fam in db.families():
                    self.font.setFamily(fam)
                    break
        
        self.update()

    def clear_buttons(self):
        for btn in self.buttons:
            btn.deleteLater()
        self.buttons = []

    def set_text(self, text, duration=5000, actions=None, wait_for_voice=False):
        """
        actions: list of tuples (label, callback)
        wait_for_voice: 是否等待语音播放完成后才允许气泡框消失
        """
        self.full_text = text
        self.current_text = ""
        self.char_index = 0
        self.duration = duration
        self.wait_for_voice_finish = wait_for_voice
        
        self.clear_buttons()
        if actions:
            for label, callback in actions:
                btn = QPushButton(label, self)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.clicked.connect(self._create_callback_wrapper(callback))
                # Style the button
                if self.current_style == BubbleStyle.SCI_FI:
                    btn.setStyleSheet("""
                        QPushButton {
                            background-color: rgba(0, 255, 255, 30);
                            border: 1px solid rgba(0, 255, 255, 150);
                            color: cyan;
                            border-radius: 5px;
                            padding: 2px 5px;
                        }
                        QPushButton:hover {
                            background-color: rgba(0, 255, 255, 60);
                        }
                    """)
                else:
                    btn.setStyleSheet("""
                        QPushButton {
                            background-color: rgba(255, 255, 255, 200);
                            border: 1px solid #333;
                            color: black;
                            border-radius: 5px;
                            padding: 2px 5px;
                        }
                        QPushButton:hover {
                            background-color: white;
                        }
                    """)
                btn.show()
                self.buttons.append(btn)
        
        # Calculate size immediately to prevent resizing during typing
        self._calculate_size()
        
        # Show and animate
        self.setWindowOpacity(0)
        self.show()
        self.opacity_anim.setStartValue(0.0)
        self.opacity_anim.setEndValue(1.0)
        self.opacity_anim.start()
        
        # Start Typewriter
        self.typewriter_timer.start()
        
        # Start Particles if needed
        if self.current_style == BubbleStyle.SCI_FI:
            if not self.particles:
                self.particles = [Particle(self.width(), self.height()) for _ in range(15)]
            self.particle_timer.start()
        else:
            self.particle_timer.stop()

    def _create_callback_wrapper(self, callback):
        def wrapper():
            self.hide_bubble()
            if callback:
                callback()
        return wrapper

    def _calculate_size(self):
        fm = QFontMetrics(self.font)
        rect = fm.boundingRect(0, 0, self.max_width - self.padding * 2, 1000, 
                               Qt.TextFlag.TextWordWrap, self.full_text)
        
        width = rect.width() + self.padding * 2
        height = rect.height() + self.padding * 2
        
        if self.buttons:
            height += self.button_height + 5 # Add space for buttons
            
            # Ensure width is enough for buttons
            min_btn_width = len(self.buttons) * 70 + (len(self.buttons) - 1) * 5 + self.padding * 2
            if width < min_btn_width:
                width = min_btn_width

        if self.current_style == BubbleStyle.COMIC:
            # Add space for the pointer at the bottom
            height += 15 
            
        self.resize(width, height)
        self._layout_buttons()

    def _layout_buttons(self):
        if not self.buttons:
            return
            
        # Position buttons at the bottom of the content area (before pointer)
        content_bottom = self.height() - self.padding
        if self.current_style == BubbleStyle.COMIC:
            content_bottom -= 15
            
        y = content_bottom - self.button_height
        
        total_btn_width = sum(btn.sizeHint().width() for btn in self.buttons) + (len(self.buttons) - 1) * 5
        # Ensure buttons fit or distribute evenly
        # Simple layout: centered row
        available_width = self.width() - self.padding * 2
        
        x = self.padding + (available_width - total_btn_width) // 2
        if x < self.padding: x = self.padding
        
        for btn in self.buttons:
            w = btn.sizeHint().width()
            if w < 60: w = 60 # Min width
            btn.setGeometry(int(x), int(y), int(w), int(self.button_height - 5))
            x += w + 5

    def _update_typewriter(self):
        if self.char_index < len(self.full_text):
            # Batch multiple characters at once to reduce update frequency
            chars_to_add = min(2, len(self.full_text) - self.char_index)  # Add 1-2 chars per update
            self.current_text += self.full_text[self.char_index:self.char_index + chars_to_add]
            self.char_index += chars_to_add
            # Use queued update to reduce UI blocking
            self.update()
        else:
            self.typewriter_timer.stop()
            # 只有在不等待语音完成且有设置duration时才自动隐藏
            if self.duration > 0 and not self.buttons and not self.wait_for_voice_finish:
                self.hide_timer.start(self.duration)

    def _update_particles(self):
        if self.current_style != BubbleStyle.SCI_FI:
            return
            
        for p in self.particles:
            p.update(self.width(), self.height())
        self.update()

    def hide_bubble(self):
        # Disconnect first to prevent signal accumulation
        try:
            self.opacity_anim.finished.disconnect(self._on_hide_finished)
        except (TypeError, RuntimeError):
            pass
        self.opacity_anim.setStartValue(1.0)
        self.opacity_anim.setEndValue(0.0)
        self.opacity_anim.finished.connect(self._on_hide_finished)
        self.opacity_anim.start()
        
    def _on_hide_finished(self):
        self.hide()
        self.particle_timer.stop()
        try:
            self.opacity_anim.finished.disconnect(self._on_hide_finished)
        except:
            pass
        self.closed.emit()

    def on_voice_finished(self):
        """语音播放完成时的回调，用于隐藏气泡框"""
        self.wait_for_voice_finish = False
        # 只有在没有按钮且duration为0时才自动隐藏
        if not self.buttons and self.duration == 0:
            self.hide_bubble()

    def mousePressEvent(self, event):
        # Click to skip typing or close
        # If buttons are present, clicking elsewhere shouldn't necessarily close, 
        # or maybe it should? Let's say it closes if no buttons.
        if self.typewriter_timer.isActive():
            self.typewriter_timer.stop()
            self.current_text = self.full_text
            self.update()
            # 只有在不等待语音完成且有设置duration时才启动自动隐藏计时器
            if self.duration > 0 and not self.buttons and not self.wait_for_voice_finish:
                self.hide_timer.start(self.duration)
        else:
            # 如果正在等待语音完成，点击不隐藏气泡框
            if not self.buttons and not self.wait_for_voice_finish:
                self.hide_bubble()
            # If buttons exist, let the user click the buttons. 
            # But if they click empty space, maybe do nothing or drag? 
            # Current implementation doesn't support drag here.

    def paintEvent(self, event):
        try:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect = self.rect()
            if self.current_style == BubbleStyle.SCI_FI:
                self._draw_scifi_style(painter, rect)
            else:
                self._draw_comic_style(painter, rect)
            painter.setPen(QColor(255, 255, 255) if self.current_style == BubbleStyle.SCI_FI else QColor(0, 0, 0))
            painter.setFont(self.font)
            text_rect = rect.adjusted(self.padding, self.padding, -self.padding, -self.padding)
            if self.current_style == BubbleStyle.COMIC:
                text_rect.adjust(0, 0, 0, -15)
            
            # Adjust text rect to not overlap buttons
            if self.buttons:
                text_rect.adjust(0, 0, 0, -self.button_height)
                
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, self.current_text)
        except Exception:
            try:
                p = QPainter(self)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                r = self.rect()
                p.setBrush(QColor(255, 255, 255))
                p.setPen(QPen(QColor(0, 0, 0), 2))
                p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 10, 10)
            except Exception:
                pass

    def _draw_scifi_style(self, painter, rect):
        # Background
        bg_color = QColor(0, 20, 40, 200)
        painter.setBrush(bg_color)
        
        # Border
        pen = QPen(QColor(0, 255, 255, 180))
        pen.setWidth(2)
        painter.setPen(pen)
        
        painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 10, 10)
        
        # Particles
        painter.setPen(Qt.PenStyle.NoPen)
        for p in self.particles:
            c = QColor(0, 255, 255)
            c.setAlphaF(p.opacity)
            painter.setBrush(c)
            painter.drawEllipse(int(p.x), int(p.y), int(p.size), int(p.size))

    def _draw_comic_style(self, painter, rect):
        path = QPainterPath()
        bubble_rect = QRectF(rect)
        bubble_rect.setHeight(bubble_rect.height() - 15.0)
        path.addRoundedRect(bubble_rect, 15.0, 15.0)
        pointer_width = 20.0
        pointer_height = 15.0
        center_x = float(rect.width()) / 2.0
        path.moveTo(center_x - pointer_width / 2.0, bubble_rect.bottom())
        path.lineTo(center_x, bubble_rect.bottom() + pointer_height)
        path.lineTo(center_x + pointer_width / 2.0, bubble_rect.bottom())
        painter.setBrush(QColor(255, 255, 255))
        painter.setPen(QPen(QColor(0, 0, 0), 2))
        painter.drawPath(path)
