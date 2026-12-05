@echo off
chcp 65001 >nul
title KI-Assistent - Installation
cd /d "%~dp0"
rem Standard: grafischer Installer in einem Fenster (Willkommen, Fortschritt, Abschluss).
rem "Installieren.bat -Konsole" startet die Installation wie frueher im Textfenster.
if /i "%~1"=="-Konsole" goto konsole
if exist "%~dp0installer\oberflaeche.ps1" (
  start "" powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0installer\oberflaeche.ps1" %*
  exit /b 0
)

:konsole
if /i "%~1"=="-Konsole" shift
echo.
echo  ============================================================
echo   KI-Assistent installieren
echo   Entwickelt von Team Roland und Kati
echo   Alles wird in diesen Ordner geladen - nichts systemweit.
echo   Kann jederzeit erneut gestartet werden, um Fehlendes
echo   zu ergaenzen oder zu reparieren.
echo  ============================================================
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\installieren.ps1" %1 %2
if errorlevel 2 (
  echo.
  echo  Installation abgebrochen.
  pause
  exit /b 2
)
if errorlevel 1 (
  echo.
  echo  Die Installation ist noch nicht vollstaendig - Details in installieren.log
  pause
  exit /b 1
)
echo.
pause
