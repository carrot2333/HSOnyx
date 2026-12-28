#!/usr/bin/env bash
set -euo pipefail

echo "=== HsOnyx macOS Setup ==="
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[ocr,macos,dev]"

echo ""
echo "Setup complete!"
echo "Reminder (macOS Permissions):"
echo "  System Settings -> Privacy & Security -> Screen Recording -> enable your Terminal/Python"
echo "  System Settings -> Privacy & Security -> Accessibility    -> enable your Terminal/Python"
echo ""
echo "IMPORTANT: Put your Shadow Priest deck in Deck Slot #1 (top-left FIRST slot) in Hearthstone!"
echo "Try: source .venv/bin/activate && hsonyx deck"
