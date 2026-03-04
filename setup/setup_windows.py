# Windows平台打包配置文件
# 使用PyInstaller将Python应用打包为Windows可执行文件

import sys
import os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

# 应用入口文件
APP_MAIN = 'src/main.py'

# 需要包含的数据文件
DATA_FILES = [
    ('assets', 'assets'),
    ('config.json', '.'),
    ('.env.example', '.')
]

# 需要包含的隐藏导入
HIDDEN_IMPORTS = [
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
]

# Windows特定配置
if sys.platform == 'win32':
    # Windows系统依赖
    HIDDEN_IMPORTS.extend([
        'win32api',
        'win32con', 
        'win32gui',
        'win32process'
    ])

# PyInstaller配置
OPTIONS = [
    '--onefile',  # 打包成单个文件
    '--windowed',  # 不显示控制台窗口
    '--name=AI Pet Buddy',  # 应用名称
    '--icon=assets/theme/icons/huohuo_avatar.png',  # 应用图标
    '--clean',  # 清理临时文件
    '--noconfirm',  # 覆盖现有文件
    '--add-data=assets:assets',  # 添加数据文件
    '--add-data=config.json:.',  # 添加配置文件
    '--add-data=.env.example:.',  # 添加环境变量示例
]

# 添加隐藏导入
for import_name in HIDDEN_IMPORTS:
    OPTIONS.append(f'--hidden-import={import_name}')

# 添加数据文件
for src, dst in DATA_FILES:
    if os.path.exists(src):
        if sys.platform == 'win32':
            OPTIONS.append(f'--add-data={src};{dst}')
        else:
            OPTIONS.append(f'--add-data={src}:{dst}')

# 排除不需要的模块
EXCLUDES = [
    'matplotlib',
    'numpy',
    'pandas',
    'scipy',
    'sklearn',
    'tensorflow',
    'torch',
    'cv2'
]

for exclude in EXCLUDES:
    OPTIONS.append(f'--exclude-module={exclude}')

# 版本信息
VERSION_INFO = {
    'version': '1.0.0.0',
    'company_name': 'AI Pet Buddy',
    'file_description': 'AI桌面宠物伙伴',
    'internal_name': 'AI Pet Buddy',
    'legal_copyright': 'Copyright © 2024 AI Pet Buddy',
    'original_filename': 'AI Pet Buddy.exe',
    'product_name': 'AI桌宠伙伴'
}