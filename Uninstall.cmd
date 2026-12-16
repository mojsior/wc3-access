@echo off
rem Removes WC3 Access's menu helper (winmm.dll) from Warcraft III. Close the game first.
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Uninstall
echo.
echo You can now delete the WC3 Access folder.
pause
