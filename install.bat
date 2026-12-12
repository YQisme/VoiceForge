@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0server\install-windows.ps1" %*
set "result=%errorlevel%"
echo.
pause
exit /b %result%
