@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Set up Python using the Windows setup steps in README.md.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -B panda_teleop.py %*
set "result=%errorlevel%"
if not "%result%"=="0" pause
exit /b %result%
