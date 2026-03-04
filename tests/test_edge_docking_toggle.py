import os
import unittest
from pathlib import Path


os.environ.setdefault("PET_ENABLE_LIVE2D", "0")


from desktop_pet.core.config import ConfigManager
from desktop_pet.ui.window import PetWindow
from desktop_pet.utils.path_utils import get_resource_path


class _DummyTimer:
    def __init__(self):
        self._active = False

    def isActive(self):
        return self._active

    def start(self):
        self._active = True

    def stop(self):
        self._active = False


class _DummyAnimation:
    def stop(self):
        return


class TestEdgeDockingSetting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._config_path = Path(get_resource_path("configs/config.json"))
        cls._config_backup = None
        if cls._config_path.exists():
            cls._config_backup = cls._config_path.read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        if cls._config_backup is None:
            try:
                cls._config_path.unlink(missing_ok=True)
            except Exception:
                pass
        else:
            cls._config_path.write_text(cls._config_backup, encoding="utf-8")

    def setUp(self):
        self.config = ConfigManager()

    def _make_dummy_window(self):
        dummy = type("Dummy", (), {})()
        dummy.dock_hide_timer = _DummyTimer()
        dummy.dock_animation = _DummyAnimation()
        dummy.dock_side = None
        dummy.is_docked_hidden = False
        dummy._is_edge_docking_enabled = lambda: bool(ConfigManager().get("edge_docking_enabled", True))
        return dummy

    def test_check_docking_noop_when_disabled(self):
        self.config.set("edge_docking_enabled", False)
        w = self._make_dummy_window()
        w.dock_hide_timer.start()
        w.dock_side = "left"
        w.is_docked_hidden = True
        PetWindow._check_docking(w)
        self.assertIsNone(w.dock_side)
        self.assertFalse(w.is_docked_hidden)
        self.assertFalse(w.dock_hide_timer.isActive())

    def test_mouse_leave_does_not_start_timer_when_disabled(self):
        self.config.set("edge_docking_enabled", False)
        w = self._make_dummy_window()
        w.dock_side = "left"
        PetWindow.on_mouse_leave(w)
        self.assertFalse(w.dock_hide_timer.isActive())

    def test_sync_runtime_unhides_and_clears_when_disabled(self):
        self.config.set("edge_docking_enabled", False)
        w = self._make_dummy_window()
        w.dock_side = "left"
        w.is_docked_hidden = True
        slide_calls = []
        w._slide_dock = lambda visible: slide_calls.append(bool(visible))
        PetWindow._sync_edge_docking_runtime(w)
        self.assertEqual(slide_calls, [True])
        self.assertIsNone(w.dock_side)
        self.assertFalse(w.is_docked_hidden)


if __name__ == "__main__":
    unittest.main()
