@echo off
echo === Onyx Windows Setup ===
python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -e ".[ocr,windows,dev]"

echo.
echo Setup complete!
echo IMPORTANT: Put your Shadow Priest deck in Deck Slot #1 (top-left FIRST slot) in Hearthstone!
echo Try: .venv\Scripts\activate.bat ^&^& onyx deck
pause
