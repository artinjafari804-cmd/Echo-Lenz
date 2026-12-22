@echo off
cd /d "%~dp0"
if "%~1"=="" (
  call START.cmd --foreground
) else (
  call START.cmd %*
)
