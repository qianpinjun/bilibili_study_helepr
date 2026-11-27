@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" bili_web.py
) else (
    python bili_web.py
)
pause
