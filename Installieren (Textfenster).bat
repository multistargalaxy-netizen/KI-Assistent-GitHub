@echo off
rem Sicherheits-Installer: installiert im normalen Textfenster (ohne grafisches Fenster).
rem Nutzen, falls "Installieren.bat" kein Fenster zeigt oder dort ein Fehler auftritt.
call "%~dp0Installieren.bat" -Konsole -OhneFenster %1 %2
