# KI-Assistent – grafischer Installer: Willkommen, Fortschritt und Abschluss in einem Fenster.
# Die eigentliche Arbeit macht installieren.ps1 (unsichtbar im Hintergrund); dieses Fenster liest
# dessen Protokoll mit und zeigt den Fortschritt an.
param(
    [switch]$NurCPU,
    [switch]$OhneDenkmodell
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Log = Join-Path $Root 'installieren.log'
$Worker = Join-Path $PSScriptRoot 'installieren.ps1'
$TeamLogo = Join-Path $PSScriptRoot 'team-logo.jpg'

function Notfall-Konsole {
    # Ausweg: Installation im normalen Textfenster (wie früher)
    Start-Process -FilePath 'cmd.exe' -ArgumentList ('/c ""' + (Join-Path $Root 'Installieren.bat') + '" -Konsole"') -WorkingDirectory $Root
}
try {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
} catch {
    Notfall-Konsole   # ohne Fenster-Unterstützung direkt im Textfenster
    exit 0
}
[System.Windows.Forms.Application]::EnableVisualStyles()
$FehlerDatei = Join-Path $Root 'installer-fehler.txt'
function Merke-Fehler($Fehler) {
    try { Add-Content -Encoding UTF8 -Path $FehlerDatei -Value ((Get-Date).ToString('s') + '  ' + ($Fehler | Out-String)) } catch {}
}
[System.Windows.Forms.Application]::SetUnhandledExceptionMode([System.Windows.Forms.UnhandledExceptionMode]::CatchException)
[System.Windows.Forms.Application]::add_ThreadException({ param($quelle, $e) Merke-Fehler $e.Exception })

$Schritte = @(
    'Grafikkarte erkennen',
    'Python bereitstellen',
    'Programmpakete installieren',
    'Node für die Oberfläche',
    'Oberfläche bauen',
    'Git für Sicherungen',
    'Browser für Web-Recherche',
    'Anzeige-Laufzeit (WebView2)',
    'Ollama und Denkmodell',
    'Spracherkennung und Stimmen'
)

# ------------------------------------------------------------------ Farben und Schriften
$Dunkel = [System.Drawing.Color]::FromArgb(5, 8, 16)
$Feld = [System.Drawing.Color]::FromArgb(12, 18, 32)
$Blau = [System.Drawing.Color]::FromArgb(63, 169, 255)
$Orange = [System.Drawing.Color]::FromArgb(255, 106, 42)
$Gruen = [System.Drawing.Color]::FromArgb(80, 220, 140)
$Rot = [System.Drawing.Color]::FromArgb(255, 90, 90)
$Hell = [System.Drawing.Color]::FromArgb(220, 228, 240)
$Grau = [System.Drawing.Color]::FromArgb(110, 120, 140)
function Schrift([float]$Groesse, [string]$Stil = 'Regular') {
    New-Object System.Drawing.Font('Segoe UI', $Groesse, [System.Drawing.FontStyle]$Stil)
}
function Text([string]$Inhalt, [int]$X, [int]$Y, [int]$B, [int]$H, $Farbe, $Font, [string]$Ausrichtung = 'MiddleCenter') {
    $label = New-Object System.Windows.Forms.Label
    $label.Text = $Inhalt
    $label.Location = New-Object System.Drawing.Point($X, $Y)
    $label.Size = New-Object System.Drawing.Size($B, $H)
    $label.ForeColor = $Farbe
    $label.Font = $Font
    $label.TextAlign = $Ausrichtung
    $label.BackColor = [System.Drawing.Color]::Transparent
    $Form.Controls.Add($label)
    $label
}
function Knopf([string]$Inhalt, [int]$X, [bool]$Haupt) {
    $button = New-Object System.Windows.Forms.Button
    $button.Text = $Inhalt
    $button.Size = New-Object System.Drawing.Size(240, 42)
    $button.Location = New-Object System.Drawing.Point($X, 708)
    $button.FlatStyle = 'Flat'
    $button.Cursor = [System.Windows.Forms.Cursors]::Hand
    if ($Haupt) {
        $button.Font = Schrift 10 'Bold'
        $button.BackColor = [System.Drawing.Color]::FromArgb(14, 40, 70)
        $button.ForeColor = [System.Drawing.Color]::White
        $button.FlatAppearance.BorderColor = $Blau
    } else {
        $button.Font = Schrift 10
        $button.BackColor = $Dunkel
        $button.ForeColor = [System.Drawing.Color]::FromArgb(200, 208, 220)
        $button.FlatAppearance.BorderColor = [System.Drawing.Color]::FromArgb(90, 100, 120)
    }
    $Form.Controls.Add($button)
    $button
}

# ------------------------------------------------------------------ Fenster
$Form = New-Object System.Windows.Forms.Form
$Form.Text = 'KI-Assistent – Installation'
$Form.ClientSize = New-Object System.Drawing.Size(640, 800)
$Form.StartPosition = 'CenterScreen'
$Form.FormBorderStyle = 'FixedDialog'
$Form.MaximizeBox = $false
$Form.BackColor = $Dunkel
$exeIcon = Join-Path $Root 'jarvis_hud\desktop\JARVIS.ico'
if (Test-Path $exeIcon) { try { $Form.Icon = New-Object System.Drawing.Icon($exeIcon) } catch {} }

$Bild = New-Object System.Windows.Forms.PictureBox
$Bild.SizeMode = 'Zoom'
$Bild.BackColor = $Dunkel
$Form.Controls.Add($Bild)
if (Test-Path $TeamLogo) { $Bild.Image = [System.Drawing.Image]::FromFile($TeamLogo) }
function Logo([int]$Groesse) {
    $Bild.Size = New-Object System.Drawing.Size($Groesse, $Groesse)
    $Bild.Location = New-Object System.Drawing.Point([int]((640 - $Groesse) / 2), 16)
}

$Titel = Text '' 10 0 620 44 $Blau (Schrift 20 'Bold')
$Untertitel = Text '' 30 0 580 120 $Hell (Schrift 10.5) 'TopCenter'
$Team = Text 'Entwickelt von Team Roland und Kati' 10 664 620 26 $Orange (Schrift 10.5 'Italic')

# Fortschritt
$Balken = New-Object System.Windows.Forms.ProgressBar
$Balken.Location = New-Object System.Drawing.Point(60, 0)
$Balken.Size = New-Object System.Drawing.Size(520, 14)
$Balken.Maximum = 1000
$Balken.Style = 'Continuous'
$Form.Controls.Add($Balken)
$Prozent = Text '' 380 0 200 20 $Grau (Schrift 9) 'MiddleRight'
$Zeit = Text '' 60 0 300 20 $Grau (Schrift 9) 'MiddleLeft'

$Zeilen = @()
for ($i = 0; $i -lt $Schritte.Count; $i++) {
    $Zeilen += Text ('○   ' + $Schritte[$i]) 150 0 380 24 $Grau (Schrift 10.5) 'MiddleLeft'
}
$Detail = Text '' 40 0 560 40 $Grau (Schrift 9) 'TopCenter'
$Protokoll = New-Object System.Windows.Forms.LinkLabel
$Protokoll.Text = 'Protokoll öffnen'
$Protokoll.Font = Schrift 9
$Protokoll.LinkColor = $Blau
$Protokoll.ActiveLinkColor = $Orange
$Protokoll.TextAlign = 'MiddleCenter'
$Protokoll.Size = New-Object System.Drawing.Size(200, 20)
$Protokoll.Location = New-Object System.Drawing.Point(220, 636)
$Protokoll.Visible = $false
$Protokoll.Add_LinkClicked({ if (Test-Path $Log) { Start-Process notepad.exe -ArgumentList "`"$Log`"" } })
$Form.Controls.Add($Protokoll)

$KnopfLinks = Knopf '' 70 $true
$KnopfRechts = Knopf '' 330 $false

$Fortschritt = @($Balken, $Prozent, $Zeit, $Detail) + $Zeilen

# ------------------------------------------------------------------ Seiten
$script:Seite = 'willkommen'
$script:Prozess = $null
$script:Start = $null
$script:LogStart = 0
$script:Aktuell = 0

function Seite-Willkommen {
    $script:Seite = 'willkommen'
    Logo 300
    $Titel.Top = 330; $Titel.Text = 'Willkommen!'; $Titel.ForeColor = $Blau
    $Untertitel.Top = 384; $Untertitel.Visible = $true
    $Untertitel.Text = "Schön, dass Sie da sind!`n`nGleich wird Ihr persönlicher KI-Assistent eingerichtet: Programm, Oberfläche, " +
        "Denkmodell, Spracherkennung und Stimmen. Das dauert je nach Internet 15 bis 60 Minuten.`n" +
        "Alles landet in diesem Ordner – nichts wird systemweit verstellt."
    foreach ($c in $Fortschritt) { $c.Visible = $false }
    $KnopfLinks.Text = 'Installation starten'; $KnopfLinks.Visible = $true
    $KnopfRechts.Text = 'Abbrechen'; $KnopfRechts.Visible = $true
}

function Seite-Fortschritt {
    $script:Seite = 'laeuft'
    $Protokoll.Visible = $false
    $Detail.Height = 40; $Detail.ForeColor = $Grau
    Logo 170
    $Titel.Top = 192; $Titel.Text = 'Installation läuft …'; $Titel.ForeColor = $Blau
    $Untertitel.Visible = $false
    $Balken.Top = 252; $Balken.Value = 0
    $Zeit.Top = 270; $Prozent.Top = 270
    for ($i = 0; $i -lt $Zeilen.Count; $i++) {
        $Zeilen[$i].Top = 302 + $i * 27
        $Zeilen[$i].Text = '○   ' + $Schritte[$i]
        $Zeilen[$i].ForeColor = $Grau
        $Zeilen[$i].Font = Schrift 10.5
    }
    $Detail.Top = 580; $Detail.Text = 'Wird vorbereitet …'
    foreach ($c in $Fortschritt) { $c.Visible = $true }
    $KnopfLinks.Visible = $false
    $KnopfRechts.Text = 'Abbrechen'; $KnopfRechts.Visible = $true
    $KnopfRechts.Left = 200
}

function Seite-Ende([bool]$Erfolg, [string]$Meldung) {
    $script:Seite = if ($Erfolg) { 'fertig' } else { 'fehler' }
    $Timer.Stop()
    $KnopfRechts.Left = 330
    if ($Erfolg) {
        $Balken.Value = 1000; $Prozent.Text = '100 %'
        for ($i = 0; $i -lt $Zeilen.Count; $i++) { $Zeilen[$i].Text = '✓   ' + $Schritte[$i]; $Zeilen[$i].ForeColor = $Gruen }
        $Titel.Text = 'Installation abgeschlossen'; $Titel.ForeColor = $Gruen
        $Detail.Text = "Beim ersten Start geben Sie Ihrem Assistenten einen Namen und wählen Logo, Farbe, Hintergrund, Sprachen und Stimme. Viel Spaß!"
        $Detail.ForeColor = $Hell
        $KnopfLinks.Text = 'Assistent jetzt starten'
        $KnopfRechts.Text = 'Schließen'
    } else {
        $Titel.Text = 'Installation unterbrochen'; $Titel.ForeColor = $Rot
        if ($script:Aktuell -ge 1) {
            $Zeilen[$script:Aktuell - 1].Text = '✗   ' + $Schritte[$script:Aktuell - 1]
            $Zeilen[$script:Aktuell - 1].ForeColor = $Rot
        }
        $Detail.Height = 56
        $Detail.Text = $Meldung + "`n»Erneut versuchen« überspringt fertige Schritte. Klappt es im Fenster nicht, " +
                       "startet »Im Textfenster ausführen« die Installation wie früher in der normalen Konsole."
        $Detail.ForeColor = $Hell
        $Protokoll.Visible = $true
        $KnopfLinks.Text = 'Erneut versuchen'
        $KnopfRechts.Text = 'Im Textfenster ausführen'
    }
    $KnopfLinks.Visible = $true
}

# ------------------------------------------------------------------ Hintergrund-Installation
function Starte-Installation {
    Seite-Fortschritt
    $script:LogStart = if (Test-Path $Log) { (Get-Item $Log).Length } else { 0 }
    $script:Aktuell = 0
    $script:Start = Get-Date
    $argumente = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', "`"$Worker`"", '-OhneFenster')
    if ($NurCPU) { $argumente += '-NurCPU' }
    if ($OhneDenkmodell) { $argumente += '-OhneDenkmodell' }
    $script:Prozess = Start-Process -FilePath 'powershell.exe' -ArgumentList $argumente -WorkingDirectory $Root -WindowStyle Hidden -PassThru
    $null = $script:Prozess.Handle   # damit der Exitcode später lesbar ist
    $Timer.Start()
}

function Lies-Protokoll {
    if (-not (Test-Path $Log)) { return '' }
    try {
        $stream = [System.IO.File]::Open($Log, 'Open', 'Read', 'ReadWrite')
        try {
            if ($stream.Length -le $script:LogStart) { return '' }
            $null = $stream.Seek($script:LogStart, 'Begin')
            $reader = New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8)
            return $reader.ReadToEnd()
        } finally { $stream.Dispose() }
    } catch { return '' }
}

$Timer = New-Object System.Windows.Forms.Timer
$Timer.Interval = 700
$Timer.Add_Tick({
    $beendet = $false
    $code = 0
    try {
        if ($script:Prozess -and $script:Prozess.HasExited) { $beendet = $true; $code = $script:Prozess.ExitCode }
    } catch { $beendet = $true; $code = 1 }
    try {
        $text = Lies-Protokoll
        $nummer = 0
        foreach ($m in [regex]::Matches($text, '\[(\d+)/10\]')) { $nummer = [int]$m.Groups[1].Value }
        if ($nummer -ne $script:Aktuell -and $nummer -ge 1) {
            $script:Aktuell = $nummer
            for ($i = 0; $i -lt $Zeilen.Count; $i++) {
                if ($i -lt $nummer - 1) { $Zeilen[$i].Text = '✓   ' + $Schritte[$i]; $Zeilen[$i].ForeColor = $Gruen; $Zeilen[$i].Font = Schrift 10.5 }
                elseif ($i -eq $nummer - 1) { $Zeilen[$i].Text = '▶   ' + $Schritte[$i]; $Zeilen[$i].ForeColor = $Blau; $Zeilen[$i].Font = Schrift 10.5 'Bold' }
            }
        }
        # Fortschritt: fertige Schritte plus Anteil am laufenden Schritt.
        # Melden Downloads einen Prozentwert ("… 45 % (120 von 260 MB)"), zeigt die Schrittzeile ihn an.
        if ($script:Aktuell -ge 1) {
            $basis = ($script:Aktuell - 1) * 100
            $abschnitt = $text.Substring([math]::Max(0, $text.LastIndexOf('[' + $script:Aktuell + '/10]')))
            $treffer = [regex]::Matches($abschnitt, '(\d{1,3}) % \(')
            $name = $Schritte[$script:Aktuell - 1]
            if ($treffer.Count -gt 0) {
                $schrittProzent = [int]$treffer[$treffer.Count - 1].Groups[1].Value
                $Zeilen[$script:Aktuell - 1].Text = '▶   ' + $name + '   ' + $schrittProzent + ' %'
                $ziel = $basis + [int]($schrittProzent * 0.95)
                if ($ziel -gt $Balken.Value) { $Balken.Value = [math]::Min(999, $ziel) }
            } else {
                $Zeilen[$script:Aktuell - 1].Text = '▶   ' + $name
                $innen = [math]::Min(90, $Balken.Value - $basis + 1)
                if ($innen -lt 0) { $innen = 0 }
                $Balken.Value = [math]::Min(999, $basis + $innen)
            }
            if ($Balken.Value -lt $basis) { $Balken.Value = $basis }
            $Prozent.Text = ('{0} %' -f [int]($Balken.Value / 10))
        }
        $dauer = (Get-Date) - $script:Start
        $Zeit.Text = 'Laufzeit ' + $dauer.ToString('mm\:ss')
        if ($dauer.TotalHours -ge 1) { $Zeit.Text = 'Laufzeit ' + $dauer.ToString('h\:mm\:ss') }

        # Letzte sinnvolle Zeile als Detail
        $logZeilen = $text -split "`r?`n" | ForEach-Object { $_.Trim() } |
            Where-Object { $_ -and $_ -notmatch '^[━\-\s]+' -and $_ -notmatch '^\*{5,}' -and $_ -notmatch '^\[\d+/10\]' -and $_ -notmatch '^(Endzeit|Ende der Windows|Start der Windows|Startzeit)' }
        if ($logZeilen) {
            $letzte = @($logZeilen)[-1]
            if ($letzte.Length -gt 140) { $letzte = $letzte.Substring(0, 137) + ' …' }
            $Detail.Text = $letzte
        }
    } catch { Merke-Fehler $_ }
    if ($beendet) {
        $script:Prozess = $null
        try {
            if ($code -eq 0) {
                Seite-Ende $true ''
            } else {
                $fehler = ([regex]::Matches($text, 'Fehler in Schritt[^\r\n]*') | Select-Object -Last 1).Value
                if (-not $fehler) { $fehler = "Die Installation wurde mit Code $code beendet." }
                Seite-Ende $false $fehler
            }
        } catch { Merke-Fehler $_; $Timer.Stop() }
    }
})

# ------------------------------------------------------------------ Knöpfe
$KnopfLinks.Add_Click({
    switch ($script:Seite) {
        'willkommen' { Starte-Installation }
        'fehler' { Starte-Installation }
        'fertig' {
            $exe = Join-Path $Root 'KI-Assistent.exe'
            if (Test-Path $exe) { Start-Process -FilePath $exe -WorkingDirectory $Root }
            $Form.Close()
        }
    }
})
$KnopfRechts.Add_Click({
    switch ($script:Seite) {
        'fehler' { Notfall-Konsole; $Form.Close() }
        default { $Form.Close() }
    }
})
$Form.Add_FormClosing({
    param($quelle, $e)
    if ($script:Seite -eq 'laeuft' -and $script:Prozess -and -not $script:Prozess.HasExited) {
        $antwort = [System.Windows.Forms.MessageBox]::Show(
            "Die Installation läuft noch.`nWirklich abbrechen? Sie können sie später mit »Installieren.bat« fortsetzen.",
            'Installation abbrechen?', 'YesNo', 'Question')
        if ($antwort -ne 'Yes') { $e.Cancel = $true; return }
        $Timer.Stop()
        & taskkill.exe /PID $script:Prozess.Id /T /F | Out-Null
    }
})

Seite-Willkommen
$Form.Add_Shown({ $Form.Activate() })
# Sicherheitshalber ausdrücklich sichtbar machen (falls Windows das Fenster versteckt starten wollte)
$Form.Add_Load({
    try { [void][KI.Fenster]::ShowWindow($Form.Handle, 5) } catch {}
    $Form.TopMost = $true; $Form.TopMost = $false
})
[void]$Form.ShowDialog()
