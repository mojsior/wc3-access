@echo off
rem Installs WC3 Access's menu helper (winmm.dll) into Warcraft III. Close the game first.
rem Asks Windows for administrator rights, since the game is in Program Files.
net session >nul 2>&1 || (powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" & exit /b)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
echo.
echo Then start "WC3 Access.exe" and Warcraft III.
pause
