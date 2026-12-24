@echo off
setlocal
cd /d "%~dp0"
python -c "import win32gui,win32com.client,numpy" >nul 2>&1
if errorlevel 1 (
    start "" "distance.html"
    exit /b
)
python "demo\show.py"
