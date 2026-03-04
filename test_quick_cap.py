#!/usr/bin/env python3
"""Quick test: does screen capture work from this terminal's Python?"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))
from desktop_pet.utils.screen_capture import ScreenCapture

img = ScreenCapture.capture_silent()
if img:
    print(f"✅ 截屏成功! size={img.size}, mode={img.mode}")
    img.close()
else:
    print("❌ 截屏失败")
