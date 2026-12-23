@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_exe.ps1"
set "BUILD_EXIT_CODE=%errorlevel%"
echo.
pause
exit /b %BUILD_EXIT_CODE%
