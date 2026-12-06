#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

python3 -m venv .venv_mac
source .venv_mac/bin/activate
python -m pip install --upgrade pip
python -m pip install yt-dlp imageio-ffmpeg qrcode customtkinter pillow pyinstaller
python build_mac.py
