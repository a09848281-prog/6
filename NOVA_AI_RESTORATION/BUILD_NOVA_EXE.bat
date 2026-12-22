@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
where py.exe >nul 2>nul
if errorlevel 1 (
  echo Python Launcher not found. Install Python 3.11 x64 first.
  pause
  exit /b 1
)
py -3.11 -c "import sys; print(sys.version)" >nul 2>nul
if errorlevel 1 (
  echo Python 3.11 x64 is required.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build_windows.ps1" %*
if errorlevel 1 (
  echo.
  echo Build failed. Read the error above and SETUP_GUIDE_JA.md.
  pause
  exit /b 1
)
echo.
echo Build completed successfully.
echo EXE: %~dp0dist\NOVA_AI_RESTORATION\NOVA_AI_RESTORATION.exe
echo Installer: %~dp0dist_installer\NOVA_AI_RESTORATION_Setup_1.0.0.exe
pause
