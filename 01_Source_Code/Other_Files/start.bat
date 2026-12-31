@echo off
echo ========================================================
echo Starting District Grievance AI Portal (FastAPI + React)
echo ========================================================

cd /d "%~dp0\backend"
echo [1/2] Starting Backend Server on http://localhost:8000 ...
start "FastAPI Backend" cmd /k ".venv\Scripts\uvicorn.exe main:app --host 0.0.0.0 --port 8000 --reload"

timeout /t 3 >nul

echo [2/2] Opening Portal in browser...
start http://localhost:8000

echo System running. Close the server window to stop.
