@echo off
setlocal
cd /d "%~dp0"
if not exist "jarvis_hud\Python\pythonw.exe" (
  echo.
  echo  Der Assistent ist noch nicht installiert.
  echo  Bitte zuerst "Installieren.bat" starten.
  echo.
  pause
  exit /b 1
)
start "" "%~dp0jarvis_hud\Python\pythonw.exe" -B "%~dp0run_jarvis.py" %*
