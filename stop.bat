@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0server\windows-service.ps1" stop
set "result=%errorlevel%"
if not "%result%"=="0" pause
exit /b %result%
