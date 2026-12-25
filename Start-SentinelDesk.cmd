@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Setup missing. Follow README setup first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m uvicorn sentineldesk.app:create_app --factory --host 127.0.0.1 --port 8100
pause
