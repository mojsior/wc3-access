@echo off
rem Builds "WC3 Access.exe" (PyInstaller, one file) and puts it in the project's build
rem folder and your Downloads folder. It is the whole mod: it waits for Warcraft III,
rem reads its menus (over the menu page's DevTools port, opened by winmm.dll, see
rem install.ps1) and in a match gives the gameplay keys from the game's memory.
cd /d "%~dp0"
".venv\Scripts\python.exe" -m pip install -q pyinstaller
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --onefile --windowed --name "WC3 Access" ^
  --paths src --distpath build\dist --workpath build\work --specpath build ^
  --add-data "%~dp0speech;speech" --add-data "%~dp0src\wc3access.js;src" ^
  --hidden-import numpy --hidden-import websocket --hidden-import sapi --hidden-import settings --hidden-import mapindex src\launcher.py
if errorlevel 1 exit /b 1
copy /y "build\dist\WC3 Access.exe" "build\WC3 Access.exe"
copy /y "build\dist\WC3 Access.exe" "%USERPROFILE%\Downloads\WC3 Access.exe"
