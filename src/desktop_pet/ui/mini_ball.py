from PyQt6.QtWidgets import QWidget, QApplication
from PyQt6.QtCore import Qt, pyqtSignal, QPoint, QTimer, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QPainter, QColor, QBrush, QCursor, QPixmap
import os
import platform
from ..utils.path_utils import get_resource_path

class MiniBall(QWidget):
    clicked = pyqtSignal()
    double_clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        # Frameless and Tool, Always on Top
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.Tool | 
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        
        # Calculate size (5% of screen width, max 60px, min 30px)
        screen = QApplication.primaryScreen().geometry()
        size = max(30, min(60, int(screen.width() * 0.05)))
        self.setFixedSize(size, size)
        
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        
        self.hovered = False
        self.opacity = 0.6 # Semi-transparent by default
        
        # Load Avatar Image
        # 使用路径工具获取资源路径
        image_path = get_resource_path("assets/theme/icons/huohuo_avatar.png")
        
        self.avatar_pixmap = None
        if os.path.exists(image_path):
            self.avatar_pixmap = QPixmap(image_path)
            # Scale to size
            self.avatar_pixmap = self.avatar_pixmap.scaled(
                self.size(), 
                Qt.AspectRatioMode.KeepAspectRatio, 
                Qt.TransformationMode.SmoothTransformation
            )
        else:
            print(f"Avatar not found at: {image_path}")

        # Animation
        self.anim = QPropertyAnimation(self, b"windowOpacity")
        self.anim.setDuration(200)
        
        self._drag_pos = None

    def showEvent(self, event):
        super().showEvent(event)
        if platform.system() == "Darwin":
            QTimer.singleShot(100, self._apply_macos_tweaks)

    def _apply_macos_tweaks(self):
        try:
            from Cocoa import NSApplication, NSWindowStyleMaskNonactivatingPanel, NSWindowCollectionBehaviorCanJoinAllSpaces
            
            app = NSApplication.sharedApplication()
            # Apply tweaks to all windows to ensure this one is covered
            for w in app.windows():
                if w.isVisible():
                    try:
                        w.setStyleMask_(w.styleMask() | NSWindowStyleMaskNonactivatingPanel)
                        w.setLevel_(25) # kCGStatusWindowLevel
                        w.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces)
                        if hasattr(w, 'setHidesOnDeactivate_'):
                            w.setHidesOnDeactivate_(False)
                    except Exception:
                        pass
        except Exception as e:
            print(f"MiniBall macOS tweak error: {e}")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Draw Image if available
        rect = self.rect()
        
        if self.avatar_pixmap:
            # Draw circular avatar
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(self.avatar_pixmap))
            
            # Since QBrush with texture tiles by default, we need to map coordinate? 
            # Or just use clipping.
            
            painter.save()
            
            # Clip to circle
            from PyQt6.QtGui import QPainterPath
            path = QPainterPath()
            path.addEllipse(0, 0, rect.width(), rect.height())
            painter.setClipPath(path)
            
            painter.drawPixmap(0, 0, self.avatar_pixmap)
            
            painter.restore()
            
            # Draw border/overlay on hover
            if self.hovered:
                painter.setBrush(QColor(255, 255, 255, 50)) # Light overlay
                painter.setPen(QColor(0, 150, 136, 200)) # Teal border
                painter.drawEllipse(rect.adjusted(1, 1, -1, -1))
                
        else:
            # Fallback to default Teal Circle with "Zzz"
            # Dynamic color based on hover
            if self.hovered:
                color = QColor(0, 150, 136, 220) # Teal, more opaque
            else:
                color = QColor(0, 150, 136, 150) # Teal, semi-transparent
                
            painter.setBrush(QBrush(color))
            painter.setPen(Qt.PenStyle.NoPen)
            
            # Draw circle
            painter.drawEllipse(rect)
            
            # Draw simple icon (e.g., 'Zzz' or a simple dot)
            painter.setPen(QColor(255, 255, 255, 200))
            font = painter.font()
            font.setBold(True)
            font.setPointSize(int(rect.height() * 0.3))
            painter.setFont(font)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "Zzz")

    def enterEvent(self, event):
        self.hovered = True
        self.update()
        self.setWindowOpacity(0.9) # More visible on hover
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = False
        self.update()
        self.setWindowOpacity(0.6) # Back to semi-transparent
        super().leaveEvent(event)



    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit()
            event.accept()
        else:
            event.ignore()

    # Re-implement click handling properly
    # We use a timer to differentiate single vs double click
    
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._drag_start_global = event.globalPosition().toPoint()
            self._click_timer_start = True
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton and self._drag_pos:
            current_global = event.globalPosition().toPoint()
            if (current_global - self._drag_start_global).manhattanLength() > 5:
                self._click_timer_start = False # Cancel click if dragged
                self.move(current_global - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = None
            if self._click_timer_start:
                 # It's a candidate for click.
                 # We wait 250ms. If double click happens, it will cancel this.
                 self._click_timer_start = False
                 self._pending_click = True
                 QTimer.singleShot(250, self._emit_click_if_pending)
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        self._pending_click = False # Cancel single click
        self.double_clicked.emit()
        super().mouseDoubleClickEvent(event)

    def _emit_click_if_pending(self):
        if getattr(self, '_pending_click', False):
            self.clicked.emit()
            self._pending_click = False
