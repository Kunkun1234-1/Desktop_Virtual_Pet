import psutil
import time

class SystemMonitor:
    def __init__(self):
        # Initialize CPU percent measurement
        psutil.cpu_percent(interval=None)
        self._last_cpu_check = 0
        self._cached_cpu = 0
        self._cpu_interval = 1.0 # Min interval between updates

    def get_cpu_usage(self) -> float:
        """Returns CPU usage percentage. Throttled to avoid excessive calls."""
        now = time.time()
        if now - self._last_cpu_check >= self._cpu_interval:
            self._cached_cpu = psutil.cpu_percent(interval=None)
            self._last_cpu_check = now
        return self._cached_cpu

    def get_memory_usage(self) -> float:
        """Returns Memory usage percentage."""
        return psutil.virtual_memory().percent
