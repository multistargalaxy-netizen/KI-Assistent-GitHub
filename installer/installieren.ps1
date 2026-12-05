# KI-Assistent – Installation aus dem GitHub-Quellcode.
# Lädt alles Nötige in den eigenen Ordner (nichts wird systemweit installiert, außer ggf. WebView2).
# Kann jederzeit erneut gestartet werden: fertige Schritte werden übersprungen, Fehlendes wird ergänzt.
param(
    [switch]$NurCPU,          # PyTorch ohne Grafikkarten-Unterstützung installieren
    [switch]$OhneDenkmodell   # das große Ollama-Sprachmodell nicht laden
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Root = Split-Path -Parent $PSScriptRoot
$Hud = Join-Path $Root 'jarvis_hud'
$Temp = Join-Path $Root '.runtime\installer'
$Py = Join-Path $Hud 'Python\python.exe'
$Steps = 10
New-Item -ItemType Directory -Force -Path $Temp | Out-Null
foreach ($name in 'tmp', 'roaming', 'local') { New-Item -ItemType Directory -Force -Path (Join-Path $Root ".runtime\$name") | Out-Null }
Start-Transcript -Path (Join-Path $Root 'installieren.log') -Append | Out-Null

# Alle Zwischendateien auf dem Installationslaufwerk ablegen (nicht im Temp-Ordner auf C:)
# und keinen zusätzlichen pip-Zwischenspeicher anlegen – das spart viele Gigabyte.
$scratch = Join-Path $Temp 'tmp'
New-Item -ItemType Directory -Force -Path $scratch | Out-Null
$env:TEMP = $scratch
$env:TMP = $scratch
$env:PIP_NO_CACHE_DIR = '1'
$env:npm_config_cache = Join-Path $Temp 'npm-cache'

function Schritt([int]$Nummer, [string]$Text) {
    Write-Host ''
    Write-Host "[$Nummer/$Steps] $Text" -ForegroundColor Cyan
}
function Info([string]$Text) { Write-Host "       $Text" }
function Fertig([string]$Text) { Write-Host "       $Text" -ForegroundColor Green }
function Laden([string]$Url, [string]$Ziel) {
    Info ("Lade " + (Split-Path $Ziel -Leaf) + ' ...')
    Invoke-WebRequest -Uri $Url -OutFile $Ziel -UseBasicParsing -Headers @{ 'User-Agent' = 'KI-Assistent-Installer' }
}
function Entpacken([string]$Zip, [string]$Ziel) {
    if (Test-Path $Ziel) { Remove-Item $Ziel -Recurse -Force }
    Expand-Archive -Path $Zip -DestinationPath $Ziel -Force
}
function Starte([string]$Programm, [string[]]$Argumente) {
    & $Programm @Argumente
    if ($LASTEXITCODE -ne 0) { throw ((Split-Path $Programm -Leaf) + " meldet Fehler $LASTEXITCODE") }
}

$current = 0
try {
    Write-Host ''
    Write-Host '  KI-Assistent wird eingerichtet. Das dauert beim ersten Mal 15 bis 60 Minuten,' -ForegroundColor White
    Write-Host '  je nach Internet (insgesamt mehrere Gigabyte). Alles landet in diesem Ordner.' -ForegroundColor White

    # Freier Platz auf dem Installationslaufwerk
    $drive = Get-PSDrive -Name (Split-Path -Qualifier $Root).TrimEnd(':')
    $freeGb = [math]::Round($drive.Free / 1GB, 1)
    Write-Host "  Freier Platz auf $($drive.Name): $freeGb GB" -ForegroundColor White
    if ($freeGb -lt 25) {
        throw "Zu wenig Platz auf Laufwerk $($drive.Name): ($freeGb GB frei, mindestens 25 GB nötig). Bitte Platz schaffen oder auf ein anderes Laufwerk kopieren."
    }

    # ------------------------------------------------------------------ 1. Grafikkarte
    $current = 1; Schritt 1 'Grafikkarte erkennen'
    $gpu = $null; $vram = 0
    $smi = (Get-Command nvidia-smi -ErrorAction SilentlyContinue).Source
    if (-not $smi -and (Test-Path "$env:SystemRoot\System32\nvidia-smi.exe")) { $smi = "$env:SystemRoot\System32\nvidia-smi.exe" }
    if ($smi -and -not $NurCPU) {
        $line = & $smi --query-gpu=name,memory.total --format=csv,noheader,nounits 2>$null | Select-Object -First 1
        if ($line) { $parts = $line -split ','; $gpu = $parts[0].Trim(); $vram = [int]$parts[1].Trim() }
    }
    if ($gpu) { Fertig "NVIDIA $gpu mit $([math]::Round($vram / 1024)) GB - schnelle Version mit Grafikkarte" }
    else { Fertig 'Keine NVIDIA-Grafikkarte gefunden - Version für den Prozessor (langsamer, aber vollständig)' }

    # ------------------------------------------------------------------ 2. Python
    $current = 2; Schritt 2 'Python 3.12 (portabel)'
    if (-not (Test-Path $Py)) {
        $zip = Join-Path $Temp 'python.zip'
        Laden 'https://www.nuget.org/api/v2/package/python/3.12.10' $zip
        $unpacked = Join-Path $Temp 'python'
        Entpacken $zip $unpacked
        New-Item -ItemType Directory -Force -Path (Join-Path $Hud 'Python') | Out-Null
        Copy-Item (Join-Path $unpacked 'tools\*') (Join-Path $Hud 'Python') -Recurse -Force
        if (-not (Test-Path (Join-Path $Hud 'Python\pythonw.exe'))) { throw 'Im Python-Paket fehlt pythonw.exe.' }
    }
    $env:PYTHONNOUSERSITE = '1'
    & $Py -m pip --version *> $null
    if ($LASTEXITCODE -ne 0) { Starte $Py @('-m', 'ensurepip', '--upgrade', '--default-pip') }
    Starte $Py @('-m', 'pip', 'install', '--upgrade', '--quiet', '--no-warn-script-location', 'pip', 'setuptools', 'wheel')
    Fertig 'Python bereit'

    # ------------------------------------------------------------------ 3. Python-Pakete
    $current = 3; Schritt 3 'Programmpakete (PyTorch, Spracherkennung, Stimmen ...)'
    if ($gpu) { $index = 'https://download.pytorch.org/whl/cu128' } else { $index = 'https://download.pytorch.org/whl/cpu' }
    Starte $Py @('-m', 'pip', 'install', '--no-warn-script-location', 'torch==2.8.0', 'torchaudio==2.8.0', '--index-url', $index)
    $requirements = Join-Path $Hud 'requirements-lock.txt'
    if (-not $gpu) {
        $cpu = Join-Path $Temp 'requirements-cpu.txt'
        [IO.File]::WriteAllLines($cpu, [string[]](Get-Content $requirements | Where-Object { $_ -notmatch '^nvidia-' }))
        $requirements = $cpu
    }
    try { Starte $Py @('-m', 'pip', 'install', '--no-warn-script-location', '-r', $requirements) }
    catch {
        Info 'Zweiter Versuch ohne Abhängigkeitsprüfung ...'
        Starte $Py @('-m', 'pip', 'install', '--no-warn-script-location', '--no-deps', '-r', $requirements)
    }
    Fertig 'Pakete installiert'

    # ------------------------------------------------------------------ 4. Node
    $current = 4; Schritt 4 'Node (portabel) für die Oberfläche'
    $nodeDir = Join-Path $Hud 'Node'
    if (-not (Test-Path (Join-Path $nodeDir 'node.exe'))) {
        $releases = Invoke-RestMethod 'https://nodejs.org/dist/index.json' -UseBasicParsing
        $pick = $releases | Where-Object { $_.version -like 'v24.*' -and $_.files -contains 'win-x64-zip' } | Select-Object -First 1
        if (-not $pick) { $pick = $releases | Where-Object { $_.lts -and $_.files -contains 'win-x64-zip' } | Select-Object -First 1 }
        $version = $pick.version
        $zip = Join-Path $Temp 'node.zip'
        Laden "https://nodejs.org/dist/$version/node-$version-win-x64.zip" $zip
        $unpacked = Join-Path $Temp 'node'
        Entpacken $zip $unpacked
        New-Item -ItemType Directory -Force -Path $nodeDir | Out-Null
        Copy-Item (Join-Path $unpacked "node-$version-win-x64\*") $nodeDir -Recurse -Force
    }
    $env:PATH = "$nodeDir;$env:PATH"
    Fertig 'Node bereit'

    # ------------------------------------------------------------------ 5. Oberfläche bauen
    $current = 5; Schritt 5 'Oberfläche bauen'
    Push-Location (Join-Path $Hud 'frontend')
    try {
        Starte (Join-Path $nodeDir 'npm.cmd') @('ci', '--no-audit', '--no-fund', '--loglevel=error')
        Starte (Join-Path $nodeDir 'npm.cmd') @('run', 'build')
    } finally { Pop-Location }
    Fertig 'Oberfläche gebaut'

    # ------------------------------------------------------------------ 6. Git
    $current = 6; Schritt 6 'Git (portabel) für Sicherungen bei Selbst-Upgrades'
    $gitDir = Join-Path $Hud 'Git'
    if (-not (Test-Path (Join-Path $gitDir 'cmd\git.exe'))) {
        $release = Invoke-RestMethod 'https://api.github.com/repos/git-for-windows/git/releases/latest' -Headers @{ 'User-Agent' = 'KI-Assistent-Installer' }
        $asset = $release.assets | Where-Object { $_.name -match '^MinGit-[\d.]+(\.windows\.\d+)?-64-bit\.zip$' } | Select-Object -First 1
        if (-not $asset) { throw 'MinGit wurde auf GitHub nicht gefunden.' }
        $zip = Join-Path $Temp 'mingit.zip'
        Laden $asset.browser_download_url $zip
        Entpacken $zip $gitDir
    }
    Fertig 'Git bereit'

    # ------------------------------------------------------------------ 7. Browser
    $current = 7; Schritt 7 'Browser für Web-Recherche'
    $env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $Hud 'Browsers'
    Starte $Py @('-m', 'playwright', 'install', 'chromium')
    Fertig 'Browser bereit'

    # ------------------------------------------------------------------ 8. Anzeige-Laufzeit (WebView2)
    $current = 8; Schritt 8 'Anzeige-Laufzeit (Microsoft WebView2)'
    $webview = Join-Path $Hud 'WebView2'
    if (-not (Test-Path (Join-Path $webview 'msedgewebview2.exe'))) {
        $bases = @("${env:ProgramFiles(x86)}\Microsoft\EdgeWebView\Application", "$env:LOCALAPPDATA\Microsoft\EdgeWebView\Application")
        $found = $null
        for ($attempt = 0; $attempt -lt 2 -and -not $found; $attempt++) {
            $found = $bases | Where-Object { Test-Path $_ } | ForEach-Object { Get-ChildItem $_ -Directory } |
                Where-Object { $_.Name -match '^\d+(\.\d+)+$' -and (Test-Path (Join-Path $_.FullName 'msedgewebview2.exe')) } |
                Sort-Object { [version]$_.Name } -Descending | Select-Object -First 1
            if (-not $found -and $attempt -eq 0) {
                $setup = Join-Path $Temp 'MicrosoftEdgeWebview2Setup.exe'
                Laden 'https://go.microsoft.com/fwlink/p/?LinkId=2124703' $setup
                Info 'Installiere WebView2 von Microsoft ...'
                Start-Process $setup -ArgumentList '/silent', '/install' -Wait
            }
        }
        if ($found) {
            New-Item -ItemType Directory -Force -Path $webview | Out-Null
            Copy-Item (Join-Path $found.FullName '*') $webview -Recurse -Force
            Fertig "WebView2 $($found.Name) übernommen"
        } else { Info 'WebView2 nicht gefunden - der Assistent nutzt dann die Windows-Version.' }
    } else { Fertig 'WebView2 bereit' }

    # ------------------------------------------------------------------ 9. Ollama + Denkmodell
    $current = 9; Schritt 9 'Ollama und Denkmodell'
    $ollamaDir = Join-Path $Root 'Ollama\program'
    $ollama = Join-Path $ollamaDir 'ollama.exe'
    if (-not (Test-Path $ollama)) {
        $zip = Join-Path $Temp 'ollama.zip'
        Laden 'https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip' $zip
        Entpacken $zip $ollamaDir
    }
    # Modelle passend zur Grafikkarte: große Karten bekommen die 32B-Modelle, kleinere die 7B/3B-Versionen.
    if ($vram -ge 22000) {
        $models = [ordered]@{
            chat = @{ name = 'qwen2.5:32b'; reserveGiB = 20 }; coder = @{ name = 'qwen2.5-coder:32b'; reserveGiB = 21 }
            vision = @{ name = 'qwen2.5vl'; reserveGiB = 7 }; embeddings = @{ name = 'nomic-embed-text'; reserveGiB = 0.5 } }
    } else {
        $models = [ordered]@{
            chat = @{ name = 'qwen2.5:7b'; reserveGiB = 5 }; coder = @{ name = 'qwen2.5-coder:7b'; reserveGiB = 5 }
            vision = @{ name = 'qwen2.5vl:3b'; reserveGiB = 4 }; embeddings = @{ name = 'nomic-embed-text'; reserveGiB = 0.5 } }
    }
    [IO.File]::WriteAllText((Join-Path $Hud 'ollama_models.json'), ($models | ConvertTo-Json -Depth 3))
    if (-not $OhneDenkmodell) {
        # Eigener Ollama-Dienst auf einem freien Anschluss, damit die Modelle sicher in diesem Ordner landen.
        $env:OLLAMA_MODELS = Join-Path $Root 'OllamaModels'
        $env:OLLAMA_HOST = '127.0.0.1:11500'
        $env:OLLAMA_NO_CLOUD = '1'
        $service = Start-Process $ollama -ArgumentList 'serve' -WindowStyle Hidden -PassThru
        Start-Sleep -Seconds 6
        try {
            foreach ($entry in $models.GetEnumerator()) {
                Info ("Lade " + $entry.Value.name + ' ...')
                Starte $ollama @('pull', $entry.Value.name)
            }
        } finally { Stop-Process -Id $service.Id -Force -ErrorAction SilentlyContinue }
    }
    Fertig 'Ollama bereit'

    # ------------------------------------------------------------------ 10. Stimmen und Spracherkennung
    $current = 10; Schritt 10 'Spracherkennung und Stimmen'
    $env:JARVIS_VOICE_MODELS = Join-Path $Root 'voice_models'
    Push-Location (Join-Path $Hud 'backend')
    try {
        if ($gpu) { Starte $Py @('-m', 'voice.setup_assets', '--extras') } else { Starte $Py @('-m', 'voice.setup_assets') }
        # Begrüßungsansagen der Einrichtung mit den geladenen Stimmen neu sprechen (ohne festen Assistenten-Namen)
        Starte $Py @('-m', 'voice.setup_narration', '--onboarding')
    } finally { Pop-Location }
    $spoken = Join-Path $Hud 'frontend\public\assets\onboarding'
    $built = Join-Path $Hud 'frontend\dist\assets\onboarding'
    if ((Test-Path $spoken) -and (Test-Path $built)) { Copy-Item (Join-Path $spoken '*') $built -Force }
    Fertig 'Stimmen bereit'

    Write-Host ''
    Write-Host '  Installation abgeschlossen. Jetzt "KI-Assistent.exe" starten.' -ForegroundColor Green
    Write-Host '  Beim ersten Start wählen Sie Namen, Logo, Farbe und Hintergrund Ihres Assistenten.' -ForegroundColor Green
    Stop-Transcript | Out-Null
    exit 0
}
catch {
    Write-Host ''
    Write-Host "  Fehler in Schritt $current von ${Steps}: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host '  Einfach "Installieren.bat" erneut starten - fertige Schritte werden übersprungen.' -ForegroundColor Yellow
    Write-Host '  Details stehen in "installieren.log".' -ForegroundColor Yellow
    Stop-Transcript | Out-Null
    exit 1
}
