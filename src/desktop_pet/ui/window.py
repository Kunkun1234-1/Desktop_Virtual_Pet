import sys
import threading
import os
import tempfile
import time
import gc
import platform
from ctypes import c_void_p

from ..utils.path_utils import get_resource_path

# macOS specific imports for window behavior
IS_MACOS = platform.system() == "Darwin"
IS_WINDOWS = platform.system() == "Windows"

if IS_MACOS:
    try:
        import objc
        from Cocoa import (
            NSWindow, 
            NSWindowStyleMaskNonactivatingPanel, 
            NSFloatingWindowLevel, 
            NSWindowCollectionBehaviorCanJoinAllSpaces, 
            NSWindowCollectionBehaviorFullScreenAuxiliary,
            NSWindowCollectionBehaviorMoveToActiveSpace,
            NSApplication
        )
        from AppKit import NSApplicationActivationPolicyAccessory
    except ImportError:
        print("pyobjc-framework-Cocoa not installed. macOS window behavior might be suboptimal.")
        IS_MACOS = False

if IS_WINDOWS:
    try:
        import ctypes
        from ctypes import windll
    except ImportError:
        IS_WINDOWS = False

from PyQt6.QtWidgets import QMainWindow, QApplication, QLabel, QMenu, QWidget, QInputDialog
from PyQt6.QtCore import Qt, QPoint, QPointF, QSize, QTimer, pyqtSignal, QObject, QThread, QUrl, QEvent, QEasingCurve, QPropertyAnimation, QRect, pyqtSlot, QMetaObject, Q_ARG
from PyQt6.QtGui import QMouseEvent, QPixmap, QAction, QPainter, QColor, QCursor, QFont, QMovie, QShortcut, QKeySequence, QIcon, QRegion
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtWebEngineCore import QWebEngineSettings
    from PyQt6.QtWebEngineCore import QWebEnginePage
    HAS_WEBENGINE = True
except ImportError:
    HAS_WEBENGINE = False
    print("PyQt6-WebEngine not found. Live2D will not work.")

from PyQt6.QtWidgets import QMainWindow, QApplication, QLabel, QMenu, QWidget, QInputDialog, QSystemTrayIcon
from ..core.state import StateManager, PetState
from ..core.worker import AIWorker
from ..core.config import ConfigManager
from ..features.ai_agent import AIAgent
from ..features.timer import TimerManager
from ..features.system_monitor import SystemMonitor
from ..features.voice_manager import VoiceManager
from ..features.clipboard_monitor import ClipboardMonitor
from ..features.screen_watcher import ScreenWatcher
from ..utils.screen_capture import ScreenCapture
from .chat_input import ChatInputWidget
from .menu import UnifiedMenu
from .screenshot_dialog import ScreenshotDialog
from .speech_bubble import SpeechBubbleWidget, BubbleStyle
from .mini_ball import MiniBall
from .timer_dialog import TimerDialog
from .timer_status import TimerStatusWindow
from .digital_clock import DigitalClockWidget
from .system_monitor_widget import SystemMonitorWidget
from .settings_dialog import SettingsDialog
import random
import json


if HAS_WEBENGINE:
    class LoggingWebPage(QWebEnginePage):
        def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):
            if isinstance(message, str) and message.startswith("__PET_EVT__ "):
                try:
                    evt = message.split(" ", 1)[1].strip()
                except Exception:
                    evt = ""

                print(f"pet_evt: {evt}")

                try:
                    win = getattr(self, "window", None)
                    if win is None:
                        win = getattr(self.parent(), "pet_window", None)
                except Exception:
                    win = None

                if win is not None:
                    if evt == "click":
                        QTimer.singleShot(0, win.on_pet_clicked)
                    elif evt == "dblclick":
                        QTimer.singleShot(0, win.start_chat)
                    elif evt == "contextmenu":
                        QTimer.singleShot(0, lambda: win.context_menu.show_at(QCursor.pos()))
                return

            print(f"js: {sourceID}:{lineNumber} {message}")


    class PetWebView(QWebEngineView):
        def __init__(self, pet_window: 'PetWindow'):
            super().__init__(pet_window)
            self.pet_window = pet_window
            self.setMouseTracking(True)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

class DragOverlay(QWidget):
    def __init__(self, pet_window: 'PetWindow'):
        super().__init__(pet_window)
        self.pet_window = pet_window
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._pressed_global: QPoint | None = None
        self._dragging = False

    def paintEvent(self, event):
        # Paint a nearly invisible background to ensure mouse events are captured on macOS
        # If fully transparent, macOS Cocoa might pass clicks through to the window below (WebEngine)
        painter = QPainter(self)
        painter.setBrush(QColor(0, 0, 0, 1)) # Alpha 1/255 (Not visible but interactable)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRect(self.rect())

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            try:
                self._pressed_global = event.globalPosition().toPoint()
            except Exception:
                self._pressed_global = event.globalPos()
            self._dragging = False
            event.accept()
            return
        elif event.button() == Qt.MouseButton.RightButton:
            # Force ensure overlay is on top before showing menu
            self.raise_()
            self.pet_window.context_menu.show_at(QCursor.pos())
            event.accept()
            return

        if event.button() == Qt.MouseButton.RightButton:
            self.pet_window.context_menu.show_at(QCursor.pos())
            event.accept()
            return

        event.ignore()

    def mouseMoveEvent(self, event):
        # Eye Tracking Update
        local = event.position() if hasattr(event, 'position') else QPointF(event.pos())
        self.pet_window._update_pointer_for_eye_tracking(local)

        # Dragging Logic
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            event.accept()
            return

        if self._pressed_global is None:
            event.ignore()
            return

        try:
            current_global = event.globalPosition().toPoint()
        except Exception:
            current_global = event.globalPos()

        if not self._dragging:
            if (current_global - self._pressed_global).manhattanLength() > 5:
                self._dragging = True

        if self._dragging:
            delta = current_global - self._pressed_global
            self.pet_window.move(self.pet_window.pos() + delta)
            self._pressed_global = current_global
            event.accept()
            return
        
        # Check if we need to unhide dock
        if self.pet_window.is_docked_hidden:
             self.pet_window.on_mouse_enter()

        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return

        if self._pressed_global is None:
            event.ignore()
            return

        was_dragging = self._dragging
        self._pressed_global = None
        self._dragging = False
            
        if was_dragging:
            self.pet_window._check_docking()
        else:
            # It was a click!
            try:
                local_pos = event.position().toPoint()
            except Exception:
                local_pos = event.pos()
            self.pet_window.on_pet_clicked(local_pos)
            
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pet_window.start_chat()
            event.accept()
            return
        event.ignore()

    def enterEvent(self, event):
        self.pet_window.on_mouse_enter()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.pet_window.on_mouse_leave()
        super().leaveEvent(event)

