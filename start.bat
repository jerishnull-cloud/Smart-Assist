@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Please complete the Python setup steps in README.md first.
  pause
  exit /b 1
)
echo Starting SmartAssist at http://127.0.0.1:5000
echo Your browser will open automatically. Keep this window open while chatting.
echo Press Ctrl+C here to stop the server.
".venv\Scripts\python.exe" -u app.py --open-browser
if errorlevel 1 pause
