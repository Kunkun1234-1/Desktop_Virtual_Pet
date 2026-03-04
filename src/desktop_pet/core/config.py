import json
import os
from pathlib import Path
from typing import Dict, Any
from ..utils.path_utils import get_resource_path

class ConfigManager:
    _instance = None
    
    DEFAULT_CONFIG = {
        "voice_mode_enabled": True,
        "voice_volume": 1.0,
        "voice_rate": 1.0,
        "voice_pitch": 1.0,
        "voice_name": "", # Default system voice
        "voice_content": {
            "notifications": True,
            "dialogue": True,
            "status": True,
            "feedback": True
        },
        "body_rotation_strength": 0,
        "system_monitor_enabled": True,
        "edge_docking_enabled": True,
        "clipboard_monitor_enabled": True,
        "interaction_mode": "moe"  # options: "moe", "strict"
    }

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(ConfigManager, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
            
        preferred = Path(get_resource_path("configs/config.json"))
        legacy = Path(get_resource_path("config.json"))
        self.config_path = preferred if preferred.exists() or not legacy.exists() else legacy
        self.config = self.DEFAULT_CONFIG.copy()
        self.load()
        self._initialized = True

    def load(self):
        if self.config_path.exists():
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    self._recursive_update(self.config, loaded)
            except Exception as e:
                print(f"Failed to load config: {e}")

    def _recursive_update(self, d, u):
        for k, v in u.items():
            if isinstance(v, dict) and k in d and isinstance(d[k], dict):
                self._recursive_update(d[k], v)
            else:
                d[k] = v

    def save(self):
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=4, ensure_ascii=False)
        except Exception as e:
            print(f"Failed to save config: {e}")

    def get(self, key: str, default: Any = None) -> Any:
        return self.config.get(key, default)

    def set(self, key: str, value: Any):
        self.config[key] = value
        self.save()

    def get_nested(self, *keys):
        val = self.config
        for k in keys:
            if isinstance(val, dict):
                val = val.get(k)
            else:
                return None
        return val

    def set_nested(self, value, *keys):
        d = self.config
        for k in keys[:-1]:
            d = d.setdefault(k, {})
        d[keys[-1]] = value
        self.save()
