@echo off
REM Windows平台打包脚本
REM 用于将AI桌宠打包为Windows可执行文件

echo 🚀 开始打包Windows应用...

REM 检查Python虚拟环境
if "%VIRTUAL_ENV%"=="" (
    echo ⚠️ 请先激活Python虚拟环境:
    echo    .venv\Scripts\activate
    pause
    exit /b 1
)

REM 安装打包依赖
echo 📦 安装打包依赖...
pip install pyinstaller

REM 清理之前的构建
echo 🧹 清理之前的构建...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist *.spec del *.spec

REM 创建版本信息文件
echo 📝 创建版本信息文件...
(
echo VSVersionInfo
echo(
echo struct
echo(
echo     ffi = FixedFileInfo
echo(
echo         filevers=%281, 0, 0, 0%^),
echo         prodvers=%281, 0, 0, 0%^),
echo         mask=0x3f,
echo         flags=0x0,
echo         OS=0x40004,
echo         fileType=0x1,
echo         subtype=0x0,
echo         date=%280, 0^)
echo(
echo     kids = [
echo(
echo         StringFileInfo
echo(
echo             [
echo(
echo             StringTable
echo(
echo                 u'040904B0',
echo(
echo                 [StringStruct(u'CompanyName', u'AI Pet Buddy'^),
echo                 StringStruct(u'FileDescription', u'AI桌面宠物伙伴'^),
echo                 StringStruct(u'FileVersion', u'1.0.0.0'^),
echo                 StringStruct(u'InternalName', u'AI Pet Buddy'^),
echo                 StringStruct(u'LegalCopyright', u'Copyright © 2024 AI Pet Buddy'^),
echo                 StringStruct(u'OriginalFilename', u'AI Pet Buddy.exe'^),
echo                 StringStruct(u'ProductName', u'AI桌宠伙伴'^),
echo                 StringStruct(u'ProductVersion', u'1.0.0.0'^)^]
echo(
echo             ^]
echo(
echo         ^),
echo(
echo         VarFileInfo
echo(
echo             [VarStruct(u'Translation', [1033, 1200^]^)^]
echo(
echo     ^]
echo(
echo ^)
) > version_info.txt

REM 打包应用
echo 🏗️ 正在打包应用...
pyinstaller --onefile --windowed --name="AI Pet Buddy" --icon="assets\theme\icons\huohuo_avatar.png" --version-file=version_info.txt --add-data="assets;assets" --add-data="config.json;." --add-data=".env.example;." --hidden-import="PyQt6.QtCore" --hidden-import="PyQt6.QtGui" --hidden-import="PyQt6.QtWidgets" --hidden-import="PyQt6.QtWebEngineWidgets" --hidden-import="speech_recognition" --hidden-import="edge_tts" --hidden-import="openai" --hidden-import="google.generativeai" --hidden-import="PIL" --hidden-import="PIL.Image" --hidden-import="PIL.ImageDraw" --hidden-import="requests" --hidden-import="dotenv" --exclude-module="matplotlib" --exclude-module="numpy" --exclude-module="pandas" --exclude-module="scipy" --exclude-module="sklearn" --exclude-module="tensorflow" --exclude-module="torch" --exclude-module="cv2" src/main.py

REM 清理版本信息文件
del version_info.txt

REM 检查结果
if exist "dist\AI Pet Buddy.exe" (
    echo ✅ 打包成功！
    echo 📱 可执行文件位置: dist\AI Pet Buddy.exe
    echo ""
    echo 🎯 使用方法:
    echo    1. 双击 dist\AI Pet Buddy.exe 运行
    echo    2. 可以创建桌面快捷方式
    echo ""
    echo ⚠️  注意事项:
    echo    - 首次运行可能会提示Windows Defender警告，请选择允许
    echo    - 确保所有依赖文件在相同目录下
    pause
) else (
    echo ❌ 打包失败，请检查错误信息
    pause
    exit /b 1
)