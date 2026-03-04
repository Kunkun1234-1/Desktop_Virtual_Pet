# 🐱 AI-Pet Buddy（灵动桌宠）

> A Desktop AI Companion blending emotional companionship with productivity tools. Built with PyQt6 + Live2D, featuring voice/visual multimodal interaction.

融合"情感陪伴"与"效率工具"的桌面智能体，提供语音/视觉多模态交互、始终置顶的透明窗口、智能计时与剪贴板助手等功能。支持 macOS 与 Windows。

## ✨ 功能一览

| 功能 | 说明 | 核心文件 |
|------|------|----------|
| 🪟 窗口管理 | 置顶、边缘吸附、透明点击穿透 | [window.py](src/desktop_pet/ui/window.py) |
| 🎭 状态机 | Idle / Listening / Thinking / Working | [state.py](src/desktop_pet/core/state.py) |
| 🎤 语音助手 | ASR → LLM → TTS 全链路 | [voice_manager.py](src/desktop_pet/features/voice_manager.py) |
| 🤖 AI 对话 | Gemini / OpenAI 双引擎 | [ai_agent.py](src/desktop_pet/features/ai_agent.py) |
| ⏱️ 计时器 | 自然语言解析、可视化提醒 | [timer.py](src/desktop_pet/features/timer.py) |
| 📋 剪贴板 | 变动监听与辅助功能 | [clipboard_monitor.py](src/desktop_pet/features/clipboard_monitor.py) |
| 📸 截屏分析 | 屏幕抓取与 AI 分析 | [screen_capture.py](src/desktop_pet/utils/screen_capture.py) |
| 🎨 Live2D | 流畅 2D 角色动画与交互 | [assets/live2d/](assets/live2d/) |

## 📁 目录结构

```text
Desktop_Virtual_Pet/
├── src/                              # 源码根目录
│   ├── main.py                       # 入口 (直接启动 UI)
│   ├── launcher.py                   # CLI 入口 (自动管理语音服务)
│   └── desktop_pet/                  # 核心包
│       ├── app_main.py               # QApplication 初始化
│       ├── cli.py                    # CLI 编排 (服务 + UI)
│       ├── config/                   # 配置模块
│       │   └── defaults.json         # 默认配置
│       ├── core/                     # 核心逻辑
│       │   ├── config.py             # ConfigManager
│       │   ├── state.py              # 宠物状态机
│       │   └── worker.py             # 后台任务
│       ├── features/                 # 功能模块
│       │   ├── ai_agent.py           # AI 对话引擎
│       │   ├── voice_manager.py      # 语音链路管理
│       │   ├── clipboard_monitor.py  # 剪贴板监控
│       │   ├── system_monitor.py     # 系统监控
│       │   └── timer.py              # 计时器
│       ├── services/                 # 外部服务
│       │   └── tts/
│       │       └── gpt_sovits_service.py  # GPT-SoVITS 推理服务
│       ├── ui/                       # 界面组件
│       │   ├── window.py             # 主窗口 PetWindow
│       │   ├── menu.py               # 右键菜单
│       │   ├── speech_bubble.py      # 对话气泡
│       │   ├── chat_input.py         # 聊天输入
│       │   ├── settings_dialog.py    # 设置窗口
│       │   ├── screenshot_dialog.py  # 截屏对话框
│       │   ├── timer_dialog.py       # 计时器弹窗
│       │   ├── mini_ball.py          # 悬浮球
│       │   └── ...                   # 其他 UI 组件
│       └── utils/                    # 工具集
│           ├── path_utils.py         # 路径解析
│           ├── icon_factory.py       # 图标生成
│           └── screen_capture.py     # 屏幕截取
├── assets/                           # 静态资源
│   ├── live2d/                       # Live2D 模型
│   ├── theme/icons/                  # 图标资源
│   └── pet_*.png                     # 宠物状态图
├── configs/
│   └── config.json                   # 运行时配置
├── models/                           # TTS 模型
│   ├── huohuo/                       # 霍霍角色
│   └── tail/                         # tail 角色
├── third_party/                      # 第三方依赖 (GPT-SoVITS)
├── tests/                            # 测试
├── scripts/                          # 脚本
│   ├── dev_run.py                    # 开发模式运行
│   ├── run_with_voice.sh             # 带语音启动
│   └── tools/                        # 模型下载等工具
├── setup/                            # 打包脚本
├── .env                              # 环境变量 (不入库)
├── .env.example                      # 环境变量模板
└── requirements.txt                  # Python 依赖
```

