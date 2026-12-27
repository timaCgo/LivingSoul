@echo off
cd /d "%~dp0"
if not exist .venv py -3 -m venv .venv || goto :error
.venv\Scripts\python -m pip install -r requirements.txt || goto :error
if not exist .env copy .env.example .env
echo Open http://127.0.0.1:8000
.venv\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
:error
pause
