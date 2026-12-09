#!/bin/bash
# MINT RU - Studio launcher (macOS). Double-click or run: ./run_mac.command
cd "$(dirname "$0")"
xattr -dr com.apple.quarantine . 2>/dev/null
chmod +x Grain_structure/bin/mac/* 2>/dev/null
if ! command -v python3 >/dev/null; then
  echo "Python 3 not found. Install from https://www.python.org/downloads/ then run again."; read -p "Press Enter..."; exit 1
fi
if [ ! -d .venv ]; then
  echo "First run: setting up (1-2 min)..."
  python3 -m venv .venv || exit 1
  .venv/bin/pip install --quiet --upgrade pip
  .venv/bin/pip install --quiet -r requirements.txt || { echo "Install failed"; read -p "Press Enter..."; exit 1; }
fi
if ! command -v povray >/dev/null && [ ! -x /opt/homebrew/bin/povray ] && [ ! -x /usr/local/bin/povray ]; then
  echo "NOTE: POV-Ray missing (needed for Grain Structure). Install Homebrew (brew.sh) then: brew install povray"
fi
exec .venv/bin/python app.py
