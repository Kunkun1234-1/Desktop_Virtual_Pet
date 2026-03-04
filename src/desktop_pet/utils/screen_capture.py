import subprocess
import os
import tempfile
import io
from PIL import Image

class ScreenCapture:
    _permission_warned = False  # Only warn about permission once

    @staticmethod
    def capture_interactive():
        """
        Launch interactive screen capture (region or window).
        Returns PIL Image or None if cancelled.
        """
        # Create a temp file path
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            temp_path = f.name

        try:
            # macOS screencapture interactive mode
            # -i: interactive (wait for user selection)
            # -s: mouse selection only (no window mode?) No, -i implies window mode with spacebar
            # Let's use `screencapture -i <path>`
            # This puts the user in capture mode. They can drag for region or press Space for window.
            
            # We use blocking call
            result = subprocess.run(
                ["screencapture", "-i", temp_path],
                capture_output=True,
                text=True,
                timeout=30,
            )
            
            if result.returncode == 0 and os.path.exists(temp_path) and os.path.getsize(temp_path) > 0:
                img = Image.open(temp_path)
                # Load data into memory so we can delete file
                img.load()
                os.unlink(temp_path)
                return img
            else:
                # Cancelled or failed
                err = ""
                try:
                    err = result.stderr if result and result.stderr else ""
                except Exception:
                    err = ""
                if err:
                    print(f"screencapture failed (code={getattr(result, 'returncode', 'unknown')}): {err}")
                if os.path.exists(temp_path):
                    os.unlink(temp_path)
                return None
                
        except subprocess.TimeoutExpired:
            print("Screen capture timed out")
            if os.path.exists(temp_path):
                os.unlink(temp_path)
            return None
        except Exception as e:
            print(f"Screen capture error: {e}")
            if os.path.exists(temp_path):
                os.unlink(temp_path)
            return None

    @staticmethod
    def capture_silent():
        """
        Silent full-screen capture via native Quartz API with autorelease_pool.
        Falls back to screencapture CLI if Quartz is unavailable or permission denied.
        Returns PIL Image or None on failure.
        """
        # ---- Primary: Quartz API (fast, no subprocess overhead) ----
        # MUST use objc.autorelease_pool() to prevent ObjC object leaks.
        # Use JPEG encoding (NSJPEGFileType=3) instead of PNG for smaller
        # intermediate buffer and faster encode.
        quartz_ok = False
        try:
            from Quartz import (
                CGWindowListCreateImage, CGRectInfinite,
                kCGWindowListOptionOnScreenOnly, kCGNullWindowID,
                kCGWindowImageDefault, CGPreflightScreenCaptureAccess,
                CGRequestScreenCaptureAccess,
            )
            from Cocoa import NSBitmapImageRep
            import objc

            # Check screen recording permission FIRST.
            # On macOS 10.15+, CGPreflightScreenCaptureAccess returns False
            # if Python.app hasn't been granted Screen Recording in
            # System Preferences > Privacy & Security.
            if not CGPreflightScreenCaptureAccess():
                # Trigger the system permission prompt (one-time)
                CGRequestScreenCaptureAccess()
                if not ScreenCapture._permission_warned:
                    ScreenCapture._permission_warned = True
                    print("👁️ Screen Recording permission not granted for this app.")
                    print("   请在 系统设置 > 隐私与安全性 > 屏幕录制 中授权本应用。")
                    # Try to open System Settings to the right page
                    try:
                        subprocess.Popen(
                            ["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        )
                    except Exception:
                        pass
                raise PermissionError("Screen Recording permission denied")

            NSJPEGFileType = 3
            raw_bytes = None

            with objc.autorelease_pool():
                image_ref = CGWindowListCreateImage(
                    CGRectInfinite,
                    kCGWindowListOptionOnScreenOnly,
                    kCGNullWindowID,
                    kCGWindowImageDefault,
                )
                if image_ref:
                    rep = NSBitmapImageRep.alloc().initWithCGImage_(image_ref)
                    jpeg_data = rep.representationUsingType_properties_(
                        NSJPEGFileType, {}
                    )
                    # Copy to Python bytes BEFORE pool drains
                    raw_bytes = bytes(jpeg_data)
                    del jpeg_data, rep, image_ref
            # autorelease_pool drains here — all ObjC temporaries freed

            if raw_bytes is not None and len(raw_bytes) > 1000:
                # Sanity check: a valid JPEG screenshot should be > 1KB.
                # A permission-denied capture may return a tiny black image.
                img = Image.open(io.BytesIO(raw_bytes))
                del raw_bytes

                # Downscale to ~720p to save memory & API tokens
                max_width = 1280
                if img.width > max_width:
                    ratio = max_width / img.width
                    new_size = (max_width, int(img.height * ratio))
                    resized = img.resize(new_size, Image.LANCZOS)
                    img.close()
                    img = resized

                img.load()
                quartz_ok = True
                return img
            else:
                if raw_bytes is not None:
                    del raw_bytes
                print("👁️ Quartz capture returned empty/tiny image, falling back to CLI")

        except ImportError:
            pass  # pyobjc not installed
        except PermissionError:
            pass  # handled above, fall through to CLI
        except Exception as e:
            print(f"👁️ Quartz capture failed (falling back to CLI): {e}")

        # ---- Fallback: screencapture CLI ----
        # The screencapture CLI tool uses its own TCC entry (Terminal.app or
        # the host .command launcher), which may have screen recording permission
        # even when Python.app does not.
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            temp_path = f.name
        if os.path.exists(temp_path):
            os.unlink(temp_path)

        try:
            result = subprocess.run(
                ["screencapture", "-x", "-t", "jpg", temp_path],
                capture_output=True,
                text=True,
                timeout=5,
            )

            if result.returncode == 0 and os.path.exists(temp_path) and os.path.getsize(temp_path) > 0:
                img = Image.open(temp_path)
                max_width = 1280
                if img.width > max_width:
                    ratio = max_width / img.width
                    new_size = (max_width, int(img.height * ratio))
                    resized = img.resize(new_size, Image.LANCZOS)
                    img.close()
                    img = resized
                img.load()
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass
                return img
            else:
                if os.path.exists(temp_path):
                    os.unlink(temp_path)
                print(f"👁️ Silent capture failed (return={result.returncode}): {result.stderr}")
                return None

        except subprocess.TimeoutExpired:
            print("👁️ Silent capture timed out")
            if os.path.exists(temp_path):
                os.unlink(temp_path)
            return None
        except Exception as e:
            print(f"👁️ Silent capture exception: {e}")
            if os.path.exists(temp_path):
                os.unlink(temp_path)
            return None
