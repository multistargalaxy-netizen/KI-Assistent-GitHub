# Startet den grafischen Installer. Scheitert er (egal warum), wird der Fehler in
# "installer-fehler.txt" gespeichert und die Installation im normalen Textfenster gestartet.
$root = Split-Path -Parent $PSScriptRoot
$params = @{}
if ($args -contains '-NurCPU') { $params['NurCPU'] = $true }
if ($args -contains '-OhneDenkmodell') { $params['OhneDenkmodell'] = $true }
try {
    & (Join-Path $PSScriptRoot 'oberflaeche.ps1') @params
}
catch {
    try { ($_ | Out-String) | Set-Content -Encoding UTF8 -Path (Join-Path $root 'installer-fehler.txt') } catch {}
    $bat = Join-Path $root 'Installieren.bat'
    Start-Process -FilePath 'cmd.exe' -ArgumentList ('/c ""' + $bat + '" -Konsole"') -WorkingDirectory $root
}
