"""
Mac平台打包配置文件
使用py2app将Python应用打包为Mac应用
"""
from setuptools import setup

APP = ['src/main.py']
DATA_FILES = [
    'assets',
    'config.json',
    '.env.example'
]

# 包含的Python包
PACKAGES = [
    'PyQt6',
    'Pillow',
    'requests',
    'SpeechRecognition',
    'openai',
    'google-generativeai',
    'edge_tts',
    'python_dotenv'
]

# 系统框架依赖（macOS特定）
FRAMEWORKS = [
    '/System/Library/Frameworks/AppKit.framework',  # macOS GUI支持
    '/System/Library/Frameworks/AVFoundation.framework',  # 音频支持
]

OPTIONS = {
    'argv_emulation': False,
    'strip': True,
    'optimize': 2,
    'iconfile': 'assets/theme/icons/huohuo_avatar.png',  # 应用图标
    'packages': PACKAGES,
    'includes': [
        'PyQt6.QtCore',
        'PyQt6.QtGui', 
        'PyQt6.QtWidgets',
        'PyQt6.QtWebEngineWidgets',
        'speech_recognition',
        'edge_tts',
        'openai',
        'google.generativeai',
        'PIL',
        'PIL.Image',
        'PIL.ImageDraw',
        'requests',
        'dotenv'
    ],
    'resources': DATA_FILES,
    'plist': {
        'CFBundleName': 'AI Pet Buddy',
        'CFBundleDisplayName': 'AI桌宠伙伴',
        'CFBundleVersion': '1.0.0',
        'CFBundleShortVersionString': '1.0.0',
        'CFBundleIdentifier': 'com.aipet.desktop',
        'CFBundlePackageType': 'APPL',
        'CFBundleSignature': 'AIPE',
        'LSMinimumSystemVersion': '10.12',
        'NSHighResolutionCapable': True,
        'NSHumanReadableCopyright': 'Copyright © 2024 AI Pet Buddy',
        'LSUIElement': True,  # 不在Dock显示图标
    }
}

setup(
    app=APP,
    data_files=DATA_FILES,
    options={'py2app': OPTIONS},
    setup_requires=['py2app'],
)