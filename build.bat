@echo off
REM One-click build script for WorkAssistant (Windows)
REM Usage: build.bat
cd /d "%~dp0"

echo [1/3] Generating app icon...
python make_icon.py || goto :error

echo [2/3] Running smoke tests (offscreen)...
set QT_QPA_PLATFORM=offscreen
python test_smoke.py || goto :error
set QT_QPA_PLATFORM=

echo [3/3] Building exe with PyInstaller...
python -m PyInstaller --noconfirm --clean --onefile --windowed --name WorkAssistant --icon icons/app.ico --add-data "icons;icons" main.py || goto :error

echo.
echo Build OK: dist\WorkAssistant.exe
goto :eof

:error
echo Build FAILED.
exit /b 1
