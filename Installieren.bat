@echo off
chcp 65001 >nul
title KI-Assistent - Installation
cd /d "%~dp0"
echo.
echo  ============================================================
echo   KI-Assistent installieren
echo   Alles wird in diesen Ordner geladen - nichts systemweit.
echo   Kann jederzeit erneut gestartet werden, um Fehlendes
echo   zu ergaenzen oder zu reparieren.
echo  ============================================================
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\installieren.ps1" %*
if errorlevel 1 (
  echo.
  echo  Die Installation ist noch nicht vollstaendig - Details in installieren.log
  pause
  exit /b 1
)
echo.
pause
