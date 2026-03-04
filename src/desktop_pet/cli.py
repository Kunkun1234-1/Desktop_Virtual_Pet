import os
import signal
import socket
import subprocess
import sys
import time


def is_service_running(host: str = "127.0.0.1", port: int = 9880, timeout_s: float = 0.2) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout_s)
            s.connect((host, port))
            return True
    except OSError:
        return False


def wait_service_ready(host: str = "127.0.0.1", port: int = 9880, timeout_s: float = 90.0) -> bool:
    deadline = time.time() + timeout_s
    sleep_s = 0.1
    while time.time() < deadline:
        if is_service_running(host, port):
            return True
        time.sleep(sleep_s)
        sleep_s = min(sleep_s * 1.5, 1.0)
    return False


def service_main() -> int:
    from .utils.path_utils import get_app_path

    root = get_app_path()
    try:
        os.chdir(root)
    except Exception:
        pass

    repo_root = os.path.join(root, "third_party", "gpt_sovits_repo")
    gpt_sovits_dir = os.path.join(repo_root, "GPT_SoVITS")

    for p in [gpt_sovits_dir, repo_root, root]:
        if os.path.isdir(p) and p in sys.path:
            sys.path.remove(p)
        if os.path.isdir(p):
            sys.path.insert(0, p)

    os.environ.setdefault("GPT_SOVITS_FAST_INFER", "1")
    os.environ.setdefault("GPT_SOVITS_WORKERS", "1")
    if sys.platform == "darwin":
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

    from .services.tts import gpt_sovits_service

    gpt_sovits_service.start_server(host="127.0.0.1", port=9880)
    return 0


def ui_main() -> int:
    from .app_main import main

    main()
    return 0


def spawn_service() -> subprocess.Popen:
    from .utils.path_utils import get_app_path

    env = os.environ.copy()
    root = get_app_path()
    src_dir = os.path.join(root, "src")
    env["PYTHONPATH"] = os.pathsep.join([p for p in [src_dir, root, env.get("PYTHONPATH")] if p])
    env.setdefault("GPT_SOVITS_FAST_INFER", "1")
    env.setdefault("GPT_SOVITS_WORKERS", "1")
    if sys.platform == "darwin":
        env.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--service"]
    else:
        cmd = [sys.executable, "-m", "desktop_pet", "--service"]

    return subprocess.Popen(cmd, env=env, cwd=root, stdin=subprocess.DEVNULL)


def main() -> int:
    if "--service" in sys.argv:
        return service_main()

    os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
    try:
        from .utils.path_utils import get_app_path

        os.chdir(get_app_path())
    except Exception:
        pass

    service_proc: subprocess.Popen | None = None
    started_service = False

    skip_service = os.environ.get("SKIP_INTERNAL_SERVICE") == "1"
    if not skip_service and not is_service_running():
        service_proc = spawn_service()
        started_service = True
        wait_service_ready()

    def _shutdown(signum, frame):
        if started_service and service_proc and service_proc.poll() is None:
            try:
                service_proc.terminate()
            except Exception:
                pass

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    try:
        return ui_main()
    finally:
        if started_service and service_proc and service_proc.poll() is None:
            service_proc.terminate()
            try:
                service_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                service_proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
