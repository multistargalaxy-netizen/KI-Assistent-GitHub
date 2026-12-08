import React, { useEffect, useState } from 'react'
import { ZUGAENGE, oeffnen } from './zugangHilfe.js'

// KI-Modell & API: kostenloser Cloud-Schlüssel (Groq / Gemini), Zustimmung für Gedächtnis & PC-Steuerung,
// Wechsel zwischen schlankem Cloud-Modus und lokalem Modell.
const ANBIETER = [
  { id: 'groq', key: 'GROQ_API_KEY', name: 'Groq', info: 'Sehr schnell, kostenlose Stufe mit Tageslimit.' },
  { id: 'gemini', key: 'GEMINI_API_KEY', name: 'Google Gemini', info: 'Kostenlos von Google, mit Tageslimit.' },
]

const modusWechseln = async modus => {
  const text = modus === 'lokal'
    ? 'Das lokale Modell braucht rund 30 GB Speicher und eine starke Grafikkarte. Solaris schließt sich jetzt kurz und die Einrichtung lädt es nach. Fortfahren?'
    : 'Auf den schlanken Cloud-Modus umstellen? Solaris schließt sich kurz; lokale Modelle bleiben auf der Platte, werden aber nicht mehr gestartet.'
  if (!confirm(text)) return
  const api = window.pywebview?.api
  if (!api?.check_installation) { alert('Das geht nur in der Desktop-App. Alternativ Installieren.bat im Solaris-Ordner starten.'); return }
  const ergebnis = await api.check_installation(modus)
  if (ergebnis && ergebnis.ok === false) alert(ergebnis.error)
}

function SchluesselFeld({ anbieter, status, send }) {
  const [wert, setWert] = useState('')
  const [laeuft, setLaeuft] = useState(false)
  const info = ZUGAENGE[anbieter.key] ?? {}
  const gesetzt = status?.schluessel?.[anbieter.id]
  const test = status?.test?.anbieter === anbieter.id ? status.test : null
  const pruefen = () => {
    setLaeuft(true)
    send(wert.trim() ? 'ki_schluessel' : 'ki_test', { anbieter: anbieter.id, schluessel: wert.trim() })
    setTimeout(() => setLaeuft(false), 15000)
  }
  useEffect(() => { if (test) { setLaeuft(false); if (test.ok) setWert('') } }, [test])
  return <div className="ki-anbieter">
    <div className="ki-anbieter-kopf">
      <strong>{anbieter.name}</strong>
      <span className={gesetzt ? 'ki-ok' : 'ki-grau'}>{gesetzt ? 'Eingerichtet' : 'Nicht eingerichtet'}</span>
    </div>
    <p className="ki-hinweis">{anbieter.info}</p>
    <ol className="ki-schritte">{(info.schritte ?? []).map(s => <li key={s}>{s}</li>)}</ol>
    <div className="ki-zeile">
      {info.link && <button type="button" className="secondary" onClick={() => oeffnen(info.link, anbieter.name)}>Seite öffnen</button>}
      <input type="password" autoComplete="off" spellCheck={false} placeholder={gesetzt ? 'Neuen Schlüssel einfügen (optional)' : 'Schlüssel hier einfügen'}
        value={wert} onChange={e => setWert(e.target.value)} aria-label={`${anbieter.name}-Schlüssel`} />
      <button type="button" disabled={laeuft || (!wert.trim() && !gesetzt)} onClick={pruefen}>
        {laeuft ? 'Prüfe …' : wert.trim() ? 'Verbindung testen & speichern' : 'Verbindung testen'}</button>
    </div>
    {test && <p className={test.ok ? 'ki-ok' : 'ki-fehler'} role="status">{test.text}</p>}
  </div>
}

function Sparmodus({ status, send }) {
  const s = status.sparmodus
  if (!s) return null
  return <div className="ki-modus">
    <div>
      <strong>Sparmodus {s.aktiv ? 'aktiv' : 'aus'}</strong>
      <p className="ki-hinweis">Für schwächere PCs: kleinere, schnellere Spracherkennung und ruhigere Animationen.
        Erkannt: {s.ram} GB Arbeitsspeicher, {s.kerne} Prozessorkerne{s.arm ? ', ARM-Prozessor (Programme laufen per Emulation)' : ''} – {s.schwach ? 'Sparmodus empfohlen.' : 'genug Leistung.'}
        {' '}Die Spracherkennung wechselt nach einem Neustart.</p>
    </div>
    <label className="brain-route"><span>Sparmodus</span>
      <select value={s.einstellung} onChange={e => send('ki_sparmodus', { wert: e.target.value })}>
        <option value="auto">Automatisch (empfohlen)</option>
        <option value="an">Immer an</option>
        <option value="aus">Immer aus</option>
      </select>
    </label>
  </div>
}

