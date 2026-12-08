# Startet den grafischen Installer. Scheitert er (egal warum), wird der Fehler in
# "installer-fehler.txt" gespeichert und die Installation im normalen Textfenster gestartet.
$root = Split-Path -Parent $PSScriptRoot
# Wird PowerShell "versteckt" gestartet, würde Windows sonst auch das erste Fenster (den Installer)
# versteckt öffnen. Ein erster ShowWindow-Aufruf auf die Konsole verbraucht diese Vorgabe.
try {
    Add-Type -Namespace KI -Name Fenster -MemberDefinition @'
[DllImport("kernel32.dll")] public static extern IntPtr GetConsoleWindow();
[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr handle, int mode);
'@
    $konsole = [KI.Fenster]::GetConsoleWindow()
    [void][KI.Fenster]::ShowWindow($konsole, 0)
} catch {}
$params = @{}
if ($args -contains '-DirektPruefen') { $params['DirektPruefen'] = $true }
if ($args -contains '-NurCPU') { $params['NurCPU'] = $true }
if ($args -contains '-OhneDenkmodell') { $params['OhneDenkmodell'] = $true }
if ($args -contains '-Lokal') { $params['Lokal'] = $true }
if ($args -contains '-Cloud') { $params['Cloud'] = $true }
# Solaris konnte nicht starten: Grund anzeigen und Reparatur anbieten
$stelle = [array]::IndexOf($args, '-Reparatur')
if ($stelle -ge 0 -and $stelle + 1 -lt $args.Count) { $params['Reparatur'] = [string]$args[$stelle + 1] }
try {
    & (Join-Path $PSScriptRoot 'oberflaeche.ps1') @params
}
catch {
    try { ($_ | Out-String) | Set-Content -Encoding UTF8 -Path (Join-Path $root 'installer-fehler.txt') } catch {}
    $bat = Join-Path $root 'Installieren.bat'
    Start-Process -FilePath 'cmd.exe' -ArgumentList ('/c ""' + $bat + '" -Konsole"') -WorkingDirectory $root
}
