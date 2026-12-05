@echo off
chcp 65001 >nul
title KI-Assistent - Notfall-Rueckgaengig
cd /d "%~dp0jarvis_hud"
set "PATH=%~dp0jarvis_hud\Git\cmd;%~dp0jarvis_hud\Git\bin;%~dp0jarvis_hud\Node;%PATH%"
"%~dp0jarvis_hud\Python\python.exe" "%~dp0jarvis_hud\backend\notfall_rueckgaengig.py"
echo.
pause
