@echo off
cd /d "%~dp0"
echo Stopping any old server on port 8765...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8765" ^| findstr "LISTENING"') do taskkill /F /PID %%a >nul 2>&1
echo Starting Universe Sandbox Object & Simulation Studio...
python server.py
pause
