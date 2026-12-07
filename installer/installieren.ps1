# KI-Assistent – Installation aus dem GitHub-Quellcode.
# Lädt alles Nötige in den eigenen Ordner (nichts wird systemweit installiert, außer ggf. WebView2).
# Kann jederzeit erneut gestartet werden: fertige Schritte werden übersprungen, Fehlendes wird ergänzt.
param(
    [switch]$NurCPU,          # PyTorch ohne Grafikkarten-Unterstützung installieren
    [switch]$OhneDenkmodell,  # das große Ollama-Sprachmodell nicht laden
    [switch]$OhneFenster      # ohne Willkommens- und Fertig-Fenster (nur Konsole)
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
    # Download mit Prozentanzeige (alle 5 %), damit man bei großen Dateien den Fortschritt sieht
    $name = Split-Path $Ziel -Leaf
    Info ("Lade " + $name + ' ...')
    Add-Type -AssemblyName System.Net.Http
    $client = New-Object System.Net.Http.HttpClient
    $client.Timeout = [TimeSpan]::FromMinutes(90)
    $client.DefaultRequestHeaders.UserAgent.ParseAdd('KI-Assistent-Installer')
    try {
        $antwort = $client.GetAsync($Url, [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
        $null = $antwort.EnsureSuccessStatusCode()
        $gesamt = $antwort.Content.Headers.ContentLength
        $quelle = $antwort.Content.ReadAsStreamAsync().GetAwaiter().GetResult()
        $datei = [System.IO.File]::Create($Ziel)
        try {
            $puffer = New-Object byte[] (1MB)
            $geladen = [long]0
            $gemeldet = -5
            while (($n = $quelle.Read($puffer, 0, $puffer.Length)) -gt 0) {
                $datei.Write($puffer, 0, $n)
                $geladen += $n
                if ($gesamt -gt 0) {
                    $prozent = [int][math]::Floor(100 * $geladen / $gesamt)
                    if ($prozent -ge $gemeldet + 5) {
                        $gemeldet = $prozent
                        Info ('Lade {0} ... {1} % ({2} von {3} MB)' -f $name, $prozent, [int]($geladen / 1MB), [int]($gesamt / 1MB))
                    }
                }
            }
        } finally { $datei.Dispose(); $quelle.Dispose() }
    } finally { $client.Dispose() }
}
function PipStarte([string[]]$Argumente) {
    # pip mit Prozentanzeige: "--progress-bar raw" (ab pip 24.1) liefert Zeilen "Progress X of Y"
    $version = (& $Py -m pip --version) -replace '^pip (\d+)\.(\d+).*$', '$1.$2'
    $roh = $false
    try { $roh = ([version]$version -ge [version]'24.1') } catch {}
    if ($roh) { $Argumente = @($Argumente) + @('--progress-bar', 'raw') }
    $script:paket = 'Paket'
    $script:gemeldet = -5
    & $Py -m pip @Argumente | ForEach-Object {
        $zeile = [string]$_
        if ($zeile -match '^Progress (\d+) of (\d+)') {
            $gesamt = [double]$Matches[2]
            if ($gesamt -gt 20MB) {
                $prozent = [int][math]::Floor(100 * [double]$Matches[1] / $gesamt)
                if ($prozent -ge $script:gemeldet + 5) {
                    $script:gemeldet = $prozent
                    Info ('Lade {0} ... {1} % ({2} von {3} MB)' -f $script:paket, $prozent, [int]([double]$Matches[1] / 1MB), [int]($gesamt / 1MB))
                }
            }
        } else {
            if ($zeile -match '^\s*Downloading (\S+)') { $script:paket = ($Matches[1] -split '-')[0]; $script:gemeldet = -5 }
            Write-Host $zeile
        }
    }
    if ($LASTEXITCODE -ne 0) { throw "pip meldet Fehler $LASTEXITCODE" }
}
function ModellLaden([string]$Name) {
    # Ollama-Modell über die Schnittstelle laden – mit Prozentanzeige der großen Teile
    Add-Type -AssemblyName System.Net.Http
    $client = New-Object System.Net.Http.HttpClient
    $client.Timeout = [System.Threading.Timeout]::InfiniteTimeSpan
    try {
        $anfrage = New-Object System.Net.Http.HttpRequestMessage([System.Net.Http.HttpMethod]::Post, 'http://127.0.0.1:11500/api/pull')
        $anfrage.Content = New-Object System.Net.Http.StringContent(('{"name":"' + $Name + '","stream":true}'), [System.Text.Encoding]::UTF8, 'application/json')
        $antwort = $client.SendAsync($anfrage, [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
        $null = $antwort.EnsureSuccessStatusCode()
        $leser = New-Object System.IO.StreamReader($antwort.Content.ReadAsStreamAsync().GetAwaiter().GetResult())
        $teil = ''
        $gemeldet = -5
        $fertig = $false
        while ($null -ne ($zeile = $leser.ReadLine())) {
            if (-not $zeile.Trim()) { continue }
            $info = $zeile | ConvertFrom-Json
            if ($info.error) { throw ('Ollama: ' + $info.error) }
            if ($info.status -eq 'success') { $fertig = $true }
            if ($info.total -gt 50MB -and $null -ne $info.completed) {
                if ($info.digest -ne $teil) { $teil = $info.digest; $gemeldet = -5 }
                $prozent = [int][math]::Floor(100 * [double]$info.completed / [double]$info.total)
                if ($prozent -ge $gemeldet + 5) {
                    $gemeldet = $prozent
                    Info ('Lade {0} ... {1} % ({2} von {3} MB)' -f $Name, $prozent, [int]($info.completed / 1MB), [int]($info.total / 1MB))
                }
            }
        }
        if (-not $fertig) { throw "Modell $Name wurde nicht vollständig geladen." }
    } finally { $client.Dispose() }
}
function Entpacken([string]$Zip, [string]$Ziel) {
    if (Test-Path $Ziel) { Remove-Item $Ziel -Recurse -Force }
    Expand-Archive -Path $Zip -DestinationPath $Ziel -Force
}
function Starte([string]$Programm, [string[]]$Argumente) {
    & $Programm @Argumente
    if ($LASTEXITCODE -ne 0) { throw ((Split-Path $Programm -Leaf) + " meldet Fehler $LASTEXITCODE") }
}

# ------------------------------------------------------------------ Willkommens- und Fertig-Fenster
$TeamLogo = Join-Path $PSScriptRoot 'team-logo.jpg'
$Team = 'Entwickelt von Team Roland und Kati'

function Zeige-Fenster([string]$Titel, [string]$Text, [string]$Ja, [string]$Nein) {
    # Gibt $true zurück, wenn der erste Knopf gewählt wurde. Ohne Fenster-Unterstützung: einfach weiter.
    if ($OhneFenster) { return $true }
    try {
        Add-Type -AssemblyName System.Windows.Forms, System.Drawing
        [System.Windows.Forms.Application]::EnableVisualStyles()
        $dunkel = [System.Drawing.Color]::FromArgb(5, 8, 16)
        $blau = [System.Drawing.Color]::FromArgb(63, 169, 255)
        $orange = [System.Drawing.Color]::FromArgb(255, 106, 42)
        $form = New-Object System.Windows.Forms.Form
        $form.Text = 'KI-Assistent – Installation'
        $form.ClientSize = New-Object System.Drawing.Size(560, 600)
        $form.StartPosition = 'CenterScreen'
        $form.FormBorderStyle = 'FixedDialog'
        $form.MaximizeBox = $false
        $form.MinimizeBox = $false
        $form.BackColor = $dunkel
        $form.TopMost = $true

        if (Test-Path $TeamLogo) {
            $bild = New-Object System.Windows.Forms.PictureBox
            $bild.Image = [System.Drawing.Image]::FromFile($TeamLogo)
            $bild.SizeMode = 'Zoom'
            $bild.Size = New-Object System.Drawing.Size(280, 280)
            $bild.Location = New-Object System.Drawing.Point(140, 16)
            $form.Controls.Add($bild)
        }
        $kopf = New-Object System.Windows.Forms.Label
        $kopf.Text = $Titel
        $kopf.Font = New-Object System.Drawing.Font('Segoe UI', 18, [System.Drawing.FontStyle]::Bold)
        $kopf.ForeColor = $blau
        $kopf.TextAlign = 'MiddleCenter'
        $kopf.Size = New-Object System.Drawing.Size(540, 40)
        $kopf.Location = New-Object System.Drawing.Point(10, 304)
        $form.Controls.Add($kopf)

        $inhalt = New-Object System.Windows.Forms.Label
        $inhalt.Text = $Text
        $inhalt.Font = New-Object System.Drawing.Font('Segoe UI', 10)
        $inhalt.ForeColor = [System.Drawing.Color]::FromArgb(220, 228, 240)
        $inhalt.TextAlign = 'TopCenter'
        $inhalt.Size = New-Object System.Drawing.Size(500, 120)
        $inhalt.Location = New-Object System.Drawing.Point(30, 350)
        $form.Controls.Add($inhalt)

        $marke = New-Object System.Windows.Forms.Label
        $marke.Text = $Team
        $marke.Font = New-Object System.Drawing.Font('Segoe UI', 10, [System.Drawing.FontStyle]::Italic)
        $marke.ForeColor = $orange
        $marke.TextAlign = 'MiddleCenter'
        $marke.Size = New-Object System.Drawing.Size(540, 24)
        $marke.Location = New-Object System.Drawing.Point(10, 478)
        $form.Controls.Add($marke)

        $los = New-Object System.Windows.Forms.Button
        $los.Text = $Ja
        $los.Font = New-Object System.Drawing.Font('Segoe UI', 10, [System.Drawing.FontStyle]::Bold)
        $los.Size = New-Object System.Drawing.Size(220, 40)
        $los.FlatStyle = 'Flat'
        $los.FlatAppearance.BorderColor = $blau
        $los.BackColor = [System.Drawing.Color]::FromArgb(14, 40, 70)
        $los.ForeColor = [System.Drawing.Color]::White
        $los.DialogResult = [System.Windows.Forms.DialogResult]::OK
        $form.Controls.Add($los)
        $form.AcceptButton = $los
        if ($Nein) {
            $los.Location = New-Object System.Drawing.Point(60, 530)
            $stop = New-Object System.Windows.Forms.Button
            $stop.Text = $Nein
            $stop.Font = New-Object System.Drawing.Font('Segoe UI', 10)
            $stop.Size = New-Object System.Drawing.Size(220, 40)
            $stop.Location = New-Object System.Drawing.Point(290, 530)
            $stop.FlatStyle = 'Flat'
            $stop.FlatAppearance.BorderColor = [System.Drawing.Color]::FromArgb(90, 100, 120)
            $stop.ForeColor = [System.Drawing.Color]::FromArgb(200, 208, 220)
            $stop.DialogResult = [System.Windows.Forms.DialogResult]::Cancel
            $form.Controls.Add($stop)
            $form.CancelButton = $stop
        } else {
            $los.Location = New-Object System.Drawing.Point(170, 530)
        }
        $form.Add_Shown({ $form.Activate() })
        $antwort = $form.ShowDialog()
        $form.Dispose()
        return ($antwort -eq [System.Windows.Forms.DialogResult]::OK)
    }
    catch {
        return $true
    }
}

Write-Host ''
Write-Host "  $Team" -ForegroundColor DarkYellow
$willkommen = "Schön, dass Sie da sind!`n`nGleich wird Ihr persönlicher KI-Assistent eingerichtet: Programm, Oberfläche, " +
              "Denkmodell, Spracherkennung und Stimmen. Das dauert je nach Internet 15 bis 60 Minuten. " +
              "Alles landet in diesem Ordner – nichts wird systemweit verstellt."
if (-not (Zeige-Fenster 'Willkommen!' $willkommen 'Installation starten' 'Abbrechen')) {
    Write-Host ''
    Write-Host '  Installation abgebrochen. Sie können "Installieren.bat" jederzeit erneut starten.' -ForegroundColor Yellow
    Stop-Transcript | Out-Null
    exit 2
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
    PipStarte @('install', '--no-warn-script-location', 'torch==2.8.0', 'torchaudio==2.8.0', '--index-url', $index)
    $requirements = Join-Path $Hud 'requirements-lock.txt'
    if (-not $gpu) {
        $cpu = Join-Path $Temp 'requirements-cpu.txt'
        [IO.File]::WriteAllLines($cpu, [string[]](Get-Content $requirements | Where-Object { $_ -notmatch '^nvidia-' }))
        $requirements = $cpu
    }
    try { PipStarte @('install', '--no-warn-script-location', '-r', $requirements) }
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
    $ollamaFehlt = -not (Test-Path -LiteralPath $ollama)
    $ollamaZuAlt = $false
    if (-not $ollamaFehlt -and $vram -lt 22000 -and -not $OhneDenkmodell) {
        # Qwen3-VL benötigt mindestens Ollama 0.12.7.
        $ausgabe = & {
            $ErrorActionPreference = 'Continue'
            & $ollama --version 2>&1 | Out-String
        }
        $version = [regex]::Match($ausgabe, '(?i)client version is (\d+\.\d+\.\d+)')
        if (-not $version.Success) {
            $version = [regex]::Match($ausgabe, '(?i)ollama version(?: is)?\s+v?(\d+\.\d+\.\d+)')
        }
        $ollamaZuAlt = $version.Success -and [version]$version.Groups[1].Value -lt [version]'0.12.7'
    }
    if ($ollamaFehlt -or $ollamaZuAlt) {
        $zip = Join-Path $Temp 'ollama.zip'
        Laden 'https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip' $zip
        Expand-Archive -Path $zip -DestinationPath $ollamaDir -Force
    }
    # Modelle passend zum Grafikspeicher auswählen.
    if ($vram -ge 22000) {
        $models = [ordered]@{
            chat = @{ name = 'qwen2.5:32b'; reserveGiB = 20 }; coder = @{ name = 'qwen2.5-coder:32b'; reserveGiB = 21 }
            vision = @{ name = 'qwen2.5vl:7b'; reserveGiB = 7 }; embeddings = @{ name = 'nomic-embed-text'; reserveGiB = 0.5 } }
    } else {
        $models = [ordered]@{
            chat = @{ name = 'qwen2.5:7b'; reserveGiB = 5 }; coder = @{ name = 'qwen2.5-coder:7b'; reserveGiB = 5 }
            vision = @{ name = 'qwen3-vl:2b'; reserveGiB = 4 }; embeddings = @{ name = 'nomic-embed-text'; reserveGiB = 0.5 } }
    }
    if (-not $OhneDenkmodell) {
        # Eigener Ollama-Dienst auf einem freien Anschluss, damit die Modelle sicher in diesem Ordner landen.
        $env:OLLAMA_MODELS = Join-Path $Root 'OllamaModels'
        $env:OLLAMA_HOST = '127.0.0.1:11500'
        $env:OLLAMA_NO_CLOUD = '1'
        $service = Start-Process $ollama -ArgumentList 'serve' -WindowStyle Hidden -PassThru
        # warten, bis der Dienst antwortet (höchstens 60 Sekunden)
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Seconds 2
            try { $null = Invoke-RestMethod 'http://127.0.0.1:11500/api/version' -TimeoutSec 2; break } catch {}
        }
        try {
            foreach ($entry in $models.GetEnumerator()) {
                Info ("Lade " + $entry.Value.name + ' ...')
                try { ModellLaden $entry.Value.name }
                catch {
                    # Ausweg: wie bisher über das Ollama-Programm laden
                    Info ('Zweiter Versuch für ' + $entry.Value.name + ' ...')
                    Starte $ollama @('pull', $entry.Value.name)
                }
            }
        } finally { Stop-Process -Id $service.Id -Force -ErrorAction SilentlyContinue }
    }
    [IO.File]::WriteAllText((Join-Path $Hud 'ollama_models.json'), ($models | ConvertTo-Json -Depth 3))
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
    $fertigText = "Alles ist eingerichtet.`n`nBeim ersten Start geben Sie Ihrem Assistenten einen Namen, " +
                  "wählen Logo, Farbe, Hintergrund, Sprachen und Stimme. Viel Spaß!"
    # Im grafischen Installer (-OhneFenster) startet nur der Knopf dort den Assistenten – hier nichts automatisch starten.
    if (-not $OhneFenster -and (Zeige-Fenster 'Installation abgeschlossen' $fertigText 'Assistent jetzt starten' 'Schließen')) {
        $exe = Join-Path $Root 'KI-Assistent.exe'
        if (Test-Path $exe) { Start-Process -FilePath $exe -WorkingDirectory $Root }
    }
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
