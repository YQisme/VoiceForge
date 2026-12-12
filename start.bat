@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0server\windows-service.ps1" start
set "result=%errorlevel%"
echo.
if "%result%"=="0" echo The service will keep running after this window closes.
pause
exit /b %result%
