import json
import platform
from ctypes import c_void_p
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QCheckBox, QSlider, QComboBox, QPushButton, 
                             QGroupBox, QTabWidget, QScrollArea, QApplication)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from ..core.config import ConfigManager

# macOS specific imports
IS_MACOS = platform.system() == "Darwin"
if IS_MACOS:
    try:
        import objc
        from Cocoa import (
            NSWindow, 
            NSWindowStyleMaskNonactivatingPanel, 
            NSWindowCollectionBehaviorCanJoinAllSpaces,
            NSWindowCollectionBehaviorFullScreenAuxiliary,
            NSWindowCollectionBehaviorMoveToActiveSpace,
            NSApplication
        )
    except ImportError:
        pass

class SettingsDialog(QWidget):
    rotation_changed = pyqtSignal(int)

    def __init__(self, parent=None, voice_manager=None):
        super().__init__(parent)
        self.voice_manager = voice_manager
        self.config = ConfigManager()
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(300)
        self._save_timer.timeout.connect(self._save_config)
        self.setWindowTitle("系统设置 (Settings)")
        self.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Window)
        self.resize(400, 500)
        
        # UI Setup
        self.layout = QVBoxLayout(self)
        
        self.tabs = QTabWidget()
        self.layout.addWidget(self.tabs)
        
        # Tabs
        self.init_voice_tab()
        self.init_general_tab() # Placeholder
        
        # Apply Styling
        self.setStyleSheet("""
            QWidget { font-family: 'Microsoft YaHei', sans-serif; font-size: 14px; }
            QGroupBox { font-weight: bold; margin-top: 10px; }
            QPushButton { padding: 5px 15px; }
        """)

    def init_general_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # AI Model Settings
        model_group = QGroupBox("AI 模型设置 (AI Model Settings)")
        model_layout = QVBoxLayout()
        
        model_layout.addWidget(QLabel("选择对话模型 (Select Model):"))
        self.model_combo = QComboBox()
        self.model_combo.addItem("简单模式 (Simple - Flash)", "simple")
        self.model_combo.addItem("困难模式 (Complex - Pro)", "complex")
        
        current_model_type = self.config.get("ai_model_type", "simple")
        index = self.model_combo.findData(current_model_type)
        if index >= 0:
            self.model_combo.setCurrentIndex(index)
        
        self.model_combo.currentIndexChanged.connect(self.on_model_changed)
        model_layout.addWidget(self.model_combo)
        
        model_group.setLayout(model_layout)
        layout.addWidget(model_group)

        # Interaction Settings
        interact_group = QGroupBox("交互设置 (Interaction)")
        interact_layout = QVBoxLayout()
        
        # Body Rotation
        rot_layout = QHBoxLayout()
        rot_layout.addWidget(QLabel("身体摆动 (Body Sway):"))
        self.rot_slider = QSlider(Qt.Orientation.Horizontal)
        self.rot_slider.setRange(0, 20)
        self.rot_slider.setValue(self.config.get("body_rotation_strength", 0))
        self.rot_slider.valueChanged.connect(self.on_rotation_change)
        rot_layout.addWidget(self.rot_slider)
        self.rot_label = QLabel(f"{self.config.get('body_rotation_strength', 0)}")
        rot_layout.addWidget(self.rot_label)
        
        interact_layout.addLayout(rot_layout)

        self.system_monitor_cb = QCheckBox("显示 CPU/RAM 监控 (Show CPU/RAM Monitor)")
        self.system_monitor_cb.setChecked(self.config.get("system_monitor_enabled", True))
        self.system_monitor_cb.toggled.connect(self.on_system_monitor_toggle)
        interact_layout.addWidget(self.system_monitor_cb)

        self.edge_docking_cb = QCheckBox("贴边缩进 (Edge Docking Auto Hide)")
        self.edge_docking_cb.setChecked(self.config.get("edge_docking_enabled", True))
        self.edge_docking_cb.toggled.connect(self.on_edge_docking_toggle)
        interact_layout.addWidget(self.edge_docking_cb)

        self.screen_awareness_cb = QCheckBox("屏幕感知 (Screen Awareness)")
        self.screen_awareness_cb.setToolTip("开启后，对话时自动附带当前屏幕内容，无需手动截屏")
        self.screen_awareness_cb.setChecked(self.config.get("screen_awareness_enabled", False))
        self.screen_awareness_cb.toggled.connect(self.on_screen_awareness_toggle)
        interact_layout.addWidget(self.screen_awareness_cb)

        interact_group.setLayout(interact_layout)
        layout.addWidget(interact_group)
        
        layout.addStretch()
        self.tabs.addTab(tab, "通用 (General)")

    def show_window(self):
        # Refresh state when showing
        current_model_type = self.config.get("ai_model_type", "simple")
        index = self.model_combo.findData(current_model_type)
        if index >= 0:
            self.model_combo.setCurrentIndex(index)
        
        # Sync rotation
        rot = self.config.get("body_rotation_strength", 0)
        self.rot_slider.setValue(rot)

        if hasattr(self, "system_monitor_cb"):
            self.system_monitor_cb.setChecked(self.config.get("system_monitor_enabled", True))

        if hasattr(self, "edge_docking_cb"):
            self.edge_docking_cb.setChecked(self.config.get("edge_docking_enabled", True))

        if hasattr(self, "screen_awareness_cb"):
            self.screen_awareness_cb.setChecked(self.config.get("screen_awareness_enabled", False))
            
        self.show()
        self._apply_macos_tweaks()
        self.raise_()
        self.activateWindow()

    def _apply_macos_tweaks(self):
        if not IS_MACOS:
            return
        try:
            ns_view = objc.objc_object(c_void_p=int(self.winId()))
            ns_window = ns_view.window()
            if ns_window:
                ns_window.setLevel_(25)
                ns_window.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces)
                if hasattr(ns_window, "setHidesOnDeactivate_"):
                    ns_window.setHidesOnDeactivate_(False)
        except Exception as e:
            print(f"Failed to apply macOS tweaks to settings dialog: {e}")

    def on_model_changed(self, index):
        if index < 0: return
        model_type = self.model_combo.itemData(index)
        self.config.set("ai_model_type", model_type)
        self._schedule_save()

    def on_rotation_change(self, value):
        self.config.set("body_rotation_strength", value)
        self.rot_label.setText(str(value))
        self.rotation_changed.emit(value)
        self._schedule_save()

    def on_system_monitor_toggle(self, checked: bool):
        self.config.set("system_monitor_enabled", bool(checked))
        self._schedule_save()

    def on_edge_docking_toggle(self, checked: bool):
        self.config.set("edge_docking_enabled", bool(checked))
        self._schedule_save()

    def on_screen_awareness_toggle(self, checked: bool):
        print(f"👁️ Settings: Screen awareness toggled to {checked}")
        self.config.set("screen_awareness_enabled", bool(checked))
        # Notify ScreenWatcher via parent window
        parent = self.parent()
        if parent and hasattr(parent, 'screen_watcher'):
            print("👁️ Settings: Notifying parent ScreenWatcher")
            parent.screen_watcher.set_enabled(bool(checked))
        else:
            print(f"👁️ Settings: Could not find screen_watcher in parent {parent}")
        self._schedule_save()

    def _schedule_save(self):
        self._save_timer.start()

    def _save_config(self):
        try:
            self.config.save()
        except Exception:
            pass

    def init_voice_tab(self):
        self.voice_tab = QWidget()
        layout = QVBoxLayout(self.voice_tab)
        
        # 1. Main Toggle
        self.voice_enable_cb = QCheckBox("开启语音模式 (Enable Voice Mode)")
        self.voice_enable_cb.setChecked(self.config.get("voice_mode_enabled", False))
        self.voice_enable_cb.toggled.connect(self.on_voice_toggle)
        layout.addWidget(self.voice_enable_cb)
        
        # 2. Backend Selection (New)
        self.voice_params_group = QGroupBox("语音参数 (Parameters)")
        params_layout = QVBoxLayout()
        
        params_layout.addWidget(QLabel("语音引擎 (Voice Backend):"))
        self.backend_combo = QComboBox()
        self.backend_combo.addItem("GPT-SoVITS (Local)", "gpt_sovits")
        
        current_backend = self.config.get("voice_backend", "gpt_sovits")
        index = self.backend_combo.findData(current_backend)
        if index >= 0:
            self.backend_combo.setCurrentIndex(index)
        self.backend_combo.currentIndexChanged.connect(self.on_backend_changed)
        params_layout.addWidget(self.backend_combo)
        
        # Voice Selection
        self.voice_selection_layout = QVBoxLayout()
        params_layout.addLayout(self.voice_selection_layout)
        
        # Refresh Voices Button
        refresh_btn = QPushButton("刷新语音列表 (Refresh Voices)")
        refresh_btn.clicked.connect(self.refresh_voices)
        params_layout.addWidget(refresh_btn)
        
        # Speed
        speed_layout = QHBoxLayout()
        speed_layout.addWidget(QLabel("语速 (Speed):"))
        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(5, 30) # 0.5x to 3.0x
        self.speed_slider.setValue(int(self.config.get("voice_rate", 1.0) * 10))
        self.speed_slider.valueChanged.connect(self.on_speed_change)
        speed_layout.addWidget(self.speed_slider)
        self.speed_label = QLabel(f"{self.config.get('voice_rate', 1.0)}")
        speed_layout.addWidget(self.speed_label)
        params_layout.addLayout(speed_layout)
        
        # Volume
        vol_layout = QHBoxLayout()
        vol_layout.addWidget(QLabel("音量 (Volume):"))
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(int(self.config.get("voice_volume", 1.0) * 100))
        self.vol_slider.valueChanged.connect(self.on_vol_change)
        vol_layout.addWidget(self.vol_slider)
        self.vol_label = QLabel(f"{int(self.config.get('voice_volume', 1.0) * 100)}%")
        vol_layout.addWidget(self.vol_label)
        params_layout.addLayout(vol_layout)
        
        self.voice_params_group.setLayout(params_layout)
        layout.addWidget(self.voice_params_group)
        
        # 3. Content Scope
        self.content_group = QGroupBox("朗读范围 (Content Scope)")
        content_layout = QVBoxLayout()
        
        content_config = self.config.get("voice_content", {})
        
        self.cb_dialogue = QCheckBox("互动对话 (Dialogue)")
        self.cb_dialogue.setChecked(content_config.get("dialogue", True))
        self.cb_dialogue.toggled.connect(lambda v: self.on_content_change("dialogue", v))
        content_layout.addWidget(self.cb_dialogue)
        
        self.cb_notify = QCheckBox("通知提醒 (Notifications)")
        self.cb_notify.setChecked(content_config.get("notifications", True))
        self.cb_notify.toggled.connect(lambda v: self.on_content_change("notifications", v))
        content_layout.addWidget(self.cb_notify)
        
        self.cb_status = QCheckBox("状态提示 (Status)")
        self.cb_status.setChecked(content_config.get("status", True))
        self.cb_status.toggled.connect(lambda v: self.on_content_change("status", v))
        content_layout.addWidget(self.cb_status)
        
        self.cb_feedback = QCheckBox("操作反馈 (Feedback)")
        self.cb_feedback.setChecked(content_config.get("feedback", True))
        self.cb_feedback.toggled.connect(lambda v: self.on_content_change("feedback", v))
        content_layout.addWidget(self.cb_feedback)
        
        self.content_group.setLayout(content_layout)
        layout.addWidget(self.content_group)
        
        # 4. Test Button
        self.test_btn = QPushButton("试听语音 (Test Voice)")
        self.test_btn.clicked.connect(self.test_voice)
        layout.addWidget(self.test_btn)
        
        layout.addStretch()
        self.tabs.addTab(self.voice_tab, "语音模式 (Voice Mode)")
        
        # Initial State
        self.update_ui_state()
        
        # Trigger voice load
        QTimer.singleShot(500, self.refresh_voices)

    def on_voice_toggle(self, checked):
        self.config.set("voice_mode_enabled", checked)
        self.update_ui_state()
        self._schedule_save()
        if checked and self.voice_manager:
            self.voice_manager.show_guide_if_needed()

    def update_ui_state(self):
        enabled = self.voice_enable_cb.isChecked()
        self.voice_params_group.setEnabled(enabled)
        self.content_group.setEnabled(enabled)
        self.test_btn.setEnabled(enabled)

    def on_speed_change(self, value):
        rate = value / 10.0
        self.config.set("voice_rate", rate)
        self.speed_label.setText(str(rate))
        self._schedule_save()

    def on_vol_change(self, value):
        vol = value / 100.0
        self.config.set("voice_volume", vol)
        self.vol_label.setText(f"{value}%")
        self._schedule_save()

    def on_content_change(self, key, checked):
        current = self.config.get("voice_content", {})
        current[key] = checked
        self.config.set("voice_content", current)
        self._schedule_save()

    def on_backend_changed(self, index):
        if index < 0: return
        backend = self.backend_combo.itemData(index)
        self.config.set("voice_backend", backend)
        self._schedule_save()
        self.refresh_voices()

    # on_voice_changed removed in favor of on_voice_changed_specific

    def refresh_voices(self):
        if self.voice_manager:
            # Clear combos? handled in on_voices_loaded
            # Use signal connection
            try:
                self.voice_manager.voices_loaded.disconnect()
            except:
                pass
            self.voice_manager.voices_loaded.connect(self.on_voices_loaded)
            self.voice_manager.get_voices()

    def on_voices_loaded(self, voices_json):
        # Clear previous layout content
        while self.voice_selection_layout.count():
            item = self.voice_selection_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        
        try:
            voices = json.loads(voices_json)
        except:
            voices = []
            
        if not voices:
            self.voice_selection_layout.addWidget(QLabel("Default / No Voices Found"))
            return
            
        # Single Selector for GPT-SoVITS
        self._add_voice_combo("默认角色 (Default Speaker):", "gpt_sovits_speaker", voices)

    def _add_voice_combo(self, label_text, config_key, voices):
        self.voice_selection_layout.addWidget(QLabel(label_text))
        combo = QComboBox()
        
        current_val = self.config.get(config_key, "")
        current_index = 0
        
        for i, v in enumerate(voices):
            name = v.get("name", "Unknown")
            lang = v.get("lang", "??")
            uri = v.get("uri", "")
            gender = v.get("gender", "")
            
            display = f"{name} ({lang}, {gender})" if gender else f"{name} ({lang})"
            combo.addItem(display, {"name": name, "uri": uri})
            
            if uri == current_val:
                current_index = i
                
        combo.setCurrentIndex(current_index)
        
        # Use closure to capture config_key
        combo.currentIndexChanged.connect(lambda idx, k=config_key, c=combo: self.on_voice_changed_specific(idx, k, c))
        self.voice_selection_layout.addWidget(combo)

    def on_voice_changed_specific(self, index, config_key, combo):
        if index < 0: return
        data = combo.itemData(index)
        if isinstance(data, dict):
            if config_key == "voice_uri":
                # For Web Speech, we might also save name
                self.config.set("voice_name", data.get("name", ""))
            
            # Save main URI/ShortName
            self.config.set(config_key, data.get("uri", ""))
            self._schedule_save()

    def test_voice(self):
        if self.voice_manager:
            self.voice_manager.speak("你好，我是你的桌面宠物。这是一个语音测试。 (Hello, this is a voice test.)", "feedback")
