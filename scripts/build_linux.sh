#!/usr/bin/env bash
# Audio Editor Pro - Linux build. Output: dist/AudioEditorPro/AudioEditorPro
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -x ".venv/bin/python" ]; then
    echo "[ERROR] Run scripts/setup_linux.sh first."; exit 1
fi
PY=".venv/bin/python"

echo "[1/4] Installing build tools ..."
"$PY" -m pip install -r requirements-build.txt

echo "[2/4] Cleaning old build output ..."
rm -rf build dist

echo "[3/4] Building with PyInstaller ..."
"$PY" -m PyInstaller --noconfirm --clean AudioEditorPro.spec

if [ ! -d "ffmpeg" ] || [ -z "$(ls -A ffmpeg 2>/dev/null)" ]; then
    echo "[NOTE] No ffmpeg/ folder with binaries was found. FFmpeg will NOT be bundled;"
    echo "       users must install FFmpeg on their system."
fi

echo "[4/4] Running the built-in self-test ..."
if ! ./dist/AudioEditorPro/AudioEditorPro --selftest; then
    echo "[ERROR] Self-test failed. Do not distribute this build."; exit 1
fi

echo
echo "Build finished: dist/AudioEditorPro/AudioEditorPro"
echo "Distribute by zipping the whole dist/AudioEditorPro folder."
