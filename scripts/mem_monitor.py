#!/usr/bin/env python3
"""Memory monitor: track RSS of pyqt pet process over time."""
import psutil, time, sys, os

def find_pet_process():
    """Find the desktop_pet UI Python process (not the GPT-SoVITS one on port 9880)."""
    for p in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            cmd = ' '.join(p.info['cmdline'] or [])
            if 'desktop_pet' in cmd and '--service' not in cmd and 'mem_monitor' not in cmd:
                return p
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return None

def main():
    print("Waiting for desktop_pet UI process...")
    proc = None
    for _ in range(120):
        proc = find_pet_process()
        if proc:
            break
        time.sleep(1)
    if not proc:
        print("ERROR: Could not find desktop_pet process after 120s")
        return

    pid = proc.pid
    print(f"Found PID {pid}, monitoring RSS every 2s for 120s...")
    print(f"{'Time(s)':>8}  {'RSS(MB)':>10}  {'Delta(MB)':>10}")
    print("-" * 35)

    readings = []
    start = time.time()
    duration = 120  # seconds
    interval = 2

    try:
        while time.time() - start < duration:
            try:
                mem = proc.memory_info()
                rss_mb = mem.rss / (1024 * 1024)
            except psutil.NoSuchProcess:
                print("Process exited.")
                break
            elapsed = time.time() - start
            delta = rss_mb - readings[-1][1] if readings else 0
            readings.append((elapsed, rss_mb))
            print(f"{elapsed:8.1f}  {rss_mb:10.1f}  {delta:+10.2f}")
            time.sleep(interval)
    except KeyboardInterrupt:
        pass

    if len(readings) >= 2:
        first_rss = readings[0][1]
        last_rss = readings[-1][1]
        total_time = readings[-1][0] - readings[0][0]
        growth = last_rss - first_rss
        rate = growth / total_time if total_time > 0 else 0
        print(f"\n--- Summary ---")
        print(f"Start RSS:  {first_rss:.1f} MB")
        print(f"End RSS:    {last_rss:.1f} MB")
        print(f"Growth:     {growth:+.1f} MB over {total_time:.0f}s")
        print(f"Rate:       {rate:+.2f} MB/s")
        if abs(rate) < 0.5:
            print("RESULT: Memory appears STABLE (< 0.5 MB/s growth)")
        elif rate > 0:
            print(f"RESULT: Memory GROWING at {rate:.2f} MB/s — leak may still exist")
        else:
            print("RESULT: Memory SHRINKING (GC active)")

if __name__ == "__main__":
    main()
