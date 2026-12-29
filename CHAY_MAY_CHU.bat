@echo off
setlocal
cd /d "%~dp0server"
set PYTHONUTF8=1
where python >nul 2>&1
if errorlevel 1 (
 echo Can cai Python 3.12 va bat Add Python to PATH.
 pause
 exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
 python -m venv .venv
 if errorlevel 1 goto :failed
)
if not exist ".venv\smartcane-ready" (
 .venv\Scripts\python.exe -m pip install -r requirements.txt
 if errorlevel 1 goto :failed
 echo ok>.venv\smartcane-ready
)
if not exist settings.json (
 .venv\Scripts\python.exe setup_local.py
 if errorlevel 1 goto :failed
)
.venv\Scripts\python.exe server.py
:failed
pause
