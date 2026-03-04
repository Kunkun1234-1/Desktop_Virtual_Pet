#!/bin/bash

# Define paths
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
ROOT="$DIR/.."
VENV_ACTIVATE="$ROOT/.venv/bin/activate"
SERVICE_SCRIPT="$ROOT/gpt_sovits_service.py"
APP_PATH="$ROOT/dist/AI Pet Buddy.app/Contents/MacOS/AI Pet Buddy"

# Check if venv exists
if [ ! -f "$VENV_ACTIVATE" ]; then
    echo "❌ Error: Virtual environment not found at $VENV_ACTIVATE"
    echo "Please run this script from the project root."
    exit 1
fi

# Activate venv
source "$VENV_ACTIVATE"

# Check if service script exists
if [ ! -f "$SERVICE_SCRIPT" ]; then
    echo "❌ Error: Service script not found at $SERVICE_SCRIPT"
    exit 1
fi

# Start GPT-SoVITS Service in background
echo "🎤 Starting GPT-SoVITS Service..."

# Setup PYTHONPATH for GPT-SoVITS module imports
export PYTHONPATH="$ROOT/src:$ROOT/third_party/gpt_sovits_repo:$ROOT/third_party/gpt_sovits_repo/GPT_SoVITS:$PYTHONPATH"

python "$SERVICE_SCRIPT" > service.log 2>&1 &
SERVICE_PID=$!

echo "✅ Service started with PID $SERVICE_PID"
echo "⏳ Waiting 5 seconds for service to warm up..."
sleep 5

# Start the App
echo "🚀 Starting AI Pet Buddy..."
if [ -f "$APP_PATH" ]; then
    "$APP_PATH"
else
    echo "❌ App not found at $APP_PATH. Did you build it?"
    echo "Trying to run from source..."
    python -m desktop_pet
fi

# Cleanup on exit
echo "🛑 Stopping GPT-SoVITS Service..."
kill $SERVICE_PID