class PetWindow(QMainWindow):
    # Signals for worker tasks
    request_analyze_error = pyqtSignal(str)
    request_translate = pyqtSignal(str)
    request_explain_grammar = pyqtSignal(str)
    request_chat = pyqtSignal(str)
    request_analyze_image = pyqtSignal(object, str)
    request_start_listening = pyqtSignal()
    request_stop_listening = pyqtSignal()

    def __init__(self):
        super().__init__()
        
        # Initialize Managers
        self.config = ConfigManager()  # Cache reference to avoid repeated instantiation
        self.state_manager = StateManager()
        self.state_manager.add_observer(self.on_state_change)
        
        self.timer_manager = TimerManager()
        self.ai_agent = AIAgent(timer_manager=self.timer_manager)
        
        # Initialize Screen Watcher
        self.screen_watcher = ScreenWatcher(self)

        # Initialize AI Worker & Thread
        self.ai_thread = QThread()
        self.ai_worker = AIWorker(self.ai_agent, screen_watcher=self.screen_watcher)
        self.ai_worker.moveToThread(self.ai_thread)
        
        # Connect Worker Signals
        self.ai_worker.chat_finished.connect(self.on_ai_response)
        self.ai_worker.voice_finished.connect(self.on_ai_voice_response)
        self.ai_worker.timer_signal.connect(self.on_timer_start)
        self.ai_worker.error_occurred.connect(self.on_ai_error)
        self.ai_worker.listening_finished.connect(self.on_listening_finished)
        self.ai_worker.transcription_finished.connect(self.on_transcription_finished)
        
        # Connect new signals to worker slots
        self.request_analyze_error.connect(self.ai_worker.do_analyze_error)
        self.request_translate.connect(self.ai_worker.do_translate_text)
        self.request_explain_grammar.connect(self.ai_worker.do_explain_grammar)
        self.request_chat.connect(self.ai_worker.do_chat)
        self.request_analyze_image.connect(self.ai_worker.do_analyze_image)
        self.request_start_listening.connect(self.ai_worker.do_start_listening)
        self.request_stop_listening.connect(self.ai_worker.do_stop_listening)
        
        self.ai_thread.start()
        
        # REMOVED: Timer that was constantly raising overlay and potentially stealing focus
        # self.debug_z_timer = QTimer(self)
        # self.debug_z_timer.timeout.connect(self._force_overlay_top)
        # self.debug_z_timer.start(1000)

        # Initialize properties
        self.movie = QMovie() # Fallback
        self.movie.frameChanged.connect(self._update_mask_from_frame)
        self.webview = None
        self.web_ready = False
        self.live2d_model_loaded = False
        self._live2d_init_started_at = None
        self.live2d_poll_timer = None
        self.drag_overlay = None  # Initialize early
        self._web_pressed_global = None
        self._web_dragging = False
        self.screenshot_dialog = None  # Initialize screenshot dialog reference
        
        use_webengine = False
        if HAS_WEBENGINE:
            app = QApplication.instance()
            platform = app.platformName() if app else ""
            enable_live2d_default = "1"
            enable_live2d = os.getenv("PET_ENABLE_LIVE2D", enable_live2d_default) == "1"
            use_webengine = enable_live2d and platform not in {"offscreen", "minimal"}

        self._enable_live2d = use_webengine
        
        # Trigger initial state load
        self.on_state_change(self.state_manager.current_state)
        
        self.is_dragging = False
        self.drag_start_position = QPoint()
        self.drag_position = QPoint()
        self.m_drag = False # Init drag state
        self.m_DragPosition = QPoint()
        
        # Speech Bubble
        self.speech_bubble = SpeechBubbleWidget()
        
        # Digital Clock (Pomodoro)
        self.digital_clock = DigitalClockWidget()
        self.digital_clock.hide()
        
        # Timer Status Window (with pause/stop buttons)
        self.timer_status_window = TimerStatusWindow()
        self.timer_status_window.pause_requested.connect(self._on_timer_pause)
        self.timer_status_window.resume_requested.connect(self._on_timer_resume)
        self.timer_status_window.stop_requested.connect(self._on_timer_stop)
        self.timer_status_window.hide()
        
        # Audio Player
        self.player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.player.setAudioOutput(self.audio_output)
        self.player.mediaStatusChanged.connect(self.on_media_status_changed)
        
        # Game Loop
        self.game_timer = QTimer()
        self.game_timer.timeout.connect(self.game_loop)
        self.game_timer.start(100) # 10FPS for logic checks
        
        # System Monitor
        self.system_monitor = SystemMonitor()
        self.monitor_widget = SystemMonitorWidget()
        self.monitor_widget.hide()
        
        # Interaction State
        self.is_tail_master = False
        self.tail_master_timer = QTimer(self)
        self.tail_master_timer.setSingleShot(True)
        self.tail_master_timer.timeout.connect(self._end_tail_master)
        
        self.last_idle_switch = 0
        self.idle_switch_interval = 3000 # ms
        
        # Clipboard Monitor
        self.clipboard_monitor = ClipboardMonitor()
        self.clipboard_monitor.content_detected.connect(self._on_clipboard_content)
        
        # Setup UI
        self.init_ui()

        self._sync_webview_geometry()

        self.drag_overlay = None
            
        # Docking logic
        self.dock_side = None
        self.is_docked_hidden = False
        self.dock_hide_timer = QTimer(self)
        self.dock_hide_timer.setInterval(500)
        self.dock_hide_timer.setSingleShot(True)
        self.dock_hide_timer.timeout.connect(self._do_hide_dock)
        
        self.dock_animation = QPropertyAnimation(self, b"pos")
        self.dock_animation.setDuration(300)
        self.dock_animation.setEasingCurve(QEasingCurve.Type.OutQuad)
        
        self.init_context_menu()
        
        # Voice Manager (Text to Speech)
        # Pass self.player to reuse the same audio output if possible, 
        # or VoiceManager handles its own player.
        # Here we let VoiceManager handle its own for now, but ensure resources.
        self.voice_manager = VoiceManager(self)

        # Mini Ball for sleep mode
        self.mini_ball = None
        self.is_in_sleep_mode = False

        if self._enable_live2d:
            QTimer.singleShot(0, self._init_live2d_deferred)
        
        # Long Press for Menu
        self._press_timer = QTimer(self)
        self._press_timer.setInterval(500) # 500ms for long press
        self._press_timer.setSingleShot(True)
        self._press_timer.timeout.connect(self.on_long_press)
        
        # Timer to ensure DragOverlay stays on top and captures events
        self._overlay_timer = QTimer(self)
        self._overlay_timer.setInterval(2000)  # Reduced from 200ms to 2s to prevent excessive object creation
        self._overlay_timer.timeout.connect(self._ensure_drag_overlay_active)
        self._overlay_timer.start()

        # Periodic garbage collection timer (every 60 seconds)
        self._gc_timer = QTimer(self)
        self._gc_timer.setInterval(60000)
        self._gc_timer.timeout.connect(self._periodic_gc)
        self._gc_timer.start()

        # Throttle counters for game_loop
        self._game_loop_counter = 0
        self._last_monitor_color = {}

    def _update_mask_from_frame(self):
        if self._enable_live2d:
            return
            
        pixmap = self.movie.currentPixmap()
        if not pixmap.isNull():
            # Only update mask if pixmap actually changed to reduce CPU usage
            if not hasattr(self, '_last_mask_pixmap') or self._last_mask_pixmap != pixmap:
                # Scale to fit window
                scaled = pixmap.scaled(self.size(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
                self.setMask(scaled.mask())
                self._last_mask_pixmap = pixmap

    def _periodic_gc(self):
        """Periodically run garbage collection to reclaim leaked memory."""
        import gc
        import os
        collected = gc.collect()
        # Log memory usage for debugging
        try:
            import psutil
            process = psutil.Process(os.getpid())
            mem_mb = process.memory_info().rss / 1024 / 1024
            print(f"[Memory] GC collected {collected} objects. RSS: {mem_mb:.1f} MB")
            if mem_mb > 2000:  # Over 2 GB, aggressive cleanup
                print(f"[Memory] WARNING: High memory usage ({mem_mb:.1f} MB), running aggressive cleanup")
                self._aggressive_memory_cleanup()
        except Exception:
            print(f"[Memory] GC collected {collected} objects")

    def _aggressive_memory_cleanup(self):
        """Aggressive memory cleanup when usage is too high."""
        # 1. Trim AI conversation history
        if hasattr(self, 'ai_agent'):
            self.ai_agent.reset_conversation()
            print("[Memory] Reset AI conversation history")
        # 2. Clear voice manager temp files
        if hasattr(self, 'voice_manager'):
            self.voice_manager._cleanup_old_temp_files(force=True)
        # 3. Clear lru_cache
        from ..features.voice_manager import _get_cached_wav
        _get_cached_wav.cache_clear()
        print("[Memory] Cleared TTS cache")
        # 4. Force GC
        import gc
        gc.collect()
        gc.collect()  # Run twice to handle weak references

    def _init_live2d_deferred(self):
        if self.webview:
            return
        self.init_live2d()
        self._sync_webview_geometry()
        
    def _on_clipboard_content(self, text, type):
        enabled = self.config.get("clipboard_monitor_enabled", True)
        if not enabled:
            return
            
        mode = self.config.get("interaction_mode", "moe")
        
        if type == "error":
            if mode == "moe":
                msg = "呜...代码好像红了，要我帮忙分析吗？"
                actions = [("分析错误", lambda: self._trigger_analysis(text)), ("忽略", None)]
            else: # strict
                msg = "又是 Bug？拿来给我看看！"
                actions = [("拿去分析", lambda: self._trigger_analysis(text)), ("忽略", None)]
        elif type == "english":
            if mode == "moe":
                msg = "是英语学习资料吗？我可以帮忙翻译哦..."
                actions = [("翻译", lambda: self._trigger_translate(text)), ("语法解析", lambda: self._trigger_grammar(text)), ("忽略", None)]
            else:
                msg = "连这都看不懂？还得本大爷给你翻译..."
                actions = [("翻译", lambda: self._trigger_translate(text)), ("解释", lambda: self._trigger_grammar(text)), ("忽略", None)]
        else:
            return

        # Show bubble
        self.show_bubble(msg, duration=10000, actions=actions)

    def _trigger_analysis(self, text):
        self.show_bubble("正在分析错误...", 0, speak=True, speaker="huohuo", category="status")
        self.request_analyze_error.emit(text)

    def _trigger_translate(self, text):
        self.show_bubble("正在翻译...", 0, speak=True, speaker="huohuo", category="status")
        self.request_translate.emit(text)

    def _trigger_grammar(self, text):
        self.show_bubble("正在解析语法...", 0, speak=True, speaker="huohuo", category="status")
        self.request_explain_grammar.emit(text)

    def on_long_press(self):
        if not (QApplication.mouseButtons() & Qt.MouseButton.LeftButton):
            return
        try:
            current_pos = QCursor.pos()
        except Exception:
            return
        if (current_pos - self.drag_start_position).manhattanLength() < 5:
            self.context_menu.show_at(current_pos)

    def _update_pointer_for_eye_tracking(self, local_pos: QPointF):
        # Only update if webview is ready
        if self.webview and self.web_ready and self.live2d_model_loaded:
             # Convert to webview local coordinates if needed
             # Since overlay covers webview perfectly, local_pos should be correct
             x = int(local_pos.x())
             y = int(local_pos.y())
             self.webview.page().runJavaScript(f"updatePointer({x}, {y});")

    def _is_edge_docking_enabled(self) -> bool:
        return bool(self.config.get("edge_docking_enabled", True))

    def _sync_edge_docking_runtime(self):
        if self._is_edge_docking_enabled():
            return
        try:
            if self.dock_hide_timer.isActive():
                self.dock_hide_timer.stop()
        except Exception:
            pass
        try:
            self.dock_animation.stop()
        except Exception:
            pass
        if self.is_docked_hidden and self.dock_side:
            self._slide_dock(visible=True)
        self.dock_side = None
        self.is_docked_hidden = False

    def _check_docking(self):
        if not self._is_edge_docking_enabled():
            try:
                self.dock_hide_timer.stop()
            except Exception:
                pass
            self.dock_side = None
            self.is_docked_hidden = False
            return

        # Calculate distance to screen edges
        screen_geo = self.screen().availableGeometry()
        win_geo = self.frameGeometry()
        threshold = 30
        
        self.dock_side = None
        target_pos = win_geo.topLeft()
        
        # Check all 4 sides
        if abs(win_geo.left() - screen_geo.left()) < threshold:
            self.dock_side = 'left'
            target_pos.setX(screen_geo.left())
        elif abs(win_geo.right() - screen_geo.right()) < threshold:
            self.dock_side = 'right'
            target_pos.setX(screen_geo.right() - win_geo.width())
        elif abs(win_geo.top() - screen_geo.top()) < threshold:
            self.dock_side = 'top'
            target_pos.setY(screen_geo.top())
        elif abs(win_geo.bottom() - screen_geo.bottom()) < threshold:
            self.dock_side = 'bottom'
            target_pos.setY(screen_geo.bottom() - win_geo.height())
            
        if self.dock_side:
            self.move(target_pos)
            # Start timer to hide if mouse not inside
            if not self.geometry().contains(QCursor.pos()):
                self.dock_hide_timer.start()
        else:
            self.is_docked_hidden = False

    def _do_hide_dock(self):
        if not self._is_edge_docking_enabled():
            return
        if self.dock_side:
            self._slide_dock(visible=False)

    def _slide_dock(self, visible):
        if (not self._is_edge_docking_enabled()) and (not visible):
            return
        if not self.dock_side: return
        
        screen_geo = self.screen().availableGeometry()
        win_geo = self.frameGeometry()
        target_pos = win_geo.topLeft()
        
        # Calculate peek amount (25% of dimension)
        peek_x = int(win_geo.width() * 0.25)
        peek_y = int(win_geo.height() * 0.25)
        
        if visible:
            self.is_docked_hidden = False
            # Restore to edge
            if self.dock_side == 'left': target_pos.setX(screen_geo.left())
            elif self.dock_side == 'right': target_pos.setX(screen_geo.right() - win_geo.width())
            elif self.dock_side == 'top': target_pos.setY(screen_geo.top())
            elif self.dock_side == 'bottom': target_pos.setY(screen_geo.bottom() - win_geo.height())
        else:
            self.is_docked_hidden = True
            # Hide
            if self.dock_side == 'left': target_pos.setX(screen_geo.left() - win_geo.width() + peek_x)
            elif self.dock_side == 'right': target_pos.setX(screen_geo.right() - peek_x)
            elif self.dock_side == 'top': target_pos.setY(screen_geo.top() - win_geo.height() + peek_y)
            elif self.dock_side == 'bottom': target_pos.setY(screen_geo.bottom() - peek_y)
            
        self.dock_animation.setStartValue(self.pos())
        self.dock_animation.setEndValue(target_pos)
        self.dock_animation.start()

    def init_ui(self):
        # Window flags
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.NoDropShadowWindowHint |
            Qt.WindowType.WindowDoesNotAcceptFocus
        )
        # Prevent window from accepting focus
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        
        # Re-assert
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        
        self.resize(300, 300)
        
        # Initialize DragOverlay
        self.drag_overlay = DragOverlay(self)
        self.drag_overlay.resize(self.size())
        self.drag_overlay.show()
        
        # Center on screen
        screen = QApplication.primaryScreen().geometry()
        x = (screen.width() - self.width()) // 2
        y = (screen.height() - self.height()) // 2
        self.move(x, y)
        if IS_MACOS:
            self._apply_passive_tweaks(self)
        self._ensure_on_top()

    def showEvent(self, event):
        super().showEvent(event)
        print(f"DEBUG: PetWindow shown. Geometry: {self.geometry()}, FrameGeometry: {self.frameGeometry()}")
        if IS_MACOS:
            self._apply_passive_tweaks(self)
        self._ensure_on_top()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        print(f"DEBUG: PetWindow resized. New Size: {self.size()}")
        self._sync_webview_geometry()

    def init_live2d(self):
        try:
            self.webview = PetWebView(self) if 'PetWebView' in globals() else QWebEngineView(self)
            self.webview.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            # Make WebView transparent for mouse events so DragOverlay can handle them
            self.webview.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents) 
            self.webview.setStyleSheet("background: transparent;")
            self.webview.page().setBackgroundColor(Qt.GlobalColor.transparent)
            self.webview.setMouseTracking(True)
            self.webview.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            self.webview.installEventFilter(self)
            
            # Install event filter on child widgets (RenderWidgetHostView) to capture mouse events
            for child in self.webview.findChildren(QWidget):
                child.installEventFilter(self)
                
            # Use custom logging page
            self.web_page = LoggingWebPage(self.webview)
            self.web_page.setBackgroundColor(Qt.GlobalColor.transparent)
            self.webview.setPage(self.web_page)
            self.webview.setVisible(False)

            # Settings
            settings = self.webview.settings()
            settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
            settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
            
            # Load HTML
            html_path = get_resource_path("assets/live2d_viewer/index.html")
            if not os.path.exists(html_path):
                raise FileNotFoundError(f"Live2D HTML not found: {html_path}")
            url = QUrl.fromLocalFile(html_path)
            self._live2d_init_started_at = time.monotonic()
            self.webview.load(url)
            self.webview.loadFinished.connect(self.on_web_load_finished)
            self.webview.setVisible(False)
            
        except Exception as e:
            print(f"Live2D init failed: {e}")
            self.webview = None

    def eventFilter(self, obj, event):
        if obj is getattr(self, 'webview', None) or (getattr(self, 'webview', None) and obj in self.webview.findChildren(QWidget)):
            et = event.type()

            if et == QEvent.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton:
                    self.m_drag = True
                    try:
                        self.m_DragPosition = event.globalPosition().toPoint() - self.pos()
                    except Exception:
                        self.m_DragPosition = event.globalPos() - self.pos()
                    print("EventFilter: Mouse Down - Start Drag")
                    # Do NOT consume the event, let it pass to WebEngine for click handling
            
            elif et == QEvent.Type.MouseMove:
                if getattr(self, 'm_drag', False) and (event.buttons() & Qt.MouseButton.LeftButton):
                    try:
                        global_pos = event.globalPosition().toPoint()
                    except Exception:
                        global_pos = event.globalPos()
                    
                    self.move(global_pos - self.m_DragPosition)
                    # print("EventFilter: Dragging")
                    # Do NOT consume, let WebEngine update cursor/eyes
            
            elif et == QEvent.Type.MouseButtonRelease:
                if event.button() == Qt.MouseButton.LeftButton:
                    self.m_drag = False
                    print("EventFilter: Mouse Up - End Drag")
                    self._check_docking()

            if et == QEvent.Type.ContextMenu:
                if hasattr(self, 'context_menu'):
                    self.context_menu.show_at(QCursor.pos())
                return True
            
        return super().eventFilter(obj, event)

    def on_web_load_finished(self, ok):
        if ok:
            print("Webview loaded successfully.")
            self.web_ready = True
            # Start polling for model loaded
            self.live2d_poll_timer = QTimer(self)
            self.live2d_poll_timer.timeout.connect(self._poll_live2d_model_loaded)
            self.live2d_poll_timer.start(500)
        else:
            print("Webview failed to load.")
            self.web_ready = False
            if self.live2d_poll_timer:
                self.live2d_poll_timer.stop()
            self.live2d_model_loaded = False
            self._enable_live2d = False
            if self.webview:
                try:
                    self.webview.hide()
                    self.webview.deleteLater()
                except Exception:
                    pass
                self.webview = None
            self.show_bubble("Live2D 加载失败，已切换到静态模式", duration=4000, speak=False, category="status")
            self.on_state_change(self.state_manager.current_state)

    def _sync_webview_geometry(self):
        # Window is now 300x300, same as pet size
        rect = self.rect()
        
        # Apply mask to make outer area click-through to OS
        # We use a generous shape to avoid clipping the model while allowing clicks in corners
        if self._enable_live2d:
            self.setMask(QRegion(self.rect()))
        
        if self.webview:
            self.webview.setGeometry(rect)
            print(f"Debug: Webview geometry set to {self.webview.geometry()}")

            try:
                self.webview.show()
                # self.webview.raise_() # Do not force raise, let Qt handle stacking
            except Exception:
                pass
            
        # Ensure DragOverlay matches the interactive area (pet area)
        if self.drag_overlay:
            self.drag_overlay.setGeometry(rect)
            self.drag_overlay.raise_()
            print(f"DEBUG: DragOverlay geometry set to {self.drag_overlay.geometry()}")

    def _poll_live2d_model_loaded(self):
        if not self.webview or not self.web_ready:
            return

        if self._live2d_init_started_at is not None:
            if time.monotonic() - self._live2d_init_started_at > 10.0:
                if self.live2d_poll_timer:
                    self.live2d_poll_timer.stop()
                self.live2d_model_loaded = False
                self.web_ready = False
                self._enable_live2d = False
                try:
                    self.webview.hide()
                    self.webview.deleteLater()
                except Exception:
                    pass
                self.webview = None
                self.show_bubble("Live2D 模型加载超时，已切换到静态模式", duration=4000, speak=False, category="status")
                self.on_state_change(self.state_manager.current_state)
                return

        self.webview.page().runJavaScript(
            "window.__pet_model_loaded === true",
            self._on_live2d_model_loaded_result,
        )

    def _on_live2d_model_loaded_result(self, result):
        is_loaded = bool(result)
        if not is_loaded:
            return

        self.live2d_model_loaded = True
        if self.live2d_poll_timer:
            self.live2d_poll_timer.stop()
        if self.webview:
            self.webview.setVisible(True)
        self._sync_webview_geometry()
        self.on_state_change(self.state_manager.current_state)

    def init_context_menu(self):
        self.context_menu = UnifiedMenu(self)
        
        # Connect signals
        self.context_menu.chat_requested.connect(self.start_chat)
        self.context_menu.screen_analysis_requested.connect(self.handle_screen_analysis)
        self.context_menu.timer_requested.connect(self.start_pomodoro)
        self.context_menu.settings_requested.connect(self.handle_settings)
        self.context_menu.style_change_requested.connect(self.handle_style_change)
        self.context_menu.hide_requested.connect(self.enter_sleep_mode) # Use enter_sleep_mode instead of hide
        self.context_menu.quit_requested.connect(QApplication.instance().quit)
        self.context_menu.clipboard_action_triggered.connect(self.handle_clipboard_action)
        
        # Connect menu hide signal to restore drag functionality
        self.context_menu.hidden.connect(self._on_menu_hidden)

    def _ensure_on_top(self):
        # Only raise if we are not the active window (to avoid fighting)
        # On macOS, just calling raise_() is usually safe and necessary for "Always on Top" simulation
        # BUT: Calling raise_() too often can steal focus. 
        # Since we use WindowStaysOnTopHint, we shouldn't need to call raise_() frequently.
        pass
        
        # Ensure DragOverlay is also raised if it exists
        if self.drag_overlay:
            self.drag_overlay.raise_()
    
    def _ensure_drag_overlay_active(self):
        """Ensure DragOverlay is active and can capture mouse events"""
        if self.drag_overlay and self.drag_overlay.isVisible():
            self.drag_overlay.raise_()
            self.drag_overlay.setMouseTracking(True)
    
    def _on_menu_hidden(self):
        """Called when context menu is hidden, restore drag functionality"""
        # Reset drag state to ensure clean state
        if self.drag_overlay:
            self.drag_overlay._pressed_global = None
            self.drag_overlay._dragging = False
            # Ensure drag overlay is on top and can receive events
            self.drag_overlay.raise_()
            # Force update to ensure mouse events are captured
            self.drag_overlay.update()
        # Also ensure the main window can receive events
        self.raise_()
        self.activateWindow()

    def on_state_change(self, new_state: PetState):
        print(f"State changed to: {new_state}")
        
        # Live2D Control
        if self.webview and self.web_ready and self.live2d_model_loaded:
            # Map state to motion/expression
            # Example mapping
            motion_group = "Idle"
            expression = None # default to normal face
            
            if new_state == PetState.WORKING:
                motion_group = "qizi" # Example from vtube
                # Randomly pick an expression for working
                expression = random.choice(["qizi1", "qizi2"])
            elif new_state == PetState.LISTENING:
                motion_group = "haoqi"
                expression = None
            elif new_state == PetState.THINKING:
                motion_group = "linghun"
                expression = None
            elif new_state == PetState.SPEAKING:
                motion_group = "TapBody"
                expression = None
            elif new_state == PetState.TIRED:
                motion_group = "Sleep" # Mapped to keshui
                expression = "baozhen" # Holding pillow
            elif new_state == PetState.FAINT:
                motion_group = "Sleep" # Mapped to keshui
                expression = "cry" # Crying
            elif new_state == PetState.DIZZY:
                motion_group = "linghun" # Out of body/dizzy
                expression = "white eyes" # Rolling eyes
            elif new_state == PetState.TAIL_MASTER:
                motion_group = "AngryThrow" # Explicitly mapped to zhentou
                expression = "angry" # Angry face
            elif new_state == PetState.HAPPY:
                motion_group = "FlickHead"
                expression = None # Use manual parameter setting for smile
            elif new_state == PetState.SPEAKING:
                motion_group = "TapBody"
                expression = "white eyes" # Annoyed/Rolling eyes
            
            # Call JS
            self.webview.page().runJavaScript(f"triggerMotion('{motion_group}');")
            if expression:
                self.webview.page().runJavaScript(f"setExpression('{expression}');")
            else:
                # Explicitly reset expression to clear props/faces
                self.webview.page().runJavaScript("setExpression('reset');")

            # Custom parameter overrides for states that need it (e.g. HAPPY smile)
            if new_state == PetState.HAPPY:
                 self.webview.page().runJavaScript("setParam('ParamEyeLSmile', 1.0); setParam('ParamEyeRSmile', 1.0); setParam('ParamMouthForm', 1.0); setParam('ParamCheek', 1.0);")
            
        # Ensure Overlay stays on top after state change interactions
        self._ensure_on_top()

        # Fallback to GIF/PNG logic for safety or if webview fails visually
        self.image_path = self.state_manager.get_animation_for_state(new_state)
        
        if self.image_path.lower().endswith('.gif'):
            self.movie.stop()
            self.movie.setFileName(self.image_path)
            if self.movie.isValid():
                self.movie.start()
        else:
            self.movie.stop()
            # Handle static PNG mask
            if not self._enable_live2d and os.path.exists(self.image_path):
                 pixmap = QPixmap(self.image_path)
                 if not pixmap.isNull():
                     scaled = pixmap.scaled(self.size(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
                     self.setMask(scaled.mask())
            
        self.update() # Trigger repaint

    def _update_system_monitor(self):
        if not self.config.get("system_monitor_enabled", True):
            return

        # Sample stats
        cpu = self.system_monitor.get_cpu_usage()
        mem = self.system_monitor.get_memory_usage()
        
        # Update widget
        self.monitor_widget.update_stats(cpu, mem)
        
        # Reactive State Logic (Only if not in critical interaction states)
        current = self.state_manager.current_state
        critical_states = {PetState.SPEAKING, PetState.LISTENING, PetState.THINKING, PetState.WORKING, PetState.TAIL_MASTER}
        
        if current not in critical_states:
            if cpu > 90:
                if current != PetState.FAINT:
                    self.state_manager.set_state(PetState.FAINT)
                    self.show_bubble("系统过载... (System Overload...)")
            elif cpu > 80:
                if current != PetState.TIRED:
                    self.state_manager.set_state(PetState.TIRED)
            elif mem > 95:
                if current != PetState.DIZZY:
                    self.state_manager.set_state(PetState.DIZZY)
            else:
                # Recover from load states
                if current in {PetState.FAINT, PetState.TIRED, PetState.DIZZY}:
                    self.state_manager.set_state(PetState.IDLE)

    def _handle_idle_animations(self):
        current = self.state_manager.current_state
        if current != PetState.IDLE:
            return
            
        import time
        now = time.time() * 1000
        if now - self.last_idle_switch > self.idle_switch_interval:
            self.last_idle_switch = now
            # Randomize next interval (1-3s + duration)
            self.idle_switch_interval = random.randint(3000, 6000) 
            
            # Trigger random motion
            if self.webview and self.web_ready and self.live2d_model_loaded:
                # Randomly pick a motion from available 'idle-like' motions
                # We can use 'Idle', 'TapBody' (head shake), or even 'haoqi' for variety
                motions = ["Idle", "TapBody", "FlickHead"] 
                chosen_motion = random.choice(motions)
                
                # If we pick a motion that might have associated expressions (like TapBody which we mapped to yaotou/shake),
                # we should ensure the expression is reset or appropriate.
                # Since we auto-reset expression on IDLE state change, we are safe unless the motion itself sets a parameter permanently.
                
                self.webview.page().runJavaScript(f"triggerMotion('{chosen_motion}');")
                
                # Also occasionally blink or change expression briefly?
                # For now, let's keep expression as 'reset' (default face) to avoid getting stuck with white eyes.
                self.webview.page().runJavaScript("setExpression('reset');")

    def game_loop(self):
        self._game_loop_counter += 1
        self._sync_edge_docking_runtime()

        # Throttle system monitor to every 10th iteration (1 second instead of 100ms)
        system_monitor_enabled = self.config.get("system_monitor_enabled", True)
        if system_monitor_enabled and self._game_loop_counter % 10 == 0:
            self._update_system_monitor()
        self._handle_idle_animations()
        
        # Update timer status window if timer is active
        remaining = self.timer_manager.get_remaining_time()
        if remaining is not None and self.timer_status_window is not None:
            # Update timer status window
            try:
                self.timer_status_window.update_time(remaining)
                if not self.timer_status_window.isVisible():
                    self.timer_status_window.show()
                    if IS_MACOS:
                        self._apply_passive_tweaks(self.timer_status_window)
                    self._update_timer_status_position()
            except RuntimeError:
                # Timer status window was deleted, recreate it
                self.timer_status_window = TimerStatusWindow()
                self.timer_status_window.pause_requested.connect(self._on_timer_pause)
                self.timer_status_window.resume_requested.connect(self._on_timer_resume)
                self.timer_status_window.stop_requested.connect(self._on_timer_stop)
                self.timer_status_window.update_time(remaining)
                self.timer_status_window.show()
                if IS_MACOS:
                    self._apply_passive_tweaks(self.timer_status_window)
                self._update_timer_status_position()
        else:
            if self.timer_status_window is not None and self.timer_status_window.isVisible():
                self.timer_status_window.hide()
        
        if system_monitor_enabled and self._game_loop_counter % 10 == 0:
            if not self.monitor_widget.isVisible():
                self.monitor_widget.show()
                if IS_MACOS:
                    self._apply_passive_tweaks(self.monitor_widget)
            self._update_monitor_position()
        elif not system_monitor_enabled:
            if self.monitor_widget.isVisible():
                self.monitor_widget.hide()
                
        # Throttle eye tracking to every 3rd iteration (300ms)
        if self._game_loop_counter % 3 == 0 and self.webview and self.web_ready and self.live2d_model_loaded:
            pos = QCursor.pos()
            if self.geometry().contains(pos):
                local = self.mapFromGlobal(pos)
                self._update_pointer_for_eye_tracking(QPointF(local))

    def _update_monitor_position(self):
        pet_geo = self.frameGeometry()
        mon_width = self.monitor_widget.width()
        mon_height = self.monitor_widget.height()
        
        # Position: Right side of pet
        target_x = pet_geo.right() + 5
        target_y = pet_geo.bottom() - mon_height # Align bottom
        
        # Screen clamp
        screen = self.screen().availableGeometry()
        if target_x + mon_width > screen.right():
            # Move to left side
            target_x = pet_geo.left() - mon_width - 5
            
        self.monitor_widget.move(target_x, target_y)
        # self.monitor_widget.raise_() # Removed to prevent focus stealing loop

    def _update_clock_position(self):
        # Position clock above pet
        pet_geo = self.frameGeometry()
        clock_width = self.digital_clock.width()
        clock_height = self.digital_clock.height()
        
        target_x = pet_geo.center().x() - clock_width // 2
        # Above pet head. Window top is at y. 
        # Let's put it 10px above window top.
        target_y = pet_geo.top() - clock_height - 10
        
        # Screen clamp
        screen = self.screen().availableGeometry()
        if target_y < screen.top():
            target_y = screen.top() + 10
            # If constrained at top, maybe move sideways or overlap
            
        if target_x < screen.left(): target_x = screen.left() + 10
        if target_x + clock_width > screen.right(): target_x = screen.right() - clock_width - 10
        
        self.digital_clock.move(target_x, target_y)
        # self.digital_clock.raise_() # Removed to prevent focus stealing loop
        
    def _update_timer_status_position(self):
        # Position timer status window above pet
        if self.timer_status_window is None:
            return
        pet_geo = self.frameGeometry()
        status_width = self.timer_status_window.width()
        status_height = self.timer_status_window.height()
        
        target_x = pet_geo.center().x() - status_width // 2
        # Above pet head. Window top is at y. 
        # Let's put it 10px above window top.
        target_y = pet_geo.top() - status_height - 10
        
        # Screen clamp
        screen = self.screen().availableGeometry()
        if target_y < screen.top():
            target_y = screen.top() + 10
            
        if target_x < screen.left(): target_x = screen.left() + 10
        if target_x + status_width > screen.right(): target_x = screen.right() - status_width - 10
        
        self.timer_status_window.move(target_x, target_y)
        
    def show_bubble(self, text, duration=5000, actions=None, speak=True, speaker="huohuo", category="feedback"):
        """显示语音气泡，可选播放语音
        
        Args:
            text: 显示的文本
            duration: 显示时长（毫秒）
            actions: 动作按钮
            speak: 是否播放语音（默认True）
            speaker: 语音说话人（默认"huohuo"）
            category: 语音类别（默认"feedback"）
        """
        # 如果启用语音播放且duration为0，则等待语音播放完成
        wait_for_voice = speak and text and duration == 0
        self.speech_bubble.set_text(text, duration, actions, wait_for_voice)
        if IS_MACOS:
             self._apply_passive_tweaks(self.speech_bubble)
        self._update_bubble_position()
        
        # 播放语音（如果启用且文本不为空）
        if speak and text and hasattr(self, 'voice_manager') and self.voice_manager:
            try:
                self.voice_manager.speak(text, category, speaker)
            except Exception as e:
                print(f"语音播放失败: {e}")

    def _update_bubble_position(self):
        if not self.speech_bubble.isVisible():
            return
            
        pet_geo = self.frameGeometry()
        bubble_width = self.speech_bubble.width()
        bubble_height = self.speech_bubble.height()
        
        # Center horizontally relative to pet
        target_x = pet_geo.center().x() - bubble_width // 2
        
        # Position above pet
        # If Comic style, the pointer is at the bottom, so we position it 
        # so the pointer points to the head.
        # Head is approx at pet_geo.top() + 100 (since window is 400, pet is 300)
        
        target_y = pet_geo.top() - bubble_height + 40 # Default overlap
        
        # Screen clamp
        screen = self.screen().availableGeometry()
        if target_y < screen.top():
            target_y = screen.top() + 10
            
        if target_x < screen.left(): target_x = screen.left() + 10
        if target_x + bubble_width > screen.right(): target_x = screen.right() - bubble_width - 10
        
        self.speech_bubble.move(target_x, target_y)
        # self.speech_bubble.raise_() # Removed to prevent focus stealing loop

    def handle_style_change(self):
        try:
            current = self.speech_bubble.current_style
            new_style = BubbleStyle.COMIC if current == BubbleStyle.SCI_FI else BubbleStyle.SCI_FI
            self.speech_bubble.set_style(new_style)
            style_name = "漫画" if new_style == BubbleStyle.COMIC else "科幻"
            msg = f"已切换到 {style_name} 风格"
            self.show_bubble(msg)
            try:
                self.voice_manager.speak(msg, "feedback", "huohuo")
            except Exception as e:
                print(f"Voice speak failed: {e}")
        except Exception as e:
            print(f"Style change failed: {e}")
            self.show_bubble("切换气泡风格失败，已保持当前样式", speak=True, speaker="huohuo", category="feedback")

    def clear_bubble(self):
        self.speech_bubble.hide_bubble()
        
        # Return to idle if strictly speaking
        if self.state_manager.current_state == PetState.SPEAKING:
             self.state_manager.set_state(PetState.IDLE)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Debug: Draw red border to show window extent
        # painter.setPen(QColor(255, 0, 0))
        # painter.setBrush(Qt.BrushStyle.NoBrush)
        # painter.drawRect(0, 0, self.width()-1, self.height()-1)
        
        # Draw Pet
        # Window is 300x300, so draw full size
        pet_rect_size = 300
        pet_x = 0
        pet_y = 0
        
        try:
            # Draw static image if webview is not active OR as a fallback background
            # If Live2D is loaded, we usually don't draw static image to avoid ghosting.
            # However, if user reports "disappearing", let's keep drawing a placeholder 
            # or the static image with low opacity if we suspect Live2D is invisible.
            
            live2d_ready = bool(
                getattr(self, "_enable_live2d", False)
                and self.webview
                and self.web_ready
                and self.live2d_model_loaded
            )
            should_draw_static = not live2d_ready
            
            if should_draw_static:
                pixmap = None
                if self.movie.isValid() and self.movie.state() == QMovie.MovieState.Running:
                    pixmap = self.movie.currentPixmap()
                else:
                    # Only try to load image if path exists
                    if os.path.exists(self.image_path):
                        pixmap = QPixmap(self.image_path)
                    
                if pixmap and not pixmap.isNull():
                    painter.drawPixmap(pet_x, pet_y, pet_rect_size, pet_rect_size, pixmap)
                else:
                    self._draw_placeholder(painter, pet_x, pet_y, pet_rect_size)
            else:
                pass

        except Exception as e:
            print(f"Draw error: {e}")
            
        # Draw Bubble if text exists
        # REMOVED: using SpeechBubbleWidget instead

    # def _draw_bubble(self, painter):
    #     # Simple bubble on top
    #     bubble_rect = self.rect().adjusted(20, 0, -20, -320)
    #     
    #     painter.setBrush(QColor(255, 255, 255, 240))
    #     painter.setPen(QColor(0, 0, 0))
    #     painter.drawRoundedRect(bubble_rect, 15, 15)
    #     
    #     painter.setFont(QFont("Arial", 12))
    #     painter.drawText(bubble_rect, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.bubble_text)

    def _draw_placeholder(self, painter, x, y, size):
        # Color based on state
        color_map = {
            PetState.IDLE: QColor(100, 150, 255, 200),
            PetState.WORKING: QColor(255, 150, 100, 200),
            PetState.LISTENING: QColor(100, 255, 100, 200),
            PetState.THINKING: QColor(200, 100, 255, 200),
            PetState.SPEAKING: QColor(255, 255, 100, 200)
        }
        
        current_state = self.state_manager.current_state
        color = color_map.get(current_state, QColor(100, 150, 255, 200))
        
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(x, y, size, size)
        
        # Draw text
        painter.setPen(QColor(255, 255, 255))
        painter.drawText(x, y, size, size, Qt.AlignmentFlag.AlignCenter, f"Pet: {current_state.value}")

    def on_mouse_enter(self):
        self.dock_hide_timer.stop()
        if self.is_docked_hidden:
            self._slide_dock(visible=True)

    def on_mouse_leave(self):
        if self.dock_side and self._is_edge_docking_enabled():
            self.dock_hide_timer.start()

    def mousePressEvent(self, event):
        # Allow dragging if clicking on static image (background)
        # But if clicking on DragOverlay, that event is handled by DragOverlay.
        # This handler is for the main window itself (the fallback background).
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_dragging = True
            self.drag_start_position = event.globalPosition().toPoint()
            self._press_timer.start() # Start Long Press Timer
            self.drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
        elif event.button() == Qt.MouseButton.RightButton:
            self.context_menu.show_at(QCursor.pos())

    def mouseMoveEvent(self, event):
        if self.is_dragging and event.buttons() & Qt.MouseButton.LeftButton:
            current_pos = event.globalPosition().toPoint()
            if (current_pos - self.drag_start_position).manhattanLength() > 5:
                self._press_timer.stop() # Cancel long press
                self.move(current_pos - self.drag_position)
                
                # Update attachments
                if self.digital_clock.isVisible():
                    self._update_clock_position()
                if self.timer_status_window is not None and self.timer_status_window.isVisible():
                    self._update_timer_status_position()
                if self.speech_bubble.isVisible():
                    self._update_bubble_position()
                    
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_timer.stop() # Cancel long press
            
            if self.is_dragging:
                self.is_dragging = False
                self._check_docking() # Add docking check for fallback mode
                # Check if it was a click (small movement)
                release_pos = event.globalPosition().toPoint()
                dist = (release_pos - self.drag_start_position).manhattanLength()
                
                if dist < 5: # Threshold for click
                    self.on_pet_clicked()
                
    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            print("Double click detected in PetWindow")
            self.start_chat()

    def on_pet_clicked(self, pos=None):
        # Trigger interaction
        print(f"Pet clicked! Pos: {pos}")
        
        # If in sleep mode via mini ball, ignore main window clicks
        if self.is_in_sleep_mode:
            return
        
        # If in sleep/faint mode, maybe wake up?
        if self.state_manager.current_state in {PetState.FAINT, PetState.TIRED, PetState.SLEEPING}:
            self.state_manager.set_state(PetState.IDLE)
            self.show_bubble("我醒了...")
            return

        # Hit Testing Logic
        # Default behavior (random) if no pos provided
        action = random.choice(["poke", "rub", "headpat"])
        
        if pos:
            # Pos is relative to Webview (300x300)
            x = pos.x()
            y = pos.y()
            
            # Tail Area: Bottom Right (Approximation)
            # Adjust these coordinates based on actual model layout
            if x > 180 and y > 180:
                self.is_tail_master = True
            else:
                self.is_tail_master = False
                
                # Head Area: Top
                if y < 120:
                    action = random.choice(["rub", "headpat"])
                else:
                    action = "poke"

        if self.is_tail_master:
            msg = random.choice([
                "别碰我！(Don't touch me!)",
                "你惹怒了本大爷！",
                "凡人，休得无礼！"
            ])
            self.show_bubble(msg, speak=True, speaker="tail", category="feedback")
            self.state_manager.set_state(PetState.TAIL_MASTER)
            return

        # Huohuo Interactions
        if action == "poke":
            self.state_manager.set_state(PetState.SPEAKING)
            # Randomize dialogue
            dialogues = [
                "干嘛戳我？",
                "好痒...",
                "你再戳一下试试？",
                "呜..."
            ]
            msg = random.choice(dialogues)
            self.show_bubble(msg, speak=True, speaker="huohuo", category="feedback")
            QTimer.singleShot(2000, lambda: self.state_manager.set_state(PetState.IDLE))
        elif action in ["rub", "headpat"]:
            self.state_manager.set_state(PetState.HAPPY)
            dialogues = [
                "嘿嘿...",
                "好舒服...",
                "蹭蹭~",
                "最喜欢主人了！",
                "你的手很暖..."
            ]
            if action == "headpat":
                dialogues.extend(["摸摸头...", "乖巧.jpg", "我也想摸摸你..."])
                
            msg = random.choice(dialogues)
            self.show_bubble(msg, speak=True, speaker="huohuo", category="feedback")
            QTimer.singleShot(2000, lambda: self.state_manager.set_state(PetState.IDLE))
        else:
             # Just idle reaction or motion without voice
             if self.webview and self.web_ready:
                 self.webview.page().runJavaScript("triggerMotion('FlickHead');")

    def _apply_passive_tweaks(self, widget):
        # Helper to apply macOS tweaks to secondary windows
        if not IS_MACOS: return
        try:
            ns_view = objc.objc_object(c_void_p=int(widget.winId()))
            ns_window = ns_view.window()
            if not ns_window: return
            
            # Level = 25 (Floating)
            ns_window.setLevel_(25)
            # Collection Behavior
            ns_window.setCollectionBehavior_(
                NSWindowCollectionBehaviorCanJoinAllSpaces | 
                NSWindowCollectionBehaviorFullScreenAuxiliary
            )
            # Non-activating
            mask = ns_window.styleMask()
            ns_window.setStyleMask_(mask | NSWindowStyleMaskNonactivatingPanel)
        except Exception:
            pass
            
    def start_chat(self):
        # Open chat input
        # We need a chat input widget
        if not hasattr(self, 'chat_input'):
            self.chat_input = ChatInputWidget(self)
            self.chat_input.message_sent.connect(self.handle_chat_submit)
            # 连接语音和模型切换信号 - 修复缺失的功能
            self.chat_input.voice_toggled.connect(self.on_voice_toggled)
            self.chat_input.model_toggle_requested.connect(self.on_model_toggle_requested)
            # 连接截屏信号 - 修复截屏按钮无法调用的问题
            self.chat_input.screenshot_requested.connect(self.handle_screen_analysis)
            # 连接新建对话信号 - 修复新建对话按钮无法使用的问题
            self.chat_input.new_chat_requested.connect(self.on_new_chat_requested)
            
        # Position near pet
        geo = self.frameGeometry()
        anchor = geo.center()
        self.chat_input.show_at(anchor)
        
    def handle_chat_submit(self, text):
        if not text.strip(): return
        
        # Show user text in bubble，同时播放用户消息的语音
        self.show_bubble(text, speak=True, speaker="huohuo", category="dialogue")
        self.state_manager.set_state(PetState.THINKING)
        
        # Add user message to chat history if chat window is open
        if hasattr(self, 'chat_input') and self.chat_input and self.chat_input.isVisible():
            self.chat_input.add_message(text, is_user=True)
        
        # Send to AI Worker
        # Send to AI Worker via signal
        self.request_chat.emit(text)
        
    def on_ai_response(self, response_list, emotion):
        # Handle list response
        # We can chain them or just show the first/concatenate?
        # The design allows for multi-turn response (Huohuo then Tail).
        # We should probably play them in sequence using a queue, 
        # but for now let's simplify: Show text of first, play audio of first, then chain?
        
        # Actually, VoiceManager might handle the queueing of audio.
        # But for text bubbles, we need to update them.
        
        if not response_list:
            self.state_manager.set_state(PetState.IDLE)
            return

        # Update Screenshot Dialog if open
        if hasattr(self, 'screenshot_dialog') and self.screenshot_dialog and self.screenshot_dialog.isVisible():
             full_text = "\n".join([item.get("text", "") for item in response_list])
             self.screenshot_dialog.display_result(full_text)

        # 判断是否为截屏分析（基于emotion参数或内容特征）
        is_screenshot_analysis = (emotion == "screenshot_analysis" or 
                                (hasattr(self, 'screenshot_dialog') and 
                                 self.screenshot_dialog and 
                                 self.screenshot_dialog.isVisible()))
        
        if is_screenshot_analysis:
            # 截屏分析也使用双角色回复，与普通聊天保持一致
            print(f"截屏分析回复：处理 {len(response_list)} 个回复")
            self._play_response_sequence(response_list, 0)
        else:
            # 普通聊天回复 - 使用序列播放
            print(f"普通聊天回复：处理 {len(response_list)} 个回复")
            self._play_response_sequence(response_list, 0)
        
    def _play_response_sequence(self, response_list, index):
        """播放响应序列中的单个项目，使用统一的语音管理"""
        if index >= len(response_list):
            self.state_manager.set_state(PetState.IDLE)
            return
            
        item = response_list[index]
        speaker = item.get("speaker", "huohuo")
        text = item.get("text", "")
        audio = item.get("audio")  # Audio content bytes (may be pre-generated by AI Agent)
        
        # Determine emotion state mapping
        state = PetState.SPEAKING
        if speaker == "tail":
            self.is_tail_master = True
        else:
            self.is_tail_master = False
            
        self.state_manager.set_state(state)
        
        # Show text in bubble - 不在这里播放语音
        self.show_bubble(text, duration=0, speak=False, speaker=speaker, category="dialogue")
        
        # Add to chat window history if it's open
        if hasattr(self, 'chat_input') and self.chat_input and self.chat_input.isVisible():
            self.chat_input.add_message(text, is_user=False)
        
        # 统一使用 voice_manager 播放语音（只调用一次）
        # 如果 AI Agent 已经生成了音频，使用预生成的音频
        # 否则让 voice_manager 生成
        try:
            if audio and isinstance(audio, bytes) and len(audio) > 0:
                # 使用预生成的音频，直接播放
                # 清空之前的队列避免重复
                if not self.voice_manager.is_playing_sequence:
                    self.voice_manager.playback_queue.clear()
                
                self.voice_manager.playback_queue.append({
                    "text": text,
                    "audio": audio,
                    "speaker": speaker
                })
                
                if not self.voice_manager.is_playing_sequence:
                    self.voice_manager.is_playing_sequence = True
                    self.voice_manager._play_next()
                
                # 估算播放时长
                estimated_duration = min(len(audio) * 0.0005 * 1000, len(text) * 200 + 2000)
            else:
                # 没有预生成的音频，让 voice_manager 生成并播放
                # 注意：voice_manager.speak 会处理队列，不需要手动管理
                if self.voice_manager.config.get("voice_mode_enabled", False):
                    self.voice_manager.speak(text, "dialogue", speaker)
                
                # 估算 TTS 生成和播放时间
                estimated_duration = len(text) * 200 + 2000
            
            # 等待播放完成后继续下一个
            QTimer.singleShot(int(estimated_duration) + 500, lambda idx=index+1: self._play_response_sequence(response_list, idx))
            
        except Exception as e:
            print(f"语音播放错误: {e}")
            # 如果播放失败，仍然继续下一个回复
            estimated_duration = len(text) * 150 + 1000
            QTimer.singleShot(int(estimated_duration), lambda idx=index+1: self._play_response_sequence(response_list, idx))

    def on_ai_voice_response(self, response_list, emotion):
        # Same as on_ai_response
        self.on_ai_response(response_list, emotion)

    def on_timer_start(self, duration, response_list):
        self.timer_manager.start_timer(duration)
        self.on_ai_response(response_list, "working")
        
        # Show timer status
        # self.digital_clock.show() 
        # Actually we have a new TimerStatusWindow?
        # Let's stick to DigitalClock for now as it's integrated in window.py
        self.digital_clock.show()
        if IS_MACOS: self._apply_passive_tweaks(self.digital_clock)
        self._update_clock_position()

    def on_ai_error(self, error_msg):
        self.show_bubble(f"出错了: {error_msg}", speak=True, speaker="huohuo", category="feedback")
        self.state_manager.set_state(PetState.DIZZY)
        QTimer.singleShot(3000, lambda: self.state_manager.set_state(PetState.IDLE))

    def on_listening_finished(self):
        self.state_manager.set_state(PetState.THINKING)
        self.show_bubble("听到了，正在思考...", speak=True, speaker="huohuo", category="status")
        # 重置聊天输入的录制状态
        if hasattr(self, 'chat_input') and self.chat_input:
            self.chat_input.set_recording_state(False)

    def on_transcription_finished(self, text):
        self.show_bubble(f"听到了: {text}")

    def on_media_status_changed(self, status):
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            # Audio finished
            pass

    def on_voice_finished(self):
        """语音播放完成时的回调"""
        try:
            if hasattr(self, 'speech_bubble'):
                self.speech_bubble.on_voice_finished()
        except Exception as e:
            print(f"处理语音完成通知失败: {e}")

    def handle_screen_analysis(self):
        """处理截屏分析请求，包含完整的错误处理"""
        try:
            print("🖥️ 开始截屏分析流程...")
            self.show_bubble("正在截屏...", speak=True, speaker="huohuo", category="status")
            
            # 1. Capture Screen
            print("📸 正在捕获屏幕...")
            
            # 先检查屏幕录制权限
            has_screen_perm = True
            try:
                from Quartz import CGPreflightScreenCaptureAccess, CGRequestScreenCaptureAccess
                if not CGPreflightScreenCaptureAccess():
                    has_screen_perm = False
                    CGRequestScreenCaptureAccess()
                    print("❌ 缺少屏幕录制权限")
                    self.show_bubble(
                        "需要「屏幕录制」权限，请在系统设置中授权后重试",
                        speak=True, speaker="huohuo", category="feedback"
                    )
                    try:
                        import subprocess as _sp
                        _sp.Popen(
                            ["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"],
                            stdout=_sp.DEVNULL, stderr=_sp.DEVNULL,
                        )
                    except Exception:
                        pass
                    return
            except ImportError:
                pass
            
            screenshot = ScreenCapture.capture_interactive()
            if not screenshot:
                print("❌ 截屏失败或被取消")
                self.show_bubble("截屏失败或已取消", speak=True, speaker="huohuo", category="feedback")
                return
                
            print("✅ 截屏成功")
            
            # 2. Show Screenshot Dialog
            print("📋 正在创建截屏对话框...")
            try:
                self.screenshot_dialog = ScreenshotDialog(None, screenshot)
                self.screenshot_dialog.analysis_requested.connect(self.on_screenshot_analysis_requested)
                self.screenshot_dialog.closed.connect(self.on_screenshot_dialog_closed)
                self.screenshot_dialog.model_toggle_requested.connect(self.on_model_toggle_requested)
                
                # Position logic
                try:
                    screen_geo = self.screen().availableGeometry()
                    # Center on screen
                    x = (screen_geo.width() - self.screenshot_dialog.width()) // 2
                    y = (screen_geo.height() - self.screenshot_dialog.height()) // 2
                    self.screenshot_dialog.move(screen_geo.left() + x, screen_geo.top() + y)
                except Exception as e:
                    print(f"⚠️ 屏幕定位失败，使用默认位置: {e}")
                
                print("📊 显示截屏对话框...")
                self.screenshot_dialog.show()
                
                if IS_MACOS:
                    try:
                        self._apply_passive_tweaks(self.screenshot_dialog)
                    except Exception as e:
                        print(f"⚠️ macOS优化失败: {e}")
                        
                try:
                    self.screenshot_dialog.raise_()
                    self.screenshot_dialog.activateWindow()
                except Exception as e:
                    print(f"⚠️ 窗口激活失败: {e}")
                    
                print("✅ 截屏对话框显示成功")
                
            except Exception as e:
                print(f"❌ 创建截屏对话框失败: {e}")
                import traceback
                traceback.print_exc()
                self.show_bubble("截屏对话框创建失败", speak=True, speaker="huohuo", category="feedback")
                
        except Exception as e:
            print(f"❌ 截屏分析流程失败: {e}")
            import traceback
            traceback.print_exc()
            self.show_bubble("截屏功能出错", speak=True, speaker="huohuo", category="feedback")

    def on_screenshot_analysis_requested(self, image, prompt):
        """处理截屏分析请求"""
        try:
            print(f"🖼️ 开始分析截屏，提示: {prompt[:50]}...")
            self.show_bubble("正在分析画面...", speak=True, speaker="huohuo", category="status")
            self.state_manager.set_state(PetState.THINKING)
            self.request_analyze_image.emit(image, prompt)
        except Exception as e:
            print(f"❌ 截屏分析请求失败: {e}")
            import traceback
            traceback.print_exc()
            self.show_bubble("分析请求失败", speak=True, speaker="huohuo", category="feedback")
            self.state_manager.set_state(PetState.IDLE)
        
    def on_screenshot_dialog_closed(self):
        """截屏对话框关闭处理"""
        try:
            print("📋 截屏对话框已关闭")
            self.screenshot_dialog = None
        except Exception as e:
            print(f"⚠️ 截屏对话框关闭处理失败: {e}")
            self.screenshot_dialog = None
        
    def on_model_toggle_requested(self):
        current = self.config.get("ai_model_type", "simple")
        new_type = "complex" if current == "simple" else "simple"
        self.config.set("ai_model_type", new_type)
        if self.screenshot_dialog:
            self.screenshot_dialog.update_model_icon(new_type == "complex")
        # 同时更新聊天窗口的模型图标
        if hasattr(self, 'chat_input') and self.chat_input:
            self.chat_input.update_model_icon(new_type == "complex")
        self.show_bubble(f"已切换模型: {new_type}", speak=True, speaker="huohuo", category="status")

    def on_voice_toggled(self, is_recording):
        """处理语音录制状态切换"""
        if is_recording:
            self.show_bubble("开始语音录制...", speak=True, speaker="huohuo", category="status")
            # 启动语音录制
            self.request_start_listening.emit()
        else:
            self.show_bubble("停止语音录制", speak=True, speaker="huohuo", category="status")
            # 停止语音录制
            self.request_stop_listening.emit()

    def start_pomodoro(self):
        # Check if timer_dialog exists and is still valid (not deleted by Qt)
        need_create = False
        if not hasattr(self, 'timer_dialog') or self.timer_dialog is None:
            need_create = True
        else:
            # Check if the C++ object has been deleted
            try:
                # Try to access a property - will raise RuntimeError if deleted
                _ = self.timer_dialog.isVisible()
            except RuntimeError:
                need_create = True
        
        if need_create:
            self.timer_dialog = TimerDialog(self)
            self.timer_dialog.timer_set.connect(self._on_timer_set)
        
        # Center dialog
        geo = self.frameGeometry()
        center = geo.center()
        x = center.x() - self.timer_dialog.width() // 2
        y = center.y() - self.timer_dialog.height() // 2
        
        # Clamp to screen
        screen = self.screen().availableGeometry()
        if x < screen.left(): x = screen.left() + 20
        if y < screen.top(): y = screen.top() + 20
        if x + self.timer_dialog.width() > screen.right(): x = screen.right() - self.timer_dialog.width() - 20
        if y + self.timer_dialog.height() > screen.bottom(): y = screen.bottom() - self.timer_dialog.height() - 20
        
        self.timer_dialog.move(x, y)
        self.timer_dialog.show()
        if IS_MACOS: self._apply_passive_tweaks(self.timer_dialog)
        self.timer_dialog.raise_()
        self.timer_dialog.activateWindow()

    def _on_timer_set(self, minutes):
        if minutes > 0:
            # Pass lambda wrappers for callbacks that run on the main thread via invokeMethod or signals
            # But TimerManager runs in a thread, so we should use signals if possible, 
            # OR wrap the callback to emit a signal back to window.
            # Here we rely on AIWorker to bridge signals usually, but direct usage of TimerManager is also fine
            # if we are careful about threading.
            
            # Actually, window.py uses self.timer_manager directly.
            # Let's define the callbacks.
            
            def on_timer_finish():
                QMetaObject.invokeMethod(self, "on_pomodoro_finished", Qt.ConnectionType.QueuedConnection)
                
            def on_timer_tick(remaining):
                # Update clock UI directly - avoid thread issues
                if self.timer_status_window is not None:
                    try:
                        self.timer_status_window.update_time(remaining)
                    except RuntimeError:
                        # Timer status window was deleted, ignore update
                        pass

            self.timer_manager.start_timer(minutes * 60, on_timer_finish, on_timer_tick)
            
            self.show_bubble(f"专注开始！{minutes}分钟", speak=True, speaker="huohuo", category="notifications")
            self.state_manager.set_state(PetState.WORKING)
            
            # Show timer status window with buttons
            if self.timer_status_window is not None:
                self.timer_status_window.show()
                if IS_MACOS: self._apply_passive_tweaks(self.timer_status_window)
                self._update_timer_status_position()

    @pyqtSlot()
    def on_new_chat_requested(self):
        """处理新建对话请求"""
        if hasattr(self, 'chat_input') and self.chat_input:
            # 清空聊天记录
            self.chat_input.clear_chat_history()
            # 播放提示音或显示提示
            self.show_bubble("开始新的对话~", speak=True, speaker="huohuo", category="notifications")
            print("新建对话：聊天记录已清空")
    
    @pyqtSlot()
    def on_pomodoro_finished(self):
        self.show_bubble("专注时间到啦！休息一下吧~")
        self.state_manager.set_state(PetState.IDLE)
        try:
            self.voice_manager.speak("专注时间到啦！休息一下吧~", "notifications", "huohuo")
        except Exception:
            pass
        self.digital_clock.hide()
        if self.timer_status_window is not None:
            self.timer_status_window.hide()
    
    def _on_timer_pause(self):
        """Handle pause button click"""
        self.timer_manager.pause_timer()
        self.show_bubble("番茄钟已暂停")
    
    def _on_timer_resume(self):
        """Handle resume button click"""
        self.timer_manager.resume_timer()
        self.show_bubble("番茄钟已恢复")
    
    def _on_timer_stop(self):
        """Handle stop button click"""
        self.timer_manager.stop_timer()
        self.state_manager.set_state(PetState.IDLE)
        self.show_bubble("番茄钟已停止")
        if self.timer_status_window is not None:
            self.timer_status_window.hide()

    def handle_settings(self):
        if not hasattr(self, 'settings_dialog') or self.settings_dialog is None:
            self.settings_dialog = SettingsDialog(self, voice_manager=self.voice_manager)
            
        # Center dialog
        geo = self.frameGeometry()
        center = geo.center()
        x = center.x() - self.settings_dialog.width() // 2
        y = center.y() - self.settings_dialog.height() // 2
        
        # Clamp to screen
        screen = self.screen().availableGeometry()
        if x < screen.left(): x = screen.left() + 20
        if y < screen.top(): y = screen.top() + 20
        if x + self.settings_dialog.width() > screen.right(): x = screen.right() - self.settings_dialog.width() - 20
        if y + self.settings_dialog.height() > screen.bottom(): y = screen.bottom() - self.settings_dialog.height() - 20

        self.settings_dialog.move(x, y)
        self.settings_dialog.show_window()
        
    def enter_sleep_mode(self):
        """进入休眠模式：隐藏主窗口，显示头像球"""
        print("DEBUG: enter_sleep_mode called")
        if self.is_in_sleep_mode:
            print("DEBUG: already in sleep mode, returning")
            return
            
        self.is_in_sleep_mode = True
        self.state_manager.set_state(PetState.SLEEPING)
        self.show_bubble("那我先睡会儿... Zzz")
        
        # 隐藏主窗口
        self.hide()
        print("DEBUG: main window hidden")
        
        # 隐藏相关窗口
        if self.speech_bubble.isVisible():
            self.speech_bubble.hide()
        if self.digital_clock.isVisible():
            self.digital_clock.hide()
        if self.timer_status_window is not None and self.timer_status_window.isVisible():
            self.timer_status_window.hide()
        if self.monitor_widget.isVisible():
            self.monitor_widget.hide()
        
        # 创建并显示头像球
        if not self.mini_ball:
            print("DEBUG: creating mini ball")
            self.mini_ball = MiniBall()
            self.mini_ball.clicked.connect(self.exit_sleep_mode)
            self.mini_ball.double_clicked.connect(self.exit_sleep_mode)
        
        # 设置头像球位置（屏幕右下角）
        screen = QApplication.primaryScreen().geometry()
        ball_size = self.mini_ball.size()
        x = screen.right() - ball_size.width() - 20
        y = screen.bottom() - ball_size.height() - 50
        self.mini_ball.move(x, y)
        self.mini_ball.show()
        print(f"DEBUG: mini ball shown at position ({x}, {y})")
        
        # 确保头像球在最上层
        if IS_MACOS:
            self._apply_passive_tweaks(self.mini_ball)
    
    def exit_sleep_mode(self):
        """退出休眠模式：隐藏头像球，显示主窗口"""
        print("DEBUG: exit_sleep_mode called")
        if not self.is_in_sleep_mode:
            print("DEBUG: not in sleep mode, returning")
            return
            
        self.is_in_sleep_mode = False
        
        # 隐藏头像球
        if self.mini_ball:
            self.mini_ball.hide()
            print("DEBUG: mini ball hidden")
        
        # 显示主窗口
        self.show()
        self.raise_()
        self.activateWindow()
        print("DEBUG: main window shown")
        
        # 恢复状态
        self.state_manager.set_state(PetState.IDLE)
        self.show_bubble("我醒了...")
        
        # 恢复相关窗口的显示状态
        # 这里可以根据需要恢复之前显示的窗口

    def handle_clipboard_action(self, action_type=None, text=None):
        if action_type and text:
            if action_type == "translate":
                self._trigger_translate(text)
                return
            if action_type == "code":
                self._trigger_analysis(text)
                return

        text = QApplication.clipboard().text()
        if text:
            self._on_clipboard_content(text, "english")
            return

        self.show_bubble("剪贴板是空的哦")

    def _end_tail_master(self):
        self.is_tail_master = False
        if self.state_manager.current_state == PetState.TAIL_MASTER:
            self.state_manager.set_state(PetState.IDLE)
