@echo off
cd /d "%~dp0"
start "" cmd /c "timeout /t 3 >nul & start chrome --app=http://127.0.0.1:8000"
.venv\Scripts\python -m uvicorn backend.app.main:app --port 8000
pause