## 🚀 快速开始

### 环境要求

- Python 3.10+
- macOS（推荐）或 Windows
- portaudio（macOS 系统依赖）

### 安装

```bash
# 1. 克隆项目
git clone <repo-url> && cd Desktop_Virtual_Pet

# 2. 创建虚拟环境
python3 -m venv .venv
source .venv/bin/activate

# 3. 安装系统依赖 (macOS)
brew install portaudio

# 4. 安装 Python 依赖
pip install -r requirements.txt

# 5. 配置环境变量
cp .env.example .env
# 编辑 .env，填入你的 API Key
```

### 运行

#### 🖱️ 一键启动（推荐）

```bash
# macOS 下双击 start.command 即可，或在终端运行：
bash start.command
```

#### 📱 生成 macOS .app 应用

```bash
# 生成 .app 到 dist/ 目录，可拖到 Dock
bash scripts/create_app.sh

# 安装到应用程序
cp -r "dist/AI Pet Buddy.app" /Applications/
```

#### 🔄 开机自启

```bash
# 注册开机自启
bash scripts/setup_autostart.sh --install

# 取消开机自启
bash scripts/setup_autostart.sh --uninstall
```

#### 🛠️ 开发模式

```bash
source .venv/bin/activate

# 仅启动 UI（跳过语音服务）
SKIP_INTERNAL_SERVICE=1 python3 src/main.py

# 完整启动（自动管理语音服务 + UI）
PYTHONPATH=src python -m desktop_pet
```

## ⚙️ 配置说明

### 环境变量 (.env)

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `GEMINI_API_KEY` | Gemini API Key | — |
| `GEMINI_BASE_URL` | Gemini API 地址 | — |
| `GEMINI_MODEL` | 模型名称 | `gemini-2.0-flash` |
| `TTS_TYPE` | 语音引擎: `edge` / `gpt_sovits` | `edge` |
| `GPT_SOVITS_URL` | GPT-SoVITS 服务地址 | `http://127.0.0.1:9880` |

### 应用配置 (configs/config.json)

| 字段 | 说明 |
|------|------|
| `voice_mode_enabled` | 开启语音 |
| `voice_backend` | 语音后端: `edge` / `gpt_sovits` |
| `interaction_mode` | 交互模式: `moe` |
| `clipboard_monitor_enabled` | 剪贴板监控 |
| `ai_model_type` | AI 模型: `simple` / `complex` |

## 🧪 测试

```bash
source .venv/bin/activate
PYTHONPATH=src PET_ENABLE_LIVE2D=0 python -m unittest discover -s tests -v
```

## 📦 打包

```bash
# macOS
source .venv/bin/activate
# 参见 setup/ 目录下的打包脚本
python setup/setup_mac.py
```

## ❓ 常见问题

| 问题 | 解决方案 |
|------|----------|
| 语音不可用 | 检查 `.env` 中 `TTS_TYPE` 与后端配置；edge 需联网 |
| API 无响应 | 确认 API Key/URL 正确，网络可达 |
| Live2D 不显示 | 确保 `assets/live2d/` 目录完整 |
| 打包失败 | 检查虚拟环境是否激活、资源文件是否齐全 |

## 📜 许可与致谢

本项目依赖以下开源组件：
- [PyQt6](https://pypi.org/project/PyQt6/) — UI 框架
- [edge-tts](https://github.com/rany2/edge-tts) — 在线 TTS
- [openai](https://github.com/openai/openai-python) — AI API
- [google-generativeai](https://github.com/google-gemini/generative-ai-python) — Gemini API
- [GPT-SoVITS](https://github.com/RVC-Boss/GPT-SoVITS) — 本地语音合成