export function KiZugang({ status, send, connected }) {
  if (!connected) return <p className="ki-hinweis">Backend getrennt – Einstellungen sind gleich wieder verfügbar.</p>
  if (!status) return <p className="ki-hinweis">Lade KI-Einstellungen …</p>
  const cloud = status.modus === 'cloud'
  return <div className="ki-zugang">
    <div className="ki-modus">
      <div>
        <strong>{cloud ? 'Schlanker Cloud-Modus' : 'Lokales Modell (Offline-Modus)'}</strong>
        <p className="ki-hinweis">{cloud
          ? 'Antworten kommen über einen kostenlosen Online-Anbieter. Kein großer Download, läuft auch auf schwachen PCs.'
          : 'Das Denkmodell läuft auf diesem PC (Ollama). Online-Anbieter sind zusätzlich als Ausweichweg möglich.'}</p>
      </div>
      <button type="button" className="secondary" onClick={() => modusWechseln(cloud ? 'lokal' : 'cloud')}>
        {cloud ? 'Lokales Modell herunterladen (30 GB)' : 'Auf Cloud-Modus umstellen'}</button>
    </div>
    <Sparmodus status={status} send={send} />
    <h3 className="ki-titel">Kostenloser API-Schlüssel</h3>
    {ANBIETER.map(a => <SchluesselFeld key={a.id} anbieter={a} status={status} send={send} />)}
    <label className="ki-zustimmung">
      <input type="checkbox" checked={!!status.cloud_voll} onChange={e => send('ki_cloud_voll', { an: e.target.checked })} />
      <span><strong>Gedächtnis & PC-Steuerung über Cloud erlauben</strong><br />
        Dann sieht der Online-Anbieter passende Erinnerungen und deinen Gesprächsverlauf und darf Aktionen auslösen
        (Timer, Erinnerungen, Web-Recherche, Programme). Ausgeführt wird immer auf deinem PC, gespeichert bleibt alles lokal.
        Achtung: Bei Gratistarifen können Anbieter Eingaben auswerten. Ausgeschaltet bleiben private Anfragen auf diesem PC
        {cloud ? ' – im Cloud-Modus sind sie dann nicht möglich.' : '.'}</span>
    </label>
  </div>
}

// Erster Start ohne lokales Modell und ohne Schlüssel: geführte Einrichtung im Solaris-Stil
export function KiErsteinrichtung({ status, send, connected, onSpaeter }) {
  const [weg, setWeg] = useState(null)
  return <div className="ki-dialog-hintergrund" role="dialog" aria-modal="true" aria-label="KI einrichten">
    <div className="ki-dialog">
      <h2>KI einrichten</h2>
      <p className="ki-hinweis">Damit dein Assistent antworten kann, braucht er ein „Gehirn“. Wähle, wie er denken soll:</p>
      {weg !== 'api' && <div className="ki-wahl">
        <button type="button" className="ki-wahl-karte empfohlen" onClick={() => setWeg('api')}>
          <strong>Schnellstart mit kostenlosem API-Schlüssel</strong>
          <span>Empfohlen – läuft auf jedem PC, 0 €, in 2 Minuten eingerichtet.</span>
        </button>
        <button type="button" className="ki-wahl-karte" onClick={() => modusWechseln('lokal')}>
          <strong>Lokales Modell herunterladen</strong>
          <span>Komplett offline. Braucht rund 30 GB Speicher und eine starke Grafikkarte.</span>
        </button>
      </div>}
      {weg === 'api' && <KiZugang status={status} send={send} connected={connected} />}
      <div className="ki-dialog-fuss">
        {weg === 'api' && <button type="button" className="secondary" onClick={() => setWeg(null)}>Zurück</button>}
        <button type="button" className="secondary" onClick={onSpaeter}>Später</button>
      </div>
    </div>
  </div>
}
