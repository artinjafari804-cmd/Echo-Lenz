@echo off
setlocal
cd /d "%~dp0"
set "API_PORT=8767"
echo Starting Echo Lenz... The launcher will choose an available local port.
where python >nul 2>nul
if errorlevel 1 (
  echo Python 3.10 or newer is required.
  pause
  exit /b 1
)
python scripts\launch.py %*
if errorlevel 1 (
  echo Echo Lenz could not start. Read the error above.
  pause
  exit /b 1
)
