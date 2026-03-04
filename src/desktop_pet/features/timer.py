import re
from datetime import datetime, timedelta
import threading
import time

class TimerManager:
    def __init__(self):
        self.active_timer = None
        self.timer_thread = None
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.callback = None
        self.tick_callback = None

    def parse_command(self, command: str) -> int:
        """
        Parse natural language command to seconds.
        Returns seconds to wait, or None if failed.
        """
        now = datetime.now()
        
        # Pattern 0: Mixed duration (e.g. "1小时30分", "1分30秒")
        # We look for hours, minutes, seconds separately and sum them up.
        total_seconds = 0
        found_duration = False
        
        # Hours
        h_match = re.search(r'(\d+)\s*(?:小时|hour|h)', command, re.IGNORECASE)
        if h_match:
            total_seconds += int(h_match.group(1)) * 3600
            found_duration = True
            
        # Minutes
        m_match = re.search(r'(\d+)\s*(?:分钟|min|m|分)(?![:\d])', command, re.IGNORECASE) # Exclude absolute time like 10:30
        if m_match:
            total_seconds += int(m_match.group(1)) * 60
            found_duration = True
            
        # Seconds
        s_match = re.search(r'(\d+)\s*(?:秒|sec|s)', command, re.IGNORECASE)
        if s_match:
            total_seconds += int(s_match.group(1))
            found_duration = True
            
        if found_duration and total_seconds > 0:
            return total_seconds

        # Pattern 1: Relative minutes simplified (fallback if mixed not matched cleanly or for simple "10分钟")
        # actually covered above but kept for safety if regex above is too strict
        if not found_duration:
            match = re.search(r'(\d+)\s*分钟', command)
            if match:
                return int(match.group(1)) * 60
            
        # Pattern 2: Absolute time (e.g., "10点提醒我", "14:30")
        match = re.search(r'(\d{1,2})[:点](\d{1,2})?', command)
        if match:
            hour = int(match.group(1))
            minute = int(match.group(2)) if match.group(2) else 0
            
            target_time = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if target_time < now:
                target_time += timedelta(days=1)
                
            return int((target_time - now).total_seconds())
            
        # Pattern 3: Pomodoro (e.g., "番茄钟", "专注模式")
        if "番茄" in command or "专注" in command:
            return 25 * 60
            
        return None

    def start_timer(self, duration_seconds: int, callback, tick_callback=None):
        """Start a timer for duration_seconds."""
        if self.timer_thread and self.timer_thread.is_alive():
            self.stop_timer()
            
        self.stop_event.clear()
        self.pause_event.clear()
        self.callback = callback
        self.tick_callback = tick_callback
        self.active_timer = duration_seconds
        
        self.timer_thread = threading.Thread(target=self._timer_loop, args=(duration_seconds,))
        self.timer_thread.daemon = True
        self.timer_thread.start()

    def stop_timer(self):
        self.stop_event.set()
        # Resume if paused so thread can exit
        if self.pause_event.is_set():
            self.pause_event.clear()
            
        if self.timer_thread:
            self.timer_thread.join(timeout=1.0)
        self.active_timer = None

    def pause_timer(self):
        """Pause the active timer."""
        self.pause_event.set()

    def resume_timer(self):
        """Resume the active timer."""
        self.pause_event.clear()
    
    def is_paused(self):
        return self.pause_event.is_set()

    def _timer_loop(self, duration):
        remaining = duration
        while remaining > 0 and not self.stop_event.is_set():
            if self.pause_event.is_set():
                time.sleep(0.1)
                continue
            
            # Tick at start of second? Or end?
            # Let's emit tick first
            if self.tick_callback:
                try:
                    # print(f"Timer tick: {remaining}")
                    self.tick_callback(remaining)
                except Exception as e:
                    print(f"Timer tick callback error: {e}")
            
            time.sleep(1)
            if self.stop_event.is_set():
                break
                
            remaining -= 1
            self.active_timer = remaining
            
        if not self.stop_event.is_set():
            # Final tick at 0?
            if self.tick_callback:
                try:
                    self.tick_callback(0)
                except Exception:
                    pass
                    
            if self.callback:
                self.callback()
            self.active_timer = None

    def get_remaining_time(self):
        return self.active_timer
