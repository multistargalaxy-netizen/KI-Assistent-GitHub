# Solaris II – Installation aus dem GitHub-Quellcode.
# Lädt alles Nötige in den eigenen Ordner (nichts wird systemweit installiert, außer ggf. WebView2).
# Kann jederzeit erneut gestartet werden: fertige Schritte werden übersprungen, Fehlendes wird ergänzt.
param(
    [switch]$NurCPU,          # kleineres Denkmodell und Spracherkennung auf dem Prozessor
    [switch]$OhneDenkmodell,  # das große Ollama-Sprachmodell nicht laden
    [switch]$OhneFenster,     # ohne Willkommens- und Fertig-Fenster (nur Konsole)
    [switch]$Lokal,           # lokales Denkmodell einrichten (rund 30 GB, starke Grafikkarte empfohlen)
    [switch]$Cloud            # schlanker Cloud-Modus: kein lokales Denkmodell, KI über kostenlosen API-Schlüssel
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Root = Split-Path -Parent $PSScriptRoot
$Hud = Join-Path $Root 'jarvis_hud'
$Temp = Join-Path $Root '.runtime\installer'
$Py = Join-Path $Hud 'Python\python.exe'
$Steps = 10

# KI-Modus: Cloud (schlank, kostenloser API-Schlüssel) oder lokales Modell
$ModusDatei = Join-Path $Hud '.runtime\ki-modus.json'
$KiModus = $null
if ($Lokal) { $KiModus = 'lokal' } elseif ($Cloud) { $KiModus = 'cloud' }
elseif (Test-Path -LiteralPath $ModusDatei) {
    try { $KiModus = (Get-Content -LiteralPath $ModusDatei -Raw -Encoding UTF8 | ConvertFrom-Json).modus } catch { $KiModus = $null }
}
if ($KiModus -ne 'lokal' -and $KiModus -ne 'cloud') {
    # Bestehende Installationen mit lokalem Modell bleiben lokal, neue starten schlank über die Cloud.
    $KiModus = if (Test-Path -LiteralPath (Join-Path $Root 'Ollama\program\ollama.exe')) { 'lokal' } else { 'cloud' }
}
$CloudModus = $KiModus -eq 'cloud'

# Sparmodus: schwache PCs erkennen (gleiche Schwelle wie backend/leistung.py) – kleinere Spracherkennung
$Spar = $false
try {
    $ramGb = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB
    $Spar = ($ramGb -lt 7) -or ([Environment]::ProcessorCount -le 4)
} catch { $Spar = $false }
# Windows auf ARM (z. B. Snapdragon): Programme laufen per x64-Emulation – Sparmodus und Cloud-KI empfohlen
$ArmPc = $false
try { $ArmPc = @(Get-CimInstance Win32_Processor | Where-Object { $_.Architecture -eq 12 }).Count -gt 0 } catch { $ArmPc = $false }
if ($ArmPc) { $Spar = $true }
if (Test-Path -LiteralPath $ModusDatei) {
    try {
        $sparWahl = (Get-Content -LiteralPath $ModusDatei -Raw -Encoding UTF8 | ConvertFrom-Json).sparmodus
        if ($sparWahl -eq 'an') { $Spar = $true } elseif ($sparWahl -eq 'aus') { $Spar = $false }
    } catch { }
}
function StarterAnlegen {
    # Schlanke Installation: ohne eigene EXE eine Startdatei in den Ordner legen
    $vorhanden = @('KI-Assistent.exe', 'Talos.exe', 'Solaris II starten.bat') | Where-Object { Test-Path -LiteralPath (Join-Path $Root $_) }
    if ($vorhanden) { return }
    $text = "@echo off`r`nsetlocal`r`ncd /d `"%~dp0`"`r`n" +
            "if not exist `"jarvis_hud\Python\pythonw.exe`" (`r`n  echo Solaris II ist noch nicht installiert. Bitte zuerst `"Installieren.bat`" starten.`r`n  pause`r`n  exit /b 1`r`n)`r`n" +
            "start `"`" `"%~dp0jarvis_hud\Python\pythonw.exe`" -B `"%~dp0run_jarvis.py`" %*`r`n"
    [System.IO.File]::WriteAllText((Join-Path $Root 'Solaris II starten.bat'), $text, (New-Object System.Text.UTF8Encoding($false)))
}

function KiModusSpeichern([string]$Modus) {
    $voll = $false
    if (Test-Path -LiteralPath $ModusDatei) {
        try { $voll = (Get-Content -LiteralPath $ModusDatei -Raw -Encoding UTF8 | ConvertFrom-Json).cloud_voll -eq $true } catch { $voll = $false }
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $ModusDatei) | Out-Null
    $spar = 'auto'
    if (Test-Path -LiteralPath $ModusDatei) {
        try { $wahl = (Get-Content -LiteralPath $ModusDatei -Raw -Encoding UTF8 | ConvertFrom-Json).sparmodus; if ($wahl -eq 'an' -or $wahl -eq 'aus') { $spar = $wahl } } catch { }
    }
    [IO.File]::WriteAllText($ModusDatei, (@{ modus = $Modus; cloud_voll = $voll; sparmodus = $spar } | ConvertTo-Json))
}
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
        $anfrage = New-Object System.Net.Http.HttpRequestMessage([System.Net.Http.HttpMethod]::Post, "http://$($env:OLLAMA_HOST)/api/pull")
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

function LeichteModelle([bool]$Cpu) {
    return [ordered]@{
        chat = @{ name = 'qwen2.5:1.5b'; reserveGiB = 2; cpu_only = $Cpu }
        coder = @{ name = 'qwen2.5-coder:1.5b'; reserveGiB = 2 }
        vision = @{ name = 'qwen3-vl:2b'; reserveGiB = 4 }
        embeddings = @{ name = 'nomic-embed-text'; reserveGiB = 0.5 }
    }
}

function ModellkonfigurationSpeichern($Auswahl) {
    $konfiguration = Join-Path $Hud 'ollama_models.json'
    $zwischen = $konfiguration + '.installer-tmp'
    [IO.File]::WriteAllText($zwischen, ($Auswahl | ConvertTo-Json -Depth 3))
    if ([IO.File]::Exists($konfiguration)) {
        [IO.File]::Replace($zwischen, $konfiguration, [NullString]::Value)
    } else {
        [IO.File]::Move($zwischen, $konfiguration)
    }
}

function DenkmodelleEinrichten([string]$OllamaExe, $Auswahl, [bool]$Cpu) {
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
    try {
        $listener.Start()
        $port = $listener.LocalEndpoint.Port
    } finally { $listener.Stop() }
    $env:OLLAMA_HOST = "127.0.0.1:$port"
    if ($Cpu) {
        $env:CUDA_VISIBLE_DEVICES = '-1'
        $env:HIP_VISIBLE_DEVICES = '-1'
        $env:ROCR_VISIBLE_DEVICES = '-1'
        $env:GGML_VK_VISIBLE_DEVICES = '-1'
    }
    $service = Start-Process $OllamaExe -ArgumentList 'serve' -WindowStyle Hidden -PassThru
    try {
        $bereit = $false
        for ($i = 0; $i -lt 30 -and -not $service.HasExited; $i++) {
            try {
                $null = Invoke-RestMethod "http://$($env:OLLAMA_HOST)/api/version" -TimeoutSec 2
                $bereit = $true
                break
            } catch { Start-Sleep -Seconds 2 }
        }
        # Startet der Dienst nicht (z. B. Grafiktreiber), greift derselbe Rückfall auf den Prozessor wie bei einem stummen Modell.
        if (-not $bereit -or $service.HasExited) { throw [System.InvalidOperationException]::new('Der lokale Ollama-Dienst konnte nicht starten.') }

        foreach ($entry in $Auswahl.GetEnumerator()) {
            Info ("Lade " + $entry.Value.name + ' ...')
            try { ModellLaden $entry.Value.name }
            catch {
                Info ('Zweiter Versuch für ' + $entry.Value.name + ' ...')
                Starte $OllamaExe @('pull', $entry.Value.name)
            }
        }

        Info 'Prüfe, ob das Denkmodell antwortet ...'
        $options = @{ num_predict = 4; num_ctx = 2048 }
        if ($Cpu) { $options['num_gpu'] = 0 }
        $probe = @{ model = $Auswahl.chat.name; prompt = 'OK'; stream = $false; options = $options } | ConvertTo-Json -Depth 3
        try {
            $reply = Invoke-RestMethod "http://$($env:OLLAMA_HOST)/api/generate" -Method Post -ContentType 'application/json' -Body $probe -TimeoutSec 180
            if (-not $reply.done -or -not $reply.eval_count) { throw 'Das Modell hat keinen Antworttext erzeugt.' }
        } catch {
            throw [System.InvalidOperationException]::new('Ollama konnte das Denkmodell nicht ausführen.', $_.Exception)
        }
    } finally {
        if (-not $service.HasExited) { Stop-Process -InputObject $service -Force -ErrorAction SilentlyContinue }
        $service.Dispose()
    }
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
        $form.Text = 'Solaris II – Installation'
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
$willkommen = "Schön, dass Sie da sind!`n`nGleich wird Solaris II eingerichtet: Programm, Oberfläche, " +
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
    Write-Host '  Solaris II wird eingerichtet. Das dauert beim ersten Mal 15 bis 60 Minuten,' -ForegroundColor White
    Write-Host '  je nach Internet (insgesamt mehrere Gigabyte). Alles landet in diesem Ordner.' -ForegroundColor White

    # Freier Platz auf dem Installationslaufwerk
    $drive = Get-PSDrive -Name (Split-Path -Qualifier $Root).TrimEnd(':')
    $freeGb = [math]::Round($drive.Free / 1GB, 1)
    Write-Host "  Freier Platz auf $($drive.Name): $freeGb GB" -ForegroundColor White
    $mindestGb = if ($CloudModus) { 8 } else { 25 }
    if ($CloudModus) { Write-Host '  KI-Modus: schlank über Cloud (kostenloser API-Schlüssel, kein großes Denkmodell)' -ForegroundColor White }
    else { Write-Host '  KI-Modus: lokales Denkmodell (Offline-Modus)' -ForegroundColor White }
    if ($freeGb -lt $mindestGb) {
        throw "Zu wenig Platz auf Laufwerk $($drive.Name): ($freeGb GB frei, mindestens $mindestGb GB nötig). Bitte Platz schaffen oder auf ein anderes Laufwerk kopieren."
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
    $cpuOnly = [bool]($NurCPU -or ($gpu -and $vram -lt 4096))
    $cuda = [bool]($gpu -and -not $cpuOnly)
    if ($cuda) { Fertig "NVIDIA $gpu mit $([math]::Round($vram / 1024)) GB - schnelle Version mit Grafikkarte" }
    elseif ($gpu) { Fertig "NVIDIA $gpu mit $([math]::Round($vram / 1024)) GB - leichtes Modell im Prozessorbetrieb" }
    elseif ($NurCPU) { Fertig 'Prozessorbetrieb wurde ausgewählt' }
    else { Fertig 'Keine NVIDIA-Grafikkarte gefunden - leichte Modellauswahl und Spracherkennung auf dem Prozessor' }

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
    # Im Cloud-Modus nur die kleine Prozessor-Version von PyTorch (für die Personen-Erkennung) – spart Gigabytes.
    $torchCuda = [bool]($cuda -and -not $CloudModus)
    if ($torchCuda) { $index = 'https://download.pytorch.org/whl/cu128' } else { $index = 'https://download.pytorch.org/whl/cpu' }
    PipStarte @('install', '--no-warn-script-location', 'torch==2.8.0', 'torchaudio==2.8.0', '--index-url', $index)
    $requirements = Join-Path $Hud 'requirements-lock.txt'
    if (-not $torchCuda) {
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
    $ollamaProblem = $null
    if ($CloudModus) {
        # Kein lokales Denkmodell: Antworten kommen über den kostenlosen API-Schlüssel (Einrichtung beim ersten Start).
        $models = LeichteModelle $true
        Fertig 'Cloud-Modus: kein lokales Denkmodell nötig (spart rund 25 GB)'
    } else {
    $ollamaDir = Join-Path $Root 'Ollama\program'
    $ollama = Join-Path $ollamaDir 'ollama.exe'
    $ollamaFehlt = -not (Test-Path -LiteralPath $ollama)
    $ollamaZuAlt = $false
    if (-not $ollamaFehlt -and -not $OhneDenkmodell) {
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
    if (-not $cuda) {
        $models = LeichteModelle $cpuOnly
    } elseif ($vram -ge 22000) {
        $models = [ordered]@{
            chat = @{ name = 'qwen2.5:32b'; reserveGiB = 20 }; coder = @{ name = 'qwen2.5-coder:32b'; reserveGiB = 21 }
            vision = @{ name = 'qwen2.5vl:7b'; reserveGiB = 7 }; embeddings = @{ name = 'nomic-embed-text'; reserveGiB = 0.5 } }
    } else {
        $models = [ordered]@{
            chat = @{ name = 'qwen2.5:7b'; reserveGiB = 5 }; coder = @{ name = 'qwen2.5-coder:7b'; reserveGiB = 5 }
            vision = @{ name = 'qwen3-vl:2b'; reserveGiB = 4 }; embeddings = @{ name = 'nomic-embed-text'; reserveGiB = 0.5 } }
    }
    $ollamaProblem = $null
    if (-not $OhneDenkmodell) {
        $env:OLLAMA_MODELS = Join-Path $Root 'OllamaModels'
        $env:OLLAMA_NO_CLOUD = '1'
        try { DenkmodelleEinrichten $ollama $models $cpuOnly }
        catch [System.InvalidOperationException] {
            if (-not $cpuOnly) {
                Info 'Das Denkmodell konnte nicht antworten. Solaris wechselt auf ein kleineres Modell im Prozessorbetrieb.'
                $cpuOnly = $true
                $models = LeichteModelle $true
                try { DenkmodelleEinrichten $ollama $models $cpuOnly }
                catch [System.InvalidOperationException] { $ollamaProblem = $_.Exception.Message }
            } else {
                $ollamaProblem = $_.Exception.Message
            }
        }
    }
    if ($ollamaProblem) { Info 'Denkmodell konnte noch nicht starten. Die übrige Einrichtung läuft weiter.' }
    else {
        ModellkonfigurationSpeichern $models
        Fertig 'Ollama bereit'
    }
    }

    # ------------------------------------------------------------------ 10. Stimmen und Spracherkennung
    $current = 10; Schritt 10 'Spracherkennung und Stimmen'
    $env:JARVIS_VOICE_MODELS = Join-Path $Root 'voice_models'
    Push-Location (Join-Path $Hud 'backend')
    try {
        $assets = @('-m', 'voice.setup_assets', '--extras')
        if ($CloudModus) { $assets += @('--ohne-xtts', '--gedaechtnis') }
        if ($Spar) { $assets += '--klein'; Info 'Sparmodus: schwacher PC erkannt - kleine, schnelle Spracherkennung' }
        Starte $Py $assets
        Info 'Prüfe die Spracherkennung mit einem Testsignal ...'
        $sprachModus = if ($cpuOnly -or $CloudModus) { 'cpu' } else { 'auto' }
        $probe = & $Py -B -m voice.setup_assets --check-asr $sprachModus
        if ($LASTEXITCODE -ne 0 -or -not ($probe -match '^ASR_DEVICE=(cpu|cuda)$')) {
            throw 'Die Spracherkennung konnte im Einrichtungstest nicht gestartet werden.'
        }
        $models.chat['asr_cpu_only'] = [bool]($probe -contains 'ASR_DEVICE=cpu')
        $anzeige = if ($models.chat.asr_cpu_only) { 'Prozessor' } else { 'Grafikkarte' }
        Fertig "Spracherkennung geprüft ($anzeige)"
        # Begrüßungsansagen der Einrichtung mit den geladenen Stimmen neu sprechen (ohne festen Assistenten-Namen)
        Starte $Py @('-m', 'voice.setup_narration', '--onboarding')
    } finally { Pop-Location }
    $spoken = Join-Path $Hud 'frontend\public\assets\onboarding'
    $built = Join-Path $Hud 'frontend\dist\assets\onboarding'
    if ((Test-Path $spoken) -and (Test-Path $built)) { Copy-Item (Join-Path $spoken '*') $built -Force }
    Fertig 'Stimmen bereit'
    if ($ollamaProblem) {
        throw 'Die Spracherkennung ist bereit. Das Denkmodell konnte auch im Prozessorbetrieb nicht starten. Schließen Sie andere Programme und starten Sie den Installer erneut.'
    }
    ModellkonfigurationSpeichern $models
    KiModusSpeichern $KiModus
    StarterAnlegen

    Write-Host ''
    Write-Host '  Installation abgeschlossen. Jetzt "Solaris II starten.bat" (oder KI-Assistent.exe) starten.' -ForegroundColor Green
    Write-Host '  Beim ersten Start wählen Sie Namen, Logo, Farbe und Hintergrund Ihres Assistenten.' -ForegroundColor Green
    Stop-Transcript | Out-Null
    $fertigText = "Alles ist eingerichtet.`n`nBeim ersten Start geben Sie Ihrem Assistenten einen Namen, " +
                  "wählen Logo, Farbe, Hintergrund, Sprachen und Stimme. Viel Spaß!"
    if ($CloudModus) { $fertigText += "`n`nDanach richten Sie in 2 Minuten einen kostenlosen KI-Schlüssel ein (Groq oder Google Gemini)." }
    # Im grafischen Installer (-OhneFenster) startet nur der Knopf dort den Assistenten – hier nichts automatisch starten.
    if (-not $OhneFenster -and (Zeige-Fenster 'Installation abgeschlossen' $fertigText 'Assistent jetzt starten' 'Schließen')) {
        foreach ($name in 'KI-Assistent.exe', 'Talos.exe', 'Solaris II starten.bat') {
            $exe = Join-Path $Root $name
            if (Test-Path -LiteralPath $exe) { Start-Process -FilePath $exe -WorkingDirectory $Root; break }
        }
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
