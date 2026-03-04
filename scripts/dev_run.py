#!/usr/bin/env python3
import os
import signal
import socket
import subprocess
import sys
import time


def _project_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _is_service_running(host: str = "127.0.0.1", port: int = 9880, timeout_s: float = 0.2) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout_s)
            s.connect((host, port))
            return True
    except OSError:
        return False


def _wait_service_ready(host: str, port: int, timeout_s: float = 60.0) -> bool:
    deadline = time.time() + timeout_s
    sleep_s = 0.1
    while time.time() < deadline:
        if _is_service_running(host, port):
            return True
        time.sleep(sleep_s)
        sleep_s = min(sleep_s * 1.5, 1.0)
    return False


def main() -> int:
    root = _project_root()

    env = os.environ.copy()
    env.setdefault("GPT_SOVITS_FAST_INFER", "1")
    env.setdefault("GPT_SOVITS_WORKERS", "1")
    env.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    src_dir = os.path.join(root, "src")
    env["PYTHONPATH"] = os.pathsep.join([p for p in [src_dir, root, env.get("PYTHONPATH")] if p])

    service_proc: subprocess.Popen | None = None
    started_service = False

    if not _is_service_running():
        service_cmd = [sys.executable, "-m", "desktop_pet", "--service"]
        service_proc = subprocess.Popen(
            service_cmd,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
        )
        started_service = True

        if not _wait_service_ready("127.0.0.1", 9880, timeout_s=90.0):
            try:
                service_proc.terminate()
            except Exception:
                pass
            return 2

    ui_cmd = [sys.executable, "-m", "desktop_pet"]
    ui_proc = subprocess.Popen(ui_cmd, cwd=root, env=env, stdin=subprocess.DEVNULL)

    def _shutdown(signum, frame):
        try:
            ui_proc.terminate()
        except Exception:
            pass
        if started_service and service_proc and service_proc.poll() is None:
            try:
                service_proc.terminate()
            except Exception:
                pass

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    exit_code = ui_proc.wait()

    if started_service and service_proc and service_proc.poll() is None:
        service_proc.terminate()
        try:
            service_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            service_proc.kill()

    return int(exit_code or 0)


if __name__ == "__main__":
    raise SystemExit(main())
