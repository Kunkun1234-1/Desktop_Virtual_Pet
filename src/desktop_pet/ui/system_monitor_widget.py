from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QProgressBar
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QPalette, QFont
import platform
from ctypes import c_void_p

IS_MACOS = platform.system() == "Darwin"
if IS_MACOS:
    try:
        import objc
        from Cocoa import NSWindowStyleMaskNonactivatingPanel, NSWindowCollectionBehaviorCanJoinAllSpaces
    except ImportError:
        pass

class SystemMonitorWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._last_cpu_color = None  # Track last color to avoid redundant setStyleSheet
        self._last_mem_color = None
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint | 
            Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents) # Allow clicks to pass through
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(5, 5, 5, 5)
        self.layout.setSpacing(2)
        
        # CPU
        self.cpu_label = QLabel("CPU")
        self.cpu_label.setStyleSheet("color: white; font-weight: bold; font-size: 10px;")
        self.cpu_bar = QProgressBar()
        self.cpu_bar.setTextVisible(False)
        self.cpu_bar.setFixedHeight(6)
        self.cpu_bar.setStyleSheet("QProgressBar { background-color: rgba(0,0,0,100); border-radius: 3px; } QProgressBar::chunk { border-radius: 3px; }")
        
        self.cpu_value = QLabel("0%")
        self.cpu_value.setStyleSheet("color: white; font-size: 10px;")
        self.cpu_value.setAlignment(Qt.AlignmentFlag.AlignRight)
        
        # Memory
        self.mem_label = QLabel("RAM")
        self.mem_label.setStyleSheet("color: white; font-weight: bold; font-size: 10px;")
        self.mem_bar = QProgressBar()
        self.mem_bar.setTextVisible(False)
        self.mem_bar.setFixedHeight(6)
        self.mem_bar.setStyleSheet("QProgressBar { background-color: rgba(0,0,0,100); border-radius: 3px; } QProgressBar::chunk { border-radius: 3px; }")
        
        self.mem_value = QLabel("0%")
        self.mem_value.setStyleSheet("color: white; font-size: 10px;")
        self.mem_value.setAlignment(Qt.AlignmentFlag.AlignRight)
        
        self.layout.addWidget(self.cpu_label)
        self.layout.addWidget(self.cpu_bar)
        self.layout.addWidget(self.cpu_value)
        self.layout.addWidget(self.mem_label)
        self.layout.addWidget(self.mem_bar)
        self.layout.addWidget(self.mem_value)
        
        self.setFixedSize(80, 100) # Small size
        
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
                
            # 5. Prevent taking key window status
            # This is crucial for "Accessory" apps to not steal focus
            if hasattr(ns_window, 'setIgnoresMouseEvents_'):
                 # We want mouse events for dragging, but maybe not activation?
                 # setIgnoresMouseEvents_ would make it fully transparent to clicks.
                 pass 
                 
        except Exception as e:
            print(f"Error applying macOS tweaks to SystemMonitor: {e}")

    def update_stats(self, cpu_percent, mem_percent):
        self.cpu_bar.setValue(int(cpu_percent))
        self.cpu_value.setText(f"{cpu_percent:.1f}%")
        self._update_bar_color(self.cpu_bar, cpu_percent, 'cpu')
        
        self.mem_bar.setValue(int(mem_percent))
        self.mem_value.setText(f"{mem_percent:.1f}%")
        self._update_bar_color(self.mem_bar, mem_percent, 'mem')
        
    def _update_bar_color(self, bar, percent, bar_type='cpu'):
        if percent < 70:
            color = "#4CAF50" # Green
        elif percent < 90:
            color = "#FFC107" # Yellow
        else:
            color = "#F44336" # Red
        
        # Only rebuild stylesheet if color actually changed
        last_color = self._last_cpu_color if bar_type == 'cpu' else self._last_mem_color
        if color == last_color:
            return
        if bar_type == 'cpu':
            self._last_cpu_color = color
        else:
            self._last_mem_color = color
            
        bar.setStyleSheet(f"""
            QProgressBar {{ 
                background-color: rgba(0,0,0,100); 
                border-radius: 3px; 
            }} 
            QProgressBar::chunk {{ 
                background-color: {color}; 
                border-radius: 3px; 
            }}
        """)
