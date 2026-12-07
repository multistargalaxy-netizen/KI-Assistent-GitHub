import React, { useEffect, useMemo, useRef, useState } from 'react'
import { uploadFile } from './StudioPanel.jsx'
import GespraechZeile from './zentrale/GespraechZeile.jsx'
import { LoeschenBestaetigen, NameBearbeiten } from './zentrale/ListenAktionen.jsx'

// Neue Bereiche nach dem Vorbild von PyGPT – alles läuft in Solaris selbst.
import { WZ_SECTIONS } from './wzSections.js'
import { DIENST_LINKS, GRUPPEN, ZUGAENGE, oeffnen } from './zugangHilfe.js'
export { WZ_SECTIONS }

const goTo = section => dispatchEvent(new CustomEvent('solaris:navigate', { detail: { tab: 'studio', section } }))
const size = bytes => bytes > 1e9 ? (bytes / 1e9).toFixed(1) + ' GB' : bytes > 1e6 ? (bytes / 1e6).toFixed(1) + ' MB' : bytes > 1e3 ? Math.round(bytes / 1e3) + ' KB' : bytes + ' B'
const date = seconds => new Date(seconds * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', year: '2-digit', hour: '2-digit', minute: '2-digit' })
const ICON = { ordner: '📁', text: '📄', bild: '🖼', medien: '🎵', dokument: '📑', datei: '▫' }
const openInSolaris = (url, title) => window.pywebview?.api?.open_browser
  ? window.pywebview.api.open_browser(url, title)
  : window.open(url, '_blank', 'noopener')

// ---------------------------------------------------------------- A · Dateimanager
function Dateien({ wz, send }) {
  const data = wz.dateien ?? {}
  const list = data.liste
  const [path, setPath] = useState('')
  const [filter, setFilter] = useState('')
  const [bin, setBin] = useState(false)
  const [aktion, setAktion] = useState(null)
  const abbrechen = () => setAktion(null)
  const aendern = (typ, item, daten) => {
    if (send(typ, { pfad: item.pfad, ordner: list.pfad, ...daten })) abbrechen()
  }
  useEffect(() => { setAktion(null) }, [list?.pfad, bin])
  useEffect(() => { send('wz_dateien_wurzeln', {}) }, [])
  useEffect(() => { if (!list && data.wurzeln?.length) send('wz_dateien_liste', { pfad: (data.wurzeln.find(item => item.name === 'Dokumente') ?? data.wurzeln[0]).pfad }) }, [data.wurzeln])
  useEffect(() => { if (list) setPath(list.pfad) }, [list?.pfad])
  // Alle Hooks stehen vor dem Papierkorb-Zweig – sonst stürzt React beim Umschalten ab
  if (bin) return <div className="wz">
    <div className="studio-actions"><button type="button" className="secondary" onClick={() => setBin(false)}>← Zurück zu den Dateien</button>
      <button type="button" className="text-button" onClick={() => send('wz_dateien_papierkorb', {})}>Aktualisieren</button></div>
    <p className="studio-empty">Der Windows-Papierkorb – hier landet alles, was im Dateimanager gelöscht wurde. „Wiederherstellen“ legt die Datei wieder an ihren alten Platz.</p>
    <div className="studio-list wz-files">
      {!data.papierkorb ? <p className="studio-empty">Wird geladen …</p> : data.papierkorb.length === 0 && <p className="studio-empty">Der Papierkorb ist leer.</p>}
      {(data.papierkorb ?? []).map(item => <div key={item.pfad} className="studio-row">
        <div className="studio-row-main"><strong>{item.ordner ? '📁' : '🗑'} {item.name}</strong><span>aus {item.von || '?'} · gelöscht {item.wann}{item.ordner ? '' : ' · ' + size(item.groesse)}</span></div>
        <div className="studio-row-tools"><button type="button" className="text-button" onClick={() => send('wz_dateien_zurueck', { pfad: item.pfad })}>Wiederherstellen</button></div>
      </div>)}
    </div>
  </div>
  const open = target => send('wz_dateien_liste', { pfad: target })
  const items = (list?.eintraege ?? []).filter(item => !filter || item.name.toLowerCase().includes(filter.toLowerCase()))
  const action = item => {
    if (item.ordner) return open(item.pfad)
    if (item.art === 'text') { send('wz_editor_oeffnen', { pfad: item.pfad }); goTo('editor') }
    else if (item.art === 'bild' || item.art === 'medien') { send('wz_dateien_freigeben', { pfad: item.pfad, ziel: 'player' }); goTo('player') }
    else send('wz_dateien_windows', { pfad: item.pfad })
  }
  return <div className="wz">
    <div className="wz-chips">{(data.wurzeln ?? []).map(item => <button key={item.pfad} type="button" className="secondary" onClick={() => open(item.pfad)}>{item.name}</button>)}</div>
    <form className="studio-actions" onSubmit={event => { event.preventDefault(); open(path) }}>
      <button type="button" className="secondary" disabled={!list?.oben} onClick={() => open(list.oben)} title="Eine Ebene höher">⬆</button>
      <input className="wz-grow" value={path} onChange={event => setPath(event.target.value)} aria-label="Pfad" />
      <button type="submit" className="secondary">Öffnen</button>
    </form>
    <div className="studio-actions">
      <input className="wz-grow" placeholder="In diesem Ordner filtern …" value={filter} onChange={event => setFilter(event.target.value)} />
      <button type="button" className="secondary" disabled={!list} onClick={() => setAktion({ typ: 'ordner' })}>+ Neuer Ordner</button>
      <button type="button" className="secondary" onClick={() => { setBin(true); send('wz_dateien_papierkorb', {}) }}>🗑 Papierkorb</button>
    </div>
    {aktion?.typ === 'ordner' && list && <NameBearbeiten name="" label="Name des neuen Ordners" maxLength={255}
      speichern={name => aendern('wz_dateien_ordner', list, { name })} abbrechen={abbrechen} />}
    {!list ? <p className="studio-empty">Ordner wird geladen …</p> : <div className="studio-list wz-files">
      {items.length === 0 && <p className="studio-empty">{filter ? 'Keine passenden Dateien oder Ordner.' : 'Dieser Ordner ist leer.'}</p>}
      {items.map(item => <div key={item.pfad} className="studio-row">
        <button type="button" className="studio-row-main" onClick={() => action(item)} title={item.ordner ? 'Ordner öffnen' : 'In Solaris öffnen'}>
          <strong>{ICON[item.art] ?? '▫'} {item.name}</strong>
          <span>{item.ordner ? 'Ordner' : size(item.groesse)} · {date(item.geaendert)}</span>
        </button>
        <div className="studio-row-tools">
          {item.textLesbar && <button type="button" className="text-button" onClick={() => send('wz_dateien_anhaengen', { pfad: item.pfad })}>An Chat anhängen</button>}
          {item.textLesbar && <button type="button" className="text-button" onClick={() => send('wz_dateien_wissen', { pfad: item.pfad })} title="Ins Wissensarchiv aufnehmen">Ins Wissen</button>}
          <button type="button" className="text-button" onClick={() => setAktion({ typ: 'name', pfad: item.pfad })}>Umbenennen</button>
          <button type="button" className="text-button danger" onClick={() => setAktion({ typ: 'loeschen', pfad: item.pfad })}>Löschen</button>
          {!item.ordner && item.art !== 'text' && <button type="button" className="text-button" onClick={() => send('wz_dateien_windows', { pfad: item.pfad })}>Mit Windows öffnen</button>}
        </div>
        {aktion?.pfad === item.pfad && aktion.typ === 'name' && <NameBearbeiten name={item.name} label="Neuer Dateiname" maxLength={255}
          speichern={name => aendern('wz_dateien_umbenennen', item, { name })} abbrechen={abbrechen} />}
        {aktion?.pfad === item.pfad && aktion.typ === 'loeschen' && <LoeschenBestaetigen name={item.name}
          loeschen={() => aendern('wz_dateien_loeschen', item)} abbrechen={abbrechen} />}
      </div>)}
    </div>}
  </div>
}

// ---------------------------------------------------------------- A · Texteditor
function Editor({ wz, send }) {
  const data = wz.editor ?? {}
  const [path, setPath] = useState('')
  const [text, setText] = useState('')
  const [encoding, setEncoding] = useState('utf-8')
  const [changed, setChanged] = useState(false)
  const [task, setTask] = useState('')
  useEffect(() => { if (data.datei) { setPath(data.datei.pfad); setText(data.datei.text); setEncoding(data.datei.kodierung?.startsWith('utf-8') ? 'utf-8' : data.datei.kodierung); setChanged(false) } }, [data.datei])
  useEffect(() => { if (data.gespeichert) { setPath(data.gespeichert.pfad); setChanged(false) } }, [data.gespeichert])
  const versions = (data.gespeichert?.pfad === path ? data.gespeichert.versionen : data.datei?.pfad === path ? data.datei.versionen : null) ?? []
  useEffect(() => { if (data.neu) { setPath(''); setText(data.neu.text ?? ''); setChanged(true) } }, [data.neu])
  const lines = useMemo(() => text.split('\n').length, [text])
  return <div className="wz">
    <div className="studio-actions">
      <input className="wz-grow" value={path} onChange={event => setPath(event.target.value)} placeholder="Vollständiger Pfad, z. B. C:\Users\Name\Dokumente\notiz.txt" />
      <button type="button" className="secondary" onClick={() => send('wz_editor_oeffnen', { pfad: path })} disabled={!path}>Öffnen</button>
      <button type="button" className="secondary" onClick={() => send('wz_editor_speichern', { pfad: path, text, kodierung: encoding })} disabled={!path}>Speichern{changed ? ' •' : ''}</button>
      <button type="button" className="text-button" onClick={() => { if (!changed || confirm('Ungespeicherte Änderungen verwerfen?')) { setPath(''); setText(''); setChanged(false) } }}>Neu</button>
      <button type="button" className="text-button" onClick={() => goTo('dateien')}>Datei suchen …</button>
    </div>
    <textarea className="wz-code" value={text} spellCheck={false} onChange={event => { setText(event.target.value); setChanged(true) }}
      onKeyDown={event => { if (event.ctrlKey && event.key === 's') { event.preventDefault(); if (path) send('wz_editor_speichern', { pfad: path, text, kodierung: encoding }) } }} />
    <p className="wz-meta">{lines} Zeilen · {text.length} Zeichen · {encoding} · Strg+S speichert · vor jedem Speichern wird der alte Stand aufgehoben</p>
    {versions.length > 0 && <div className="studio-actions"><span className="wz-meta">Frühere Version:</span>
      <select defaultValue="" onChange={event => { if (event.target.value) send('wz_editor_version', { pfad: path, id: event.target.value }); event.target.value = '' }}>
        <option value="">– auswählen –</option>{versions.map(item => <option key={item.id} value={item.id}>{date(item.zeit)} · {size(item.groesse)}</option>)}</select></div>}
    {data.version && <div className="wz-box"><p className="wz-meta">Frühere Version vom {data.version.id.replace('_', ' ')}:</p><pre className="wz-pre">{data.version.text}</pre>
      <div className="studio-actions"><button type="button" className="secondary" onClick={() => { setText(data.version.text); setChanged(true); dispatchEvent(new CustomEvent('solaris:wz', { detail: { bereich: 'editor', version: null } })) }}>Diese Version übernehmen</button>
        <button type="button" className="text-button" onClick={() => dispatchEvent(new CustomEvent('solaris:wz', { detail: { bereich: 'editor', version: null } }))}>Schließen</button></div></div>}
    <div className="studio-actions">
      <input className="wz-grow" value={task} onChange={event => setTask(event.target.value)} placeholder="KI-Auftrag, z. B. „Rechtschreibung korrigieren“ oder „Code kommentieren“" />
      <button type="button" className="secondary" disabled={!text || data.ki?.phase === 'arbeitet'} onClick={() => send('wz_editor_ki', { text, auftrag: task || 'Verbessere den Text.' })}>{data.ki?.phase === 'arbeitet' ? 'Arbeitet …' : 'KI anwenden'}</button>
    </div>
    {data.ki?.phase === 'fertig' && <div className="wz-box">
      <pre className="wz-pre">{data.ki.text}</pre>
      <div className="studio-actions"><button type="button" className="secondary" onClick={() => { setText(data.ki.text); setChanged(true) }}>Übernehmen</button>
        <button type="button" className="text-button" onClick={() => navigator.clipboard?.writeText(data.ki.text)}>Kopieren</button></div>
    </div>}
  </div>
}

// ---------------------------------------------------------------- A · Terminal & Python
function Terminal({ wz, send }) {
  const data = wz.terminal ?? {}
  const [kind, setKind] = useState('powershell')
  const [input, setInput] = useState('')
  const end = useRef(null)
  useEffect(() => { send('wz_terminal_status', {}) }, [])
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }) }, [data.verlauf?.length])
  const run = () => { if (input.trim()) { send('wz_terminal', { art: kind, eingabe: input }); if (kind === 'powershell') setInput('') } }
  return <div className="wz">
    <div className="studio-actions">
      <button type="button" className="secondary" aria-pressed={kind === 'powershell'} onClick={() => setKind('powershell')}>PowerShell</button>
      <button type="button" className="secondary" aria-pressed={kind === 'python'} onClick={() => setKind('python')}>Python</button>
      <label className="wz-check"><input type="checkbox" checked={Boolean(data.sandkasten)} onChange={event => send('wz_sandkasten', { an: event.target.checked })} />
        Python im Sandkasten {data.sandkasten ? (data.docker ? '(Docker, ohne Internet)' : '(abgeschotteter Prozess – Docker nicht gefunden)') : ''}</label>
      <button type="button" className="text-button" onClick={() => dispatchEvent(new CustomEvent('solaris:wz', { detail: { bereich: 'terminal', verlauf: [] } }))}>Leeren</button>
    </div>
    <div className="wz-terminal" role="log" aria-label="Ausgabe">
      {(data.verlauf ?? []).length === 0 && <p className="studio-empty">PowerShell-Befehle oder Python-Code eingeben. Strg+Enter führt aus. Achtung: Befehle wirken sofort und lassen sich nicht rückgängig machen – zum Löschen von Dateien lieber den Dateimanager nutzen (Papierkorb).</p>}
      {(data.verlauf ?? []).map((item, index) => <div key={index} className="wz-term-entry">
        <div className="wz-term-in">{item.art === 'python' ? 'py' : 'PS'} {item.art === 'powershell' && item.ordner ? item.ordner + '>' : '›'} <span>{item.eingabe}</span></div>
        <pre className={'wz-pre' + (item.code ? ' error' : '')}>{item.ausgabe || '(keine Ausgabe)'}</pre>
        {item.modus && <small className="wz-meta">{item.modus}</small>}
      </div>)}
      <div ref={end} />
    </div>
    {data.ordner && kind === 'powershell' && <p className="wz-meta">Ordner: {data.ordner}</p>}
    <textarea className="wz-code wz-input" value={input} rows={kind === 'python' ? 8 : 2} spellCheck={false}
      placeholder={kind === 'python' ? 'print("Hallo von Solaris")' : 'Get-ChildItem'} onChange={event => setInput(event.target.value)}
      onKeyDown={event => { if (event.key === 'Enter' && (event.ctrlKey || (kind === 'powershell' && !event.shiftKey))) { event.preventDefault(); run() } }} />
    <div className="studio-actions"><button type="button" className="secondary" onClick={run} disabled={!input.trim()}>Ausführen</button></div>
  </div>
}

// ---------------------------------------------------------------- A · Webbrowser
function Browser({ wz, send }) {
  const data = wz.browser ?? {}
  const [address, setAddress] = useState('')
  const [history, setHistory] = useState([])
  const page = data.seite
  useEffect(() => { if (page) setAddress(page.url) }, [page?.url])
  const load = url => { if (!url) return; setHistory(current => [...current, url].slice(-50)); send('wz_browser_laden', { url }) }
  return <div className="wz">
    <form className="studio-actions" onSubmit={event => { event.preventDefault(); load(address) }}>
      <button type="button" className="secondary" disabled={history.length < 2} onClick={() => { const previous = history[history.length - 2]; setHistory(history.slice(0, -1)); send('wz_browser_laden', { url: previous }) }}>←</button>
      <input className="wz-grow" value={address} onChange={event => setAddress(event.target.value)} placeholder="Adresse oder Suchbegriff" />
      <button type="submit" className="secondary">{data.laedt ? 'Lädt …' : 'Los'}</button>
    </form>
    {page && <div className="studio-actions">
      <button type="button" className="secondary" onClick={() => openInSolaris(page.url, page.titel)} title="Die Seite vollständig in einem Solaris-Fenster anzeigen">Vollansicht in Solaris</button>
      <button type="button" className="secondary" onClick={() => send('wz_browser_zusammenfassen', { url: page.url })}>{data.zusammenfassung?.phase === 'arbeitet' ? 'Fasst zusammen …' : 'Zusammenfassen'}</button>
    </div>}
    {data.fehler && !data.laedt && <p className="studio-notice error">{data.fehler}</p>}
    {data.zusammenfassung?.phase === 'fertig' && data.zusammenfassung.url === page?.url && <div className="wz-box"><pre className="wz-pre">{data.zusammenfassung.text}</pre></div>}
    {!page ? <p className="studio-empty">Eine Adresse eingeben oder einfach einen Suchbegriff. Solaris zeigt die Seite lesbar an – „Vollansicht“ öffnet sie komplett in einem Solaris-Fenster.</p> :
      <div className="wz-reader">
        <h3>{page.titel}</h3>
        {page.absaetze.map((item, index) => item.art.startsWith('h') ? <h4 key={index}>{item.text}</h4> :
          item.art === 'pre' ? <pre key={index} className="wz-pre">{item.text}</pre> : <p key={index}>{item.art === 'li' ? '• ' : ''}{item.text}</p>)}
        {page.links.length > 0 && <><h4>Links</h4><div className="wz-links">{page.links.map(link =>
          <button key={link.url} type="button" className="text-button" title={link.url} onClick={() => load(link.url)}>{link.text}</button>)}</div></>}
      </div>}
  </div>
}

// ---------------------------------------------------------------- A · HTML-Canvas
const CANVAS_START = '<!doctype html>\n<html lang="de">\n<head>\n<meta charset="utf-8">\n<style>\n  body { font-family: Segoe UI, sans-serif; background: #05070a; color: #9fe6ff; display: grid; place-items: center; height: 100vh; margin: 0; }\n</style>\n</head>\n<body>\n  <h1>Hallo von Solaris</h1>\n</body>\n</html>\n'
function Canvas({ wz, send }) {
  const data = wz.canvas ?? {}
  const [code, setCode] = useState(CANVAS_START)
  const [wish, setWish] = useState('')
  useEffect(() => { if (data.phase === 'fertig' && data.code) { setCode(data.code); send('wz_canvas_vorschau', { code: data.code }) } }, [data.code])
  useEffect(() => { send('wz_canvas_vorschau', { code }) }, [])
  return <div className="wz">
    <div className="studio-actions">
      <input className="wz-grow" value={wish} onChange={event => setWish(event.target.value)} placeholder="Was soll entstehen? z. B. „Eine Uhr mit Countdown bis Silvester“" />
      <button type="button" className="secondary" disabled={!wish.trim() || data.phase === 'arbeitet'} onClick={() => send('wz_canvas_erzeugen', { wunsch: wish, code: code === CANVAS_START ? '' : code })}>{data.phase === 'arbeitet' ? 'Baut …' : 'KI baut'}</button>
    </div>
    <div className="wz-split">
      <textarea className="wz-code" value={code} spellCheck={false} onChange={event => setCode(event.target.value)} aria-label="HTML-Code" />
      {data.vorschau ? <iframe className="wz-frame" title="Vorschau" src={data.vorschau} sandbox="allow-scripts allow-modals allow-forms" /> : <div className="wz-frame" />}
    </div>
    <div className="studio-actions">
      <button type="button" className="secondary" onClick={() => send('wz_canvas_vorschau', { code })}>Vorschau aktualisieren</button>
      <button type="button" className="secondary" onClick={() => { const name = prompt('Dateiname', 'canvas'); if (name) send('wz_canvas_speichern', { name, code }) }}>Als Datei speichern</button>
      <button type="button" className="text-button" onClick={() => setCode(CANVAS_START)}>Neu</button>
    </div>
  </div>
}

// ---------------------------------------------------------------- A · Mediaplayer
function Player({ wz }) {
  const [list, setList] = useState([])
  const [current, setCurrent] = useState(0)
  const media = useRef(null)
  useEffect(() => {
    const item = wz.datei
    if (item?.url && item.ziel === 'player') { setList(previous => [...previous, { name: item.name, url: item.url, art: item.art }]); setCurrent(list.length) }
  }, [wz.datei?.url])
  const item = list[current]
  const isImage = item && /\.(png|jpe?g|gif|webp|bmp|svg)$/i.test(item.name)
  const isVideo = item && /\.(mp4|webm|mkv|mov)$/i.test(item.name)
  return <div className="wz">
    <div className="studio-actions">
      <label className="secondary wz-file">Dateien wählen …<input type="file" multiple accept="audio/*,video/*,image/*" hidden onChange={event => {
        const added = [...event.target.files].map(file => ({ name: file.name, url: URL.createObjectURL(file) }))
        setList(previous => [...previous, ...added]); if (!list.length) setCurrent(0); event.target.value = '' }} /></label>
      <button type="button" className="text-button" onClick={() => goTo('dateien')}>Aus dem Dateimanager …</button>
      {list.length > 0 && <button type="button" className="text-button" onClick={() => { setList([]); setCurrent(0) }}>Liste leeren</button>}
    </div>
    <div className="wz-stage">
      {!item ? <p className="studio-empty">Musik, Videos oder Bilder wählen – sie werden direkt in Solaris abgespielt.</p> :
        isImage ? <img src={item.url} alt={item.name} /> :
        isVideo ? <video ref={media} key={item.url} src={item.url} controls autoPlay onEnded={() => setCurrent(index => Math.min(index + 1, list.length - 1))} /> :
        <div className="wz-audio"><strong>♪ {item.name}</strong><audio ref={media} key={item.url} src={item.url} controls autoPlay onEnded={() => current < list.length - 1 && setCurrent(current + 1)} /></div>}
    </div>
    {list.length > 1 && <div className="studio-list">{list.map((entry, index) => <div key={entry.url} className="studio-row" aria-selected={index === current}>
      <button type="button" className="studio-row-main" onClick={() => setCurrent(index)}><strong>{index + 1}. {entry.name}</strong></button>
    </div>)}</div>}
  </div>
}

// ---------------------------------------------------------------- A · Transkribierer
function Transkript({ wz, send }) {
  const data = wz.transkript ?? {}
  const [progress, setProgress] = useState(null)
  const [text, setText] = useState('')
  useEffect(() => { if (data.text) { setText(data.text); setProgress(null) } }, [data.text])
  return <div className="wz">
    <p className="studio-empty">Audio- oder Videodatei wählen – Solaris schreibt mit der lokalen Spracherkennung ab, nichts verlässt den PC.</p>
    <div className="studio-actions">
      <label className="secondary wz-file">{progress !== null ? `Lädt … ${progress} %` : 'Datei wählen …'}<input type="file" accept="audio/*,video/*" hidden onChange={async event => {
        const file = event.target.files[0]; event.target.value = ''
        if (!file) return
        setProgress(0); setText('')
        try { await uploadFile(send, file, 'transcribe', setProgress); setProgress(100) } catch { setProgress(null) }
      }} /></label>
      {progress === 100 && !data.text && <span className="wz-meta">Wird abgeschrieben, das kann etwas dauern …</span>}
    </div>
    {text && <>
      <p className="wz-meta">{data.name}</p>
      <textarea className="wz-code" value={text} onChange={event => setText(event.target.value)} />
      <div className="studio-actions">
        <button type="button" className="secondary" onClick={() => navigator.clipboard?.writeText(text)}>Kopieren</button>
        <button type="button" className="secondary" onClick={() => { dispatchEvent(new CustomEvent('solaris:wz', { detail: { bereich: 'editor', neu: { text } } })); goTo('editor') }}>Im Texteditor bearbeiten</button>
      </div>
    </>}
  </div>
}

// ---------------------------------------------------------------- A · Kalender
const pad = number => String(number).padStart(2, '0')
function Kalender({ wz, send }) {
  const data = wz.kalender ?? {}
  const today = new Date()
  const [month, setMonth] = useState(`${today.getFullYear()}-${pad(today.getMonth() + 1)}`)
  const [day, setDay] = useState(`${month}-${pad(today.getDate())}`)
  const [note, setNote] = useState('')
  useEffect(() => { send('wz_kalender', { monat: month }) }, [month])
  useEffect(() => { setNote(data.notizen?.[day] ?? '') }, [day, data.notizen])
  const [year, monthIndex] = month.split('-').map(Number)
  const first = (new Date(year, monthIndex - 1, 1).getDay() + 6) % 7
  const days = new Date(year, monthIndex, 0).getDate()
  const shift = step => { const target = new Date(year, monthIndex - 1 + step, 1); setMonth(`${target.getFullYear()}-${pad(target.getMonth() + 1)}`) }
  return <div className="wz">
    <div className="studio-actions">
      <button type="button" className="secondary" onClick={() => shift(-1)}>←</button>
      <strong className="wz-grow wz-center">{new Date(year, monthIndex - 1, 1).toLocaleDateString('de-DE', { month: 'long', year: 'numeric' })}</strong>
      <button type="button" className="secondary" onClick={() => shift(1)}>→</button>
    </div>
    <div className="wz-cal">
      {['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'].map(name => <span key={name} className="wz-cal-head">{name}</span>)}
      {Array.from({ length: first }, (_, index) => <span key={'leer' + index} />)}
      {Array.from({ length: days }, (_, index) => {
        const key = `${month}-${pad(index + 1)}`
        return <button key={key} type="button" className="wz-cal-day" aria-pressed={key === day}
          data-today={key === `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}` || undefined}
          onClick={() => setDay(key)}>
          <b>{index + 1}</b>{data.notizen?.[key] && <i>✎</i>}{data.termine?.[key] && <i>⏰{data.termine[key].length}</i>}
        </button>
      })}
    </div>
    <h3 className="setup-subtitle">{new Date(day).toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long' })}</h3>
    {(data.termine?.[day] ?? []).map((item, index) => <p key={index} className="wz-meta">⏰ {item.zeit} {item.titel}</p>)}
    <textarea className="wz-code wz-note" value={note} onChange={event => setNote(event.target.value)} placeholder="Notiz für diesen Tag …" />
    <div className="studio-actions"><button type="button" className="secondary" onClick={() => send('wz_kalender_notiz', { tag: day, text: note })}>Notiz speichern</button>
      {data.notizen?.[day] && <button type="button" className="text-button" onClick={() => confirm('Notiz für diesen Tag löschen? (Zurückholen unter System › Papierkorb)') && send('wz_kalender_notiz', { tag: day, text: '' })}>Notiz löschen</button>}
      <span className="wz-meta">Solaris kennt diese Notizen auch im Gespräch („Was steht diese Woche im Kalender?“).</span></div>
  </div>
}

// ---------------------------------------------------------------- B · Agenten-Baukasten
const EMPTY_AGENT = { name: '', rolle: '', ziel: '', schritte: [], werkzeuge: [] }
function Agenten({ wz, send }) {
  const data = wz.agenten ?? {}
  const [draft, setDraft] = useState(null)
  const [task, setTask] = useState('')
  const [plan, setPlan] = useState({ at: '', intervall: '' })
  useEffect(() => { send('wz_agenten', {}) }, [])
  const edit = agent => setDraft({ ...agent, schritteText: (agent.schritte ?? []).join('\n') })
  if (draft) return <div className="wz studio-form">
    <label>Name<input value={draft.name} onChange={event => setDraft({ ...draft, name: event.target.value })} placeholder="z. B. Nachrichten-Scout" /></label>
    <label>Rolle und Verhalten<textarea rows={3} value={draft.rolle} onChange={event => setDraft({ ...draft, rolle: event.target.value })} placeholder="Du bist ein gründlicher Rechercheur, der nur seriöse Quellen nutzt …" /></label>
    <label>Standard-Auftrag<input value={draft.ziel} onChange={event => setDraft({ ...draft, ziel: event.target.value })} placeholder="Fasse die wichtigsten KI-Nachrichten des Tages zusammen" /></label>
    <label>Feste Schritte (einer pro Zeile – leer lassen, dann plant der Agent selbst)
      <textarea rows={5} value={draft.schritteText} onChange={event => setDraft({ ...draft, schritteText: event.target.value })} placeholder={'Im Internet nach aktuellen Nachrichten suchen\nDie fünf wichtigsten auswählen\nKurz zusammenfassen'} /></label>
    <div><span className="wz-meta">Bevorzugte Werkzeuge (optional):</span>
      <div className="wz-chips">{(data.werkzeuge ?? []).map(name => <button key={name} type="button" className="secondary" aria-pressed={draft.werkzeuge.includes(name)}
        onClick={() => setDraft({ ...draft, werkzeuge: draft.werkzeuge.includes(name) ? draft.werkzeuge.filter(item => item !== name) : [...draft.werkzeuge, name] })}>{name}</button>)}</div></div>
    <div className="studio-actions">
      <button type="button" className="secondary" onClick={() => { send('wz_agent_speichern', { agent: { ...draft, schritte: draft.schritteText.split('\n') } }); setDraft(null) }}>Speichern</button>
      <button type="button" className="text-button" onClick={() => setDraft(null)}>Abbrechen</button>
    </div>
  </div>
  return <div className="wz">
    <p className="studio-empty">Eigene Agenten mit Rolle, Auftrag und festen Schritten. Sie arbeiten im Hintergrund mit allen Werkzeugen – Fortschritt im Missionsplaner. Auch per Sprache: „Starte den Agenten Nachrichten-Scout“.</p>
    <div className="studio-actions"><button type="button" className="secondary" onClick={() => edit(EMPTY_AGENT)}>+ Neuer Agent</button></div>
    <div className="studio-list">
      {(data.liste ?? []).length === 0 && <p className="studio-empty">Noch keine Agenten.</p>}
      {(data.liste ?? []).map(agent => <div key={agent.id} className="studio-row">
        <div className="studio-row-main"><strong>{agent.name}</strong><span>{agent.schritte.length ? `${agent.schritte.length} feste Schritte` : 'plant selbst'} · {agent.ziel || agent.rolle}</span></div>
        <div className="studio-row-tools">
          <button type="button" className="text-button" onClick={() => { send('wz_agent_starten', { id: agent.id, auftrag: task }); goTo('mission') }}>Starten</button>
          <button type="button" className="text-button" onClick={() => edit(agent)}>Bearbeiten</button>
          <button type="button" className="text-button" onClick={() => plan.at ? send('wz_agent_zeitplan', { id: agent.id, at: plan.at, intervall: plan.intervall }) : alert('Bitte unten Zeitpunkt wählen.')}>Planen</button>
          <button type="button" className="text-button" onClick={() => confirm(`Agent „${agent.name}“ löschen? (Zurückholen unter System › Papierkorb)`) && send('wz_agent_loeschen', { id: agent.id })}>Löschen</button>
        </div>
      </div>)}
    </div>
    <label className="studio-form">Auftrag beim Starten (optional, sonst Standard-Auftrag)<input value={task} onChange={event => setTask(event.target.value)} /></label>
    <div className="studio-actions"><span className="wz-meta">Planen:</span>
      <input type="datetime-local" value={plan.at} onChange={event => setPlan({ ...plan, at: event.target.value })} />
      <input type="number" min="0" placeholder="alle … Minuten" value={plan.intervall} onChange={event => setPlan({ ...plan, intervall: event.target.value })} /></div>
  </div>
}

// ---------------------------------------------------------------- C · API-Befehle
const EMPTY_API = { name: '', beschreibung: '', methode: 'GET', url: '', kopf: '', inhalt: '' }
function Apis({ wz, send }) {
  const data = wz.apis ?? {}
  const [draft, setDraft] = useState(null)
  const [values, setValues] = useState({})
  useEffect(() => { send('wz_apis', {}) }, [])
  if (draft) return <div className="wz studio-form">
    <label>Name (ohne Leerzeichen)<input value={draft.name} onChange={event => setDraft({ ...draft, name: event.target.value })} placeholder="wetter_ort" /></label>
    <label>Beschreibung – wofür Solaris den Befehl nutzen soll<input value={draft.beschreibung} onChange={event => setDraft({ ...draft, beschreibung: event.target.value })} placeholder="Aktuelles Wetter für einen Ort" /></label>
    <div className="studio-actions"><select value={draft.methode} onChange={event => setDraft({ ...draft, methode: event.target.value })}>{['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].map(item => <option key={item}>{item}</option>)}</select>
      <input className="wz-grow" value={draft.url} onChange={event => setDraft({ ...draft, url: event.target.value })} placeholder="https://wttr.in/{ort}?format=3" /></div>
    <label>Kopfzeilen als JSON (optional)<input value={draft.kopf} onChange={event => setDraft({ ...draft, kopf: event.target.value })} placeholder='{"Authorization": "Bearer …"}' /></label>
    {draft.methode !== 'GET' && <label>Inhalt (optional, Platzhalter wie {'{text}'} erlaubt)<textarea rows={4} value={draft.inhalt} onChange={event => setDraft({ ...draft, inhalt: event.target.value })} /></label>}
    <p className="wz-meta">Platzhalter in geschweiften Klammern füllt Solaris beim Aufruf aus. Befehle außer GET brauchen jedes Mal deine Freigabe.</p>
    <div className="studio-actions"><button type="button" className="secondary" onClick={() => { send('wz_api_speichern', { api: draft }); setDraft(null) }}>Speichern</button>
      <button type="button" className="text-button" onClick={() => setDraft(null)}>Abbrechen</button></div>
  </div>
  return <div className="wz">
    <p className="studio-empty"><strong>Optional, eher für Fortgeschrittene.</strong> Hier bringst du Solaris eine neue Internet-Abfrage bei. Danach nutzt er sie im Gespräch von selbst –
      z. B. fragst du „Wie ist das Wetter in Berlin?“ und Solaris ruft dafür die Wetter-Adresse auf. Am einfachsten: das Beispiel einfügen, speichern und mit „Testen“ ausprobieren.</p>
    <div className="studio-actions"><button type="button" className="secondary" onClick={() => setDraft(EMPTY_API)}>+ Neuer API-Befehl</button>
      <button type="button" className="text-button" onClick={() => setDraft({ ...EMPTY_API, name: 'wetter', beschreibung: 'Aktuelles Wetter für einen Ort',
        methode: 'GET', url: 'https://wttr.in/{ort}?format=3&lang=de' })}>Beispiel einfügen: Wetter</button></div>
    <div className="studio-list">
      {(data.liste ?? []).length === 0 && <p className="studio-empty">Noch keine eigenen API-Befehle – Solaris funktioniert auch ohne.</p>}
      {(data.liste ?? []).map(api => <div key={api.id} className="studio-row wz-api">
        <div className="studio-row-main"><strong>{api.name}</strong><span>{api.methode} {api.url}{api.beschreibung ? ' · ' + api.beschreibung : ''}</span></div>
        <div className="studio-row-tools">
          {api.platzhalter.map(name => <input key={name} placeholder={name} value={values[api.id + name] ?? ''} onChange={event => setValues({ ...values, [api.id + name]: event.target.value })} />)}
          <button type="button" className="text-button" onClick={() => send('wz_api_testen', { id: api.id, werte: Object.fromEntries(api.platzhalter.map(name => [name, values[api.id + name] ?? ''])) })}>Testen</button>
          <button type="button" className="text-button" onClick={() => setDraft(api)}>Bearbeiten</button>
          <button type="button" className="text-button" onClick={() => confirm(`„${api.name}“ löschen? (Zurückholen unter System › Papierkorb)`) && send('wz_api_loeschen', { id: api.id })}>Löschen</button>
        </div>
        {data.test?.id === api.id && <pre className="wz-pre wz-full">{data.test.ergebnis}</pre>}
      </div>)}
    </div>
  </div>
}

// ---------------------------------------------------------------- C · Bedeutungs-Suche
function Bedeutung({ wz, send }) {
  const data = wz.bedeutung ?? {}
  const [question, setQuestion] = useState('')
  useEffect(() => { send('wz_bedeutung', {}) }, [])
  return <div className="wz">
    <p className="studio-empty">Findet im Wissensarchiv passende Stellen auch dann, wenn andere Wörter benutzt werden („Urlaubsantrag“ findet auch „Freistellung beantragen“). Läuft lokal mit einem kleinen Zusatzmodell (ca. 560 MB, einmaliger Download).</p>
    <label className="wz-check"><input type="checkbox" checked={Boolean(data.an)} onChange={event => send('wz_bedeutung_schalten', { an: event.target.checked })} /> Bedeutungs-Suche verwenden</label>
    <p className="wz-meta">Modell: {data.modell ? 'bereit' : 'noch nicht geladen'} · eingelesen: {data.vektoren ?? 0} von {data.abschnitte ?? 0} Abschnitten</p>
    {data.arbeit && <p className="wz-meta">{data.arbeit.art} … {data.arbeit.prozent} %</p>}
    <div className="studio-actions"><button type="button" className="secondary" disabled={!data.an || Boolean(data.arbeit)} onClick={() => send('wz_bedeutung_einlesen', {})}>Neue Dokumente einlesen</button></div>
    <form className="studio-actions" onSubmit={event => { event.preventDefault(); send('wz_bedeutung_suchen', { frage: question }) }}>
      <input className="wz-grow" value={question} onChange={event => setQuestion(event.target.value)} placeholder="Suche ausprobieren …" />
      <button type="submit" className="secondary" disabled={!question.trim()}>Suchen</button>
    </form>
    {data.treffer && <div className="studio-list">{data.treffer.length === 0 && <p className="studio-empty">Nichts gefunden.</p>}
      {data.treffer.map((hit, index) => <div key={index} className="studio-row"><div className="studio-row-main"><strong>{hit.document}{hit.passt ? ` · ${Math.round(hit.passt * 100)} %` : ''}</strong><span>{hit.text}</span></div></div>)}</div>}
  </div>
}

// ---------------------------------------------------------------- D · Online-Dienste
function Dienste({ wz, send }) {
  const data = wz.dienste ?? {}
  const [values, setValues] = useState({})
  const [open, setOpen] = useState(null)
  useEffect(() => { send('wz_dienste', {}) }, [])
  useEffect(() => { if (data.anmelden) openInSolaris(data.anmelden, 'Google-Anmeldung') }, [data.anmelden])
  return <div className="wz">
    <p className="studio-empty"><strong>Alles hier ist freiwillig.</strong> Richte nur die Konten ein, die Solaris für dich nutzen soll – auf „Einrichten“ klicken, die Schritte befolgen,
      Schlüssel einfügen und mit „Testen“ prüfen. Die Anmeldung machst du selbst; Schlüssel bleiben nur auf diesem PC. Senden und Veröffentlichen nur mit deiner Freigabe.</p>
    <div className="studio-list wz-services">
      {(data.liste ?? []).map(service => <div key={service.id} className="studio-row wz-service">
        <button type="button" className="studio-row-main" onClick={() => setOpen(open === service.id ? null : service.id)}>
          <strong>{service.bereit ? '🟢' : '⚪'} {service.name}</strong><span>{service.text} · {service.bereit ? 'Verbunden' : 'Optional – nicht verbunden'}</span></button>
        <div className="studio-row-tools">
          {service.anmelden && <button type="button" className="text-button" disabled={!service.felder.every(field => field.gesetzt)} title={service.felder.every(field => field.gesetzt) ? 'Google-Anmeldung im Browser öffnen' : 'Zuerst unter „Einrichten“ die Google-Zugangsdaten eintragen'} onClick={() => send('wz_google_anmelden', {})}>Bei Google anmelden</button>}
          {service.id !== 'sftp' && <button type="button" className="text-button" onClick={() => send('wz_dienst_testen', { id: service.id })}>Testen</button>}
          <button type="button" className="text-button" onClick={() => setOpen(open === service.id ? null : service.id)}>{open === service.id ? 'Schließen' : 'Einrichten'}</button>
        </div>
        {data.test?.id === service.id && <pre className="wz-pre wz-full">{data.test.ergebnis}</pre>}
        {open === service.id && <div className="wz-full studio-form">
          <p>So geht's:</p>
          <ol className="zugang-schritte">{service.hilfe.split(/\s*→\s*/).map(schritt => <li key={schritt}>{schritt}</li>)}</ol>
          {DIENST_LINKS[service.id] && <div className="studio-actions"><button type="button" className="secondary" onClick={() => oeffnen(DIENST_LINKS[service.id], service.name)}>Seite öffnen</button>
            <span className="wz-meta">Anmelden und Schlüssel erstellen machst du dort selbst.</span></div>}
          {service.felder.map(field => <label key={field.key}>{field.label}{field.gesetzt && <small> · hinterlegt</small>}
            <span className="studio-actions"><input type={/REGION|USER|PAGE_ID/.test(field.key) ? 'text' : 'password'} autoComplete="off" value={values[field.key] ?? ''}
              placeholder={field.gesetzt ? 'Neuen Wert einfügen …' : 'Hier einfügen …'} onChange={event => setValues({ ...values, [field.key]: event.target.value })} />
              <button type="button" className="secondary" disabled={!values[field.key]} onClick={() => { send('wz_dienst_zugang', { key: field.key, value: values[field.key] ?? '' }); setValues({ ...values, [field.key]: '' }) }}>Speichern</button>
              {field.gesetzt && <button type="button" className="text-button" onClick={() => confirm('Diesen Zugang entfernen?') && send('wz_dienst_zugang', { key: field.key, value: '' })}>Entfernen</button>}</span></label>)}
        </div>}
      </div>)}
    </div>
  </div>
}

// ---------------------------------------------------------------- E · Profile
function Profile({ wz, send }) {
  const data = wz.profile ?? {}
  const [name, setName] = useState('')
  useEffect(() => { send('wz_profile', {}) }, [])
  return <div className="wz">
    <p className="studio-empty">Ein Profil merkt sich Einsatzmodus, Persönlichkeit, KI-Modell, Feinabstimmung und Sprachen – z. B. „Arbeit“ und „Freizeit“. Mit einem Klick umschalten.</p>
    <form className="studio-actions" onSubmit={event => { event.preventDefault(); send('wz_profil_speichern', { name }); setName('') }}>
      <input className="wz-grow" value={name} onChange={event => setName(event.target.value)} placeholder="Name für die aktuelle Einstellung" />
      <button type="submit" className="secondary" disabled={!name.trim()}>Aktuelle Einstellung speichern</button></form>
    <div className="studio-list">{(data.liste ?? []).length === 0 && <p className="studio-empty">Noch keine Profile.</p>}
      {(data.liste ?? []).map(item => <div key={item.id} className="studio-row">
        <div className="studio-row-main"><strong>{item.name}</strong><span>Modus {item.modus} · {item.preset} · {item.modell || 'Standardmodell'} · Sprachen {(item.sprachen ?? []).join(', ')}</span></div>
        <div className="studio-row-tools"><button type="button" className="text-button" onClick={() => send('wz_profil_anwenden', { id: item.id })}>Aktivieren</button>
          <button type="button" className="text-button" onClick={() => confirm(`Profil „${item.name}“ löschen? (Zurückholen unter System › Papierkorb)`) && send('wz_profil_loeschen', { id: item.id })}>Löschen</button></div>
      </div>)}</div>
  </div>
}

// ---------------------------------------------------------------- E · Gesprächsordner
function Ordner({ wz, send, busy }) {
  const data = wz.ordner ?? {}
  const [name, setName] = useState('')
  const [shown, setShown] = useState('')
  const aktualisieren = () => send('wz_ordner', {})
  useEffect(() => { aktualisieren() }, [])
  const oeffnen = id => {
    if (send('studio_open', { conversation: id })) {
      dispatchEvent(new CustomEvent('solaris:navigate', { detail: { tab: 'hud' } }))
    }
  }
  const talks = (data.gespraeche ?? []).filter(item => !shown || (shown === '—' ? !data.zuordnung?.[item.id] : data.zuordnung?.[item.id] === shown))
  return <div className="wz">
    <form className="studio-actions" onSubmit={event => { event.preventDefault(); send('wz_ordner_anlegen', { name }); setName('') }}>
      <input className="wz-grow" value={name} onChange={event => setName(event.target.value)} placeholder="Neuer Ordner, z. B. Arbeit, Urlaub, Projekte" />
      <button type="submit" className="secondary" disabled={!name.trim()}>Anlegen</button></form>
    <div className="wz-chips">
      <button type="button" className="secondary" aria-pressed={!shown} onClick={() => setShown('')}>Alle</button>
      {(data.ordner ?? []).map(folder => <span key={folder} className="wz-chip-group"><button type="button" className="secondary" aria-pressed={shown === folder} onClick={() => setShown(folder)}>📁 {folder}</button>
        <button type="button" className="text-button" title="Ordner löschen (Gespräche bleiben erhalten)" onClick={() => confirm(`Ordner „${folder}“ löschen? Die Gespräche bleiben erhalten.`) && send('wz_ordner_loeschen', { name: folder })}>×</button></span>)}
      <button type="button" className="secondary" aria-pressed={shown === '—'} onClick={() => setShown('—')}>Ohne Ordner</button>
    </div>
    <div className="studio-list">{talks.length === 0 && <p className="studio-empty">Keine Gespräche in dieser Ansicht.</p>}
      {talks.map(item => <GespraechZeile key={item.id} item={item} busy={busy} send={send} oeffnen={oeffnen} aktualisieren={aktualisieren}>
        <select aria-label={'Ordner für ' + item.title} value={data.zuordnung?.[item.id] ?? ''}
          onChange={event => send('wz_ordner_zuordnen', { gespraech: item.id, ordner: event.target.value })}>
          <option value="">Ohne Ordner</option>{(data.ordner ?? []).map(folder => <option key={folder} value={folder}>{folder}</option>)}
        </select>
      </GespraechZeile>)}</div>
  </div>
}

// ---------------------------------------------------------------- E · Sicherung
function SicherungWiederherstellenDialog({ pfad, onClose, onRestore }) {
  const dialog = useRef(null)
  const [verbindungsfehler, setVerbindungsfehler] = useState(false)
  useEffect(() => {
    const element = dialog.current
    if (element && !element.open) element.showModal()
  }, [])

  const schliessen = () => {
    dialog.current.close()
    onClose()
  }

  const einspielen = () => {
    if (onRestore()) schliessen()
    else setVerbindungsfehler(true)
  }

  return <dialog ref={dialog} className="zj-modal wz-sicherung-dialog" aria-labelledby="wz-sicherung-titel"
    aria-describedby="wz-sicherung-hinweis" onCancel={event => {
      event.preventDefault()
      schliessen()
    }}>
    <h2 id="wz-sicherung-titel">Sicherung wiederherstellen?</h2>
    <p className="wz-sicherung-pfad">{pfad}</p>
    <p id="wz-sicherung-hinweis">
      Talos sichert zuerst deine aktuellen Daten. Danach überschreiben die Daten aus der ZIP die entsprechenden Einträge.
      Starte Talos nach der Erfolgsmeldung neu.
    </p>
    {verbindungsfehler && <p role="alert">Talos ist gerade nicht verbunden. Versuche es gleich noch einmal.</p>}
    <div className="studio-actions">
      <button type="button" className="secondary" autoFocus onClick={schliessen}>Abbrechen</button>
      <button type="button" className="zj-knopf" onClick={einspielen}>Sicherung einspielen</button>
    </div>
  </dialog>
}

function Sicherung({ wz, send }) {
  const data = wz.sicherung ?? {}
  const [secrets, setSecrets] = useState(false)
  const [path, setPath] = useState('')
  const [wiederherstellen, setWiederherstellen] = useState(null)
  useEffect(() => { send('wz_sicherungen', {}) }, [])
  return <div className="wz">
    <p className="studio-empty">Sichert Gespräche, Gedächtnis, Wissensarchiv, Stimmen-Einstellungen, Agenten und alle Einstellungen in eine ZIP-Datei (Dokumente\Solaris-Sicherungen). Die großen KI-Modelle werden nicht gesichert – die lädt der Installer neu.</p>
    <label className="wz-check"><input type="checkbox" checked={secrets} onChange={event => setSecrets(event.target.checked)} /> Zugangsdaten (API-Schlüssel) mitsichern – die ZIP dann gut aufbewahren</label>
    <div className="studio-actions"><button type="button" className="secondary" disabled={data.laeuft} onClick={() => send('wz_sichern', { zugaenge: secrets })}>{data.laeuft ? 'Sichert …' : 'Jetzt sichern'}</button></div>
    <h3 className="setup-subtitle">Vorhandene Sicherungen</h3>
    <div className="studio-list">{(data.liste ?? []).length === 0 && <p className="studio-empty">Noch keine Sicherungen.</p>}
      {(data.liste ?? []).map(item => <div key={item.pfad} className="studio-row">
        <div className="studio-row-main"><strong>{item.name}</strong><span>{size(item.groesse)} · {date(item.zeit)}</span></div>
        <div className="studio-row-tools"><button type="button" className="text-button" onClick={() => setWiederherstellen(item.pfad)}>Wiederherstellen</button>
          <button type="button" className="text-button" onClick={() => confirm('Diese Sicherung löschen? Sie kommt in den Papierkorb.') && send('wz_sicherung_loeschen', { pfad: item.pfad })}>Löschen</button></div>
      </div>)}</div>
    <form className="studio-actions" onSubmit={event => {
      event.preventDefault()
      if (path.trim()) setWiederherstellen(path.trim())
    }}>
      <input className="wz-grow" value={path} onChange={event => setPath(event.target.value)} placeholder="Andere Sicherung: vollständiger Pfad zur ZIP-Datei" />
      <button type="submit" className="secondary" disabled={!path.trim()}>Einspielen</button>
    </form>
    {wiederherstellen && <SicherungWiederherstellenDialog pfad={wiederherstellen}
      onClose={() => setWiederherstellen(null)}
      onRestore={() => send('wz_wiederherstellen', { pfad: wiederherstellen })} />}
  </div>
}

// ---------------------------------------------------------------- E · Oberflächensprache
export const UI_LANGUAGES = { de: 'Deutsch', en: 'English', fr: 'Français', es: 'Español', it: 'Italiano', nl: 'Nederlands', pl: 'Polski', pt: 'Português', tr: 'Türkçe', ru: 'Русский', uk: 'Українська', cs: 'Čeština', sv: 'Svenska', da: 'Dansk', no: 'Norsk', fi: 'Suomi', el: 'Ελληνικά', hu: 'Magyar', ro: 'Română', ar: 'العربية', zh: '中文', ja: '日本語', ko: '한국어', hi: 'हिन्दी' }
function Sprache({ wz, send }) {
  const current = wz.ui?.sprache ?? 'de'
  return <div className="wz">
    <p className="studio-empty">Die Sprache der Bedienoberfläche (Menüs, Knöpfe, Texte). Solaris übersetzt sie beim ersten Mal mit dem lokalen Modell und merkt sich das Ergebnis. Gespräche bleiben unverändert; die Sprache im Gespräch stellst du unter System › Sicherheit & Stimmerkennung › Sprachen ein.</p>
    <div className="wz-chips">{Object.entries(UI_LANGUAGES).map(([code, label]) => <button key={code} type="button" className="secondary" aria-pressed={current === code}
      onClick={() => send('wz_ui_sprache', { sprache: code })}>{label}</button>)}</div>
    {current !== 'de' && <p className="wz-meta">{Object.keys(wz.ui?.texte ?? {}).length} Texte übersetzt. Neue Texte werden beim Öffnen der Menüs automatisch nachübersetzt.</p>}
  </div>
}

// ---------------------------------------------------------------- Papierkorb von Solaris
const KIND = { gespraech: 'Gespräch', wissen: 'Wissensarchiv', agent: 'Agent', api: 'API-Befehl', profil: 'Profil', ordner: 'Gesprächsordner', kalender: 'Kalendernotiz', szene: 'Smart-Home-Szene', ablauf: 'Studio-Ablauf' }
function Papierkorb({ wz, send }) {
  const data = wz.papierkorb ?? {}
  useEffect(() => { send('wz_papierkorb', {}) }, [])
  return <div className="wz">
    <p className="studio-empty">Alles, was du in Solaris gelöscht hast – Gespräche aus dem Logbuch, Dokumente aus dem Wissensarchiv, Agenten, API-Befehle, Profile, Gesprächsordner und Kalendernotizen. Mit „Wiederherstellen“ ist es wieder da. Gelöschte Dateien findest du im Dateimanager unter „Papierkorb“.</p>
    <div className="studio-list">{(data.liste ?? []).length === 0 && <p className="studio-empty">Der Papierkorb ist leer.</p>}
      {(data.liste ?? []).map(item => <div key={item.id} className="studio-row">
        <div className="studio-row-main"><strong>{item.name}</strong><span>{KIND[item.art] ?? item.art} · gelöscht {date(item.zeit)}</span></div>
        <div className="studio-row-tools"><button type="button" className="text-button" onClick={() => send('wz_papierkorb_zurueck', { id: item.id })}>Wiederherstellen</button>
          <button type="button" className="text-button" onClick={() => confirm(`„${item.name}“ endgültig löschen?`) && send('wz_papierkorb_entfernen', { id: item.id })}>Endgültig löschen</button></div>
      </div>)}</div>
    {(data.liste ?? []).length > 0 && <div className="studio-actions"><button type="button" className="text-button" onClick={() => confirm('Papierkorb komplett leeren? Das lässt sich nicht rückgängig machen.') && send('wz_papierkorb_entfernen', {})}>Papierkorb leeren</button></div>}
  </div>
}

// ---------------------------------------------------------------- Smart Home
const HILFE = {
  ha: 'In Home Assistant unten links auf dein Profil › Sicherheit › „Langlebige Zugriffstoken“ › Token erstellen. Adresse z. B. http://homeassistant.local:8123',
  hue: 'Runden Knopf auf der Hue-Bridge drücken, dann innerhalb von 30 Sekunden „Koppeln“. Die IP findet Solaris meist selbst.',
  ikea: 'IP des Dirigera-Hubs eintragen (IKEA-App oder Router) › „Koppeln starten“ › Knopf hinten am Hub drücken › „Koppeln abschließen“.',
  shelly: 'Wird bei „Heimnetz durchsuchen“ automatisch gefunden. Sonst IP von Hand eintragen.',
  tasmota: 'Wird bei „Heimnetz durchsuchen“ automatisch gefunden. Sonst IP von Hand eintragen.',
  wiz: 'WiZ-Lampen werden automatisch gefunden (in der WiZ-App „Lokale Kommunikation“ einschalten).',
  kasa: 'Ältere TP-Link-Kasa-Steckdosen und -Lampen werden automatisch gefunden.',
  tapo: 'E-Mail und Kennwort des Tapo-Kontos eintragen, dann „Heimnetz durchsuchen“ (Tapo-Steckdosen und -Lampen).',
  fritz: 'FRITZ!DECT-Steckdosen und -Lampen über die FRITZ!Box. Benutzer anlegen unter System › FRITZ!Box-Benutzer mit Recht „Smart Home“.',
  govee: 'API-Schlüssel in der Govee-Home-App anfordern: Profil › Einstellungen › „Apply for API Key“. Läuft über die Govee-Cloud.',
  tuya: 'Tuya/Smart Life über die Tuya-Cloud (iot.tuya.com). Zugang wie unter Verbindungen › Online-Dienste.',
}
const NAMED = { rot: '#ff2020', orange: '#ff8010', gelb: '#ffd020', grün: '#20ff40', türkis: '#20e0e0', blau: '#2050ff', lila: '#9030ff', pink: '#ff40b0', weiß: '#ffffff' }

function Lampe({ g, send }) {
  const [hell, setHell] = useState(g.helligkeit ?? 100)
  const [temp, setTemp] = useState(g.farbtemp ?? 3000)
  useEffect(() => { if (g.helligkeit != null) setHell(g.helligkeit) }, [g.helligkeit])
  useEffect(() => { if (g.farbtemp) setTemp(g.farbtemp) }, [g.farbtemp])
  const setzen = werte => send('wz_smarthome_setzen', { id: g.id, werte })
  const [anpassen, setAnpassen] = useState(false)
  const [name, setName] = useState(g.name)
  const [raum, setRaum] = useState(g.raum === 'Ohne Raum' ? '' : g.raum)
  return <div className={'studio-row wz-lampe' + (g.an ? ' an' : '')} style={{ '--lampe': g.an ? (g.farbe ?? '#ffd27a') : 'transparent' }}>
    <div className="studio-row-main"><strong>{g.typ === 'licht' ? '💡' : '🔌'} {g.name}</strong>
      <span>{g.erreichbar ? (g.an ? 'An' : g.an === false ? 'Aus' : 'Zustand unbekannt') : 'Nicht erreichbar'} · {g.info}</span></div>
    <div className="studio-row-tools">
      <button type="button" className={g.an ? '' : 'secondary'} disabled={!g.erreichbar} aria-pressed={!!g.an}
        onClick={() => setzen({ an: !g.an })}>{g.an ? 'Ausschalten' : 'Einschalten'}</button>
      <button type="button" className="text-button" onClick={() => setAnpassen(!anpassen)}>Name & Raum</button>
    </div>
    {g.erreichbar && (g.kann.length > 0) && <div className="wz-full wz-regler">
      {g.kann.includes('dimmen') && <label>Helligkeit {hell} %<input type="range" min="1" max="100" value={hell}
        onChange={e => setHell(+e.target.value)} onPointerUp={() => setzen({ helligkeit: hell })} onKeyUp={() => setzen({ helligkeit: hell })} /></label>}
      {g.kann.includes('temp') && <label>Weißton {temp} K<input type="range" min="2200" max="6500" step="100" value={temp} className="wz-temp"
        onChange={e => setTemp(+e.target.value)} onPointerUp={() => setzen({ farbtemp: temp })} onKeyUp={() => setzen({ farbtemp: temp })} /></label>}
      {g.kann.includes('farbe') && <div className="wz-farben" role="group" aria-label="Farbe">
        {Object.entries(NAMED).map(([n, f]) => <button key={n} type="button" title={n} aria-label={n} style={{ background: f }} onClick={() => setzen({ farbe: f })} />)}
        <input type="color" aria-label="Eigene Farbe" value={g.farbe ?? '#ffffff'} onChange={e => setzen({ farbe: e.target.value })} /></div>}
    </div>}
    {anpassen && <div className="wz-full studio-form">
      <label>Name<input value={name} onChange={e => setName(e.target.value)} /></label>
      <label>Raum<input value={raum} list="wz-raeume" placeholder="z. B. Wohnzimmer" onChange={e => setRaum(e.target.value)} /></label>
      <div className="studio-actions"><button type="button" onClick={() => { send('wz_smarthome_anpassen', { id: g.id, name, raum }); setAnpassen(false) }}>Speichern</button>
        <button type="button" className="text-button" onClick={() => confirm(`„${g.name}“ ausblenden? (Unter Einrichten wieder einblendbar)`) && send('wz_smarthome_anpassen', { id: g.id, versteckt: true })}>Ausblenden</button></div>
    </div>}
  </div>
}

function SmartHome({ wz, send }) {
  const data = wz.smarthome ?? {}
  const [teil, setTeil] = useState('geraete')
  const [szene, setSzene] = useState('')
  const [szeneRaum, setSzeneRaum] = useState('')
  const [werte, setWerte] = useState({})
  const [offen, setOffen] = useState(null)
  useEffect(() => { send('wz_smarthome', { neu: true }) }, [])
  const geraete = data.geraete ?? []
  const raeume = [...new Set(geraete.map(g => g.raum))]
  const bereit = (data.anbieter ?? []).filter(a => a.bereit)
  return <div className="wz">
    <datalist id="wz-raeume">{raeume.filter(r => r !== 'Ohne Raum').map(r => <option key={r} value={r} />)}</datalist>
    <div className="studio-actions" role="tablist" aria-label="Smart Home">
      {[['geraete', `Geräte (${geraete.length})`], ['szenen', `Szenen (${(data.szenen ?? []).length})`], ['einrichten', `Einrichten (${bereit.length}/${(data.anbieter ?? []).length})`]].map(([id, label]) =>
        <button key={id} type="button" role="tab" aria-selected={teil === id} className={teil === id ? '' : 'secondary'} onClick={() => setTeil(id)}>{label}</button>)}
      <button type="button" className="text-button" onClick={() => send('wz_smarthome', { neu: true })}>Aktualisieren</button>
    </div>
    {teil === 'geraete' && <>
      {!geraete.length && <p className="studio-empty">Noch keine Geräte. Unter „Einrichten“ dein System verbinden oder „Heimnetz durchsuchen“. Danach kannst du auch einfach sagen: „Mach das Licht im Wohnzimmer blau“.</p>}
      {raeume.map(raum => <section key={raum} className="wz-raum">
        <h4>{raum}<span className="studio-actions">
          <button type="button" className="text-button" onClick={() => send('wz_smarthome_alle', { raum, an: true })}>Alle an</button>
          <button type="button" className="text-button" onClick={() => send('wz_smarthome_alle', { raum, an: false })}>Alle aus</button></span></h4>
        <div className="studio-list">{geraete.filter(g => g.raum === raum).map(g => <Lampe key={g.id} g={g} send={send} />)}</div>
      </section>)}
      {geraete.length > 0 && <div className="studio-actions"><button type="button" className="secondary" onClick={() => send('wz_smarthome_alle', { an: false })}>Alles aus</button></div>}
    </>}
    {teil === 'szenen' && <>
      <p className="studio-empty">Eine Szene merkt sich, wie die Lampen gerade eingestellt sind. Später reicht ein Klick oder „Solaris, Szene Filmabend“.</p>
      <div className="studio-form"><label>Name der Szene<input value={szene} placeholder="z. B. Filmabend" onChange={e => setSzene(e.target.value)} /></label>
        <label>Nur ein Raum (optional)<select value={szeneRaum} onChange={e => setSzeneRaum(e.target.value)}><option value="">Alle Räume</option>
          {raeume.map(r => <option key={r}>{r}</option>)}</select></label>
        <div className="studio-actions"><button type="button" disabled={!szene.trim()} onClick={() => { send('wz_smarthome_szene_speichern', { name: szene, raum: szeneRaum }); setSzene('') }}>Aktuellen Zustand als Szene speichern</button></div></div>
      <div className="studio-list">{(data.szenen ?? []).map(s => <div key={s.id} className="studio-row">
        <div className="studio-row-main"><strong>🎬 {s.name}</strong><span>{s.anzahl} Geräte</span></div>
        <div className="studio-row-tools"><button type="button" onClick={() => send('wz_smarthome_szene', { id: s.id })}>Aktivieren</button>
          <button type="button" className="text-button" onClick={() => confirm(`Szene „${s.name}“ löschen? (Landet im Papierkorb)`) && send('wz_smarthome_szene_loeschen', { id: s.id })}>Löschen</button></div>
      </div>)}</div>
    </>}
    {teil === 'einrichten' && <>
      <div className="studio-actions"><button type="button" disabled={data.suche != null} onClick={() => send('wz_smarthome_suchen', {})}>
        {data.suche != null ? `Suche läuft … ${data.suche} %` : 'Heimnetz durchsuchen'}</button>
        <span className="wz-meta">Findet Shelly, Tasmota, WiZ, Kasa und Tapo automatisch.</span></div>
      <div className="studio-list wz-services">{(data.anbieter ?? []).map(a => <div key={a.id} className="studio-row wz-service">
        <button type="button" className="studio-row-main" onClick={() => setOffen(offen === a.id ? null : a.id)}>
          <strong>{a.bereit ? (a.fehler ? '🟠' : '🟢') : '⚪'} {a.name}</strong>
          <span>{a.fehler ? 'Problem: ' + a.fehler : a.bereit ? 'Verbunden' : 'Optional – nur nötig, wenn du dieses System hast'}{a.ips?.length ? ` · ${a.ips.length} Gerät(e)` : ''}</span></button>
        <div className="studio-row-tools"><button type="button" className="text-button" onClick={() => setOffen(offen === a.id ? null : a.id)}>{offen === a.id ? 'Schließen' : 'Einrichten'}</button></div>
        {offen === a.id && <div className="wz-full studio-form">
          <p className="wz-meta">{HILFE[a.id]}</p>
          {a.felder.map(f => <label key={f.key}>{f.label}{f.gesetzt && <small> · hinterlegt</small>}
            <span className="studio-actions"><input type={/PASSWORD|TOKEN|KEY|SECRET/.test(f.key) ? 'password' : 'text'} autoComplete="off" value={werte[f.key] ?? ''}
              placeholder={f.gesetzt ? 'Neuen Wert einfügen …' : 'Hier einfügen …'} onChange={e => setWerte({ ...werte, [f.key]: e.target.value })} />
              <button type="button" className="secondary" disabled={!werte[f.key]} onClick={() => { send('wz_smarthome_zugang', { key: f.key, value: werte[f.key] }); setWerte({ ...werte, [f.key]: '' }) }}>Speichern</button>
              {f.gesetzt && <button type="button" className="text-button" onClick={() => confirm('Diesen Eintrag entfernen?') && send('wz_smarthome_zugang', { key: f.key, value: '' })}>Entfernen</button>}</span></label>)}
          {a.id === 'hue' && <div className="studio-actions"><button type="button" onClick={() => send('wz_smarthome_koppeln', { anbieter: 'hue', ip: werte.hue_ip ?? '' })}>Koppeln</button>
            <input placeholder="IP (leer = automatisch)" value={werte.hue_ip ?? ''} onChange={e => setWerte({ ...werte, hue_ip: e.target.value })} /></div>}
          {a.id === 'ikea' && <div className="studio-actions"><input placeholder="IP des Hubs" value={werte.ikea_ip ?? ''} onChange={e => setWerte({ ...werte, ikea_ip: e.target.value })} />
            <button type="button" onClick={() => send('wz_smarthome_koppeln', { anbieter: 'ikea', ip: werte.ikea_ip ?? '' })}>Koppeln starten</button>
            <button type="button" className="secondary" onClick={() => send('wz_smarthome_koppeln', { anbieter: 'ikea', schritt: 'ende' })}>Koppeln abschließen</button></div>}
          {a.ips && <>
            {a.ips.map(ip => <div key={ip} className="studio-actions"><span className="wz-meta">{ip}</span>
              <button type="button" className="text-button" onClick={() => confirm(`${ip} entfernen?`) && send('wz_smarthome_ip', { anbieter: a.id, ip, entfernen: true })}>Entfernen</button></div>)}
            <div className="studio-actions"><input placeholder="IP von Hand, z. B. 192.168.178.40" value={werte['ip_' + a.id] ?? ''} onChange={e => setWerte({ ...werte, ['ip_' + a.id]: e.target.value })} />
              <button type="button" className="secondary" disabled={!werte['ip_' + a.id]} onClick={() => { send('wz_smarthome_ip', { anbieter: a.id, ip: werte['ip_' + a.id] }); setWerte({ ...werte, ['ip_' + a.id]: '' }) }}>Hinzufügen</button></div>
          </>}
        </div>}
      </div>)}</div>
      <div className="studio-actions"><button type="button" className="text-button" onClick={() => send('wz_smarthome_einblenden', {})}>Ausgeblendete Geräte wieder einblenden</button></div>
    </>}
  </div>
}

// ---------------------------------------------------------------- Sprachbefehle (Übersicht zum Nachschlagen)
const SPRACHBEFEHLE = [
  ['Solaris bedienen', 'Öffnen, wechseln und Hilfe', ['Öffne Smart Home', 'Öffne den Kalender', 'Neues Gespräch', 'Was kann ich sagen?', 'Stopp (unterbricht die Sprachausgabe)']],
  ['Not-Halt, Routinen & Sicherheit', 'Alles anhalten, mehrere Befehle auf ein Wort, festlegen was Solaris darf', ['Not-Halt (hält alles Automatische an)', 'Alles stopp', 'Not-Halt aufheben', 'Feierabend (startet die Routine „Feierabend“)', 'Starte den Gaming-Modus', 'Lege Routine Kino an: Lautstärke auf 60 Prozent, öffne Netflix', 'Öffne Routinen', 'Öffne Sicherheit (Risikostufen und Protokoll)']],
  ['Diktieren', 'Rechte Strg-Taste halten, sprechen, loslassen – der Text erscheint im aktiven Programm (Taste wählbar unter Stimme & Sicherheit)', ['… Satz diktieren … neue Zeile … weiter diktieren', '… neuer Absatz …', 'Öffne Diktieren (Einstellungen)']],
  ['Zuhause', 'Licht, Steckdosen und Szenen', ['Mach das Licht im Wohnzimmer an', 'Licht auf 50 Prozent', 'Licht in Blau', 'Szene Abend', 'Alles aus']],
  ['Alltag', 'Timer, Termine, Tagesablauf', ['Stell einen Timer auf 10 Minuten', 'Erinnere mich um 18 Uhr an das Essen', 'Guten Morgen (Tagesüberblick)', 'Gute Nacht (Schlafmodus)']],
  ['Programme & Ordner', 'Jedes installierte Programm – Solaris sucht im Startmenü', ['Öffne den Explorer', 'Starte OBS', 'Öffne Steam', 'Öffne Downloads', 'Öffne Laufwerk E', 'Öffne den Editor vom PC', 'Öffne Bluetooth']],
  ['Internet', 'Webseiten und Suchen im Browser', ['Öffne YouTube', 'Öffne google.de', 'Google nach Wetter Berlin', 'Suche auf YouTube nach Katzenvideos', 'Suche auf Amazon nach Kopfhörern']],
  ['Lautstärke & Musik', 'Gilt für das, was gerade läuft', ['Lauter', 'Viel leiser', 'Lautstärke auf 30', 'Ton aus', 'Musik pausieren', 'Musik weiter', 'Nächstes Lied', 'Vorheriges Lied']],
  ['Fenster', 'Programme nach vorne holen oder ordnen', ['Wechsle zu Chrome', 'Hol Spotify nach vorne', 'Minimiere Firefox', 'Maximiere Chrome', 'Schließe Notepad', 'Zeig den Desktop', 'Alle Fenster wiederherstellen']],
  ['PC & System', 'Mit ✓ gekennzeichnet: Solaris fragt vorher nach Freigabe', ['Mach einen Screenshot', 'Wie viel Speicher ist frei?', 'Bildschirm aus', 'Sperre den PC', 'Beende Steam ✓', 'Leere den Papierkorb ✓', 'Starte den PC neu ✓', 'PC herunterfahren ✓', 'Leg den PC schlafen ✓', 'Neustart abbrechen']],
]

const STUFEN = ['sicher', 'hinweis', 'fragen', 'verboten']
const STUFEN_TEXT = { sicher: 'Sicher', hinweis: 'Hinweis', fragen: 'Fragen', verboten: 'Verboten' }
const ERGEBNIS_TEXT = { ausgefuehrt: 'ausgeführt', hinweis: 'ohne Nachfrage', erteilt: 'freigegeben', abgelehnt: 'abgelehnt', blockiert: 'blockiert' }
const MODUS_TEXT = { fragen: 'Immer fragen', faehigkeiten: 'Nach Risikostufen', alles: 'Alles automatisch (außer PC ein/aus)' }
const RISKANT = new Set(['pc_ein_aus', 'dateien', 'code', 'senden', 'maus_tastatur', 'browser'])

function Sicherheit({ wz, send }) {
  const d = wz.sicherheit ?? {}
  useEffect(() => { send('wz_sicherheit', {}) }, [])
  return <div className="wz sicherheit">
    <p className="studio-empty">Hier legst du fest, was Solaris ohne Rückfrage darf. <strong>Sicher</strong> = einfach ausführen ·
      <strong> Hinweis</strong> = ausführen und kurz anzeigen · <strong>Fragen</strong> = erst nach deiner Freigabe ·
      <strong> Verboten</strong> = nie ausführen. Alles außer „Sicher“ landet unten im Protokoll.</p>
    <p className="wz-meta">Hauptschalter „Freigabe“ unten in der Befehlsleiste: <strong>{MODUS_TEXT[d.modus] ?? '…'}</strong>
      {d.modus === 'fragen' && ' – alles, was nicht verboten ist, braucht gerade eine Freigabe.'}
      {d.modus === 'alles' && ' – „Fragen“ wird gerade zu „Hinweis“, nur PC ein/aus fragt weiter.'}</p>
    <div className="sicherheit-gruppen">
      {(d.gruppen ?? []).map(g => <div key={g.id} className="sicherheit-gruppe">
        <div className="sicherheit-text"><strong>{g.name}</strong><span>{g.beschreibung}</span>
          {g.wirksam !== g.stufe && <small>Gilt jetzt: {STUFEN_TEXT[g.wirksam]} (wegen Hauptschalter)</small>}
          {RISKANT.has(g.id) && ['sicher', 'hinweis'].includes(g.stufe) && <small className="sicherheit-warnung">⚠ Läuft ohne Rückfrage – nur wenn du dir sicher bist.</small>}
        </div>
        <div className="sicherheit-stufen" role="group" aria-label={'Stufe für ' + g.name}>
          {STUFEN.map(stufe => <button type="button" key={stufe} className="secondary" data-stufe={stufe} aria-pressed={g.stufe === stufe}
            disabled={g.erlaubt && !g.erlaubt.includes(stufe)}
            title={g.erlaubt && !g.erlaubt.includes(stufe) ? 'Aus Sicherheitsgründen nicht möglich – fragt immer nach' : stufe === g.standard ? 'Standard' : undefined}
            onClick={() => send('wz_sicherheit_setzen', { gruppe: g.id, stufe })}>{STUFEN_TEXT[stufe]}{stufe === g.standard ? ' ·' : ''}</button>)}
        </div>
      </div>)}
    </div>
    <div className="studio-actions">
      <button type="button" className="secondary" onClick={() => send('wz_sicherheit_zuruecksetzen', {})}>Alle auf Standard (·)</button>
    </div>
    <h3 className="sicherheit-titel">Protokoll</h3>
    <div className="studio-actions">
      <button type="button" className="secondary" onClick={() => send('wz_sicherheit', {})}>Aktualisieren</button>
      {!!d.protokoll?.length && <button type="button" className="secondary" onClick={() => send('wz_sicherheit_protokoll_leeren', {})}>Protokoll leeren</button>}
    </div>
    <ul className="sicherheit-protokoll">
      {(d.protokoll ?? []).map((e, i) => <li key={e.id ?? `${e.zeit}-${e.aktion}-${i}`} data-ergebnis={e.ergebnis}>
        <time>{new Date(e.zeit * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })}</time>
        <span className="sicherheit-aktion">{e.aktion}</span><span className="wz-meta">{e.gruppe_name}{e.quelle !== 'Solaris' ? ' · ' + e.quelle : ''}</span>
        <b>{ERGEBNIS_TEXT[e.ergebnis] ?? e.ergebnis}</b>
      </li>)}
      {!d.protokoll?.length && <li className="studio-empty">Noch keine Einträge.</li>}
    </ul>
  </div>
}

function Sprachbefehle() {
  const [filter, setFilter] = useState('')
  const suche = filter.trim().toLocaleLowerCase('de')
  const gruppen = SPRACHBEFEHLE.map(([titel, info, beispiele]) => [titel, info,
    suche ? beispiele.filter(text => (titel + ' ' + text).toLocaleLowerCase('de').includes(suche)) : beispiele])
    .filter(([, , beispiele]) => beispiele.length)
  return <section className="studio-section sprachbefehle">
    <p className="studio-empty">Einfach ganz normal sagen oder unten eintippen – auswendig lernen musst du nichts. Solaris versteht viele Varianten.
      Was hier nicht steht, beantwortet die KI wie gewohnt. Tipp: Den Namen von Solaris davor sagen, wenn „Always Listening“ aus ist.</p>
    <input type="search" className="sprachbefehle-suche" placeholder="Befehl suchen, z. B. Musik, Fenster, Licht …" value={filter}
      onChange={event => setFilter(event.target.value)} aria-label="Sprachbefehle durchsuchen" />
    <div className="sprachbefehle-gruppen">
      {gruppen.map(([titel, info, beispiele]) => <div key={titel} className="sprachbefehle-gruppe">
        <h3>{titel}</h3>
        <p>{info}</p>
        <ul>{beispiele.map(text => <li key={text}>„{text.replace(' ✓', '')}“{text.endsWith('✓') && <span title="Fragt vorher nach Freigabe"> ✓</span>}</li>)}</ul>
      </div>)}
      {!gruppen.length && <p className="studio-empty">Nichts gefunden – einfach trotzdem ausprobieren, oft klappt es.</p>}
    </div>
  </section>
}

export default function WerkzeugPanel({ section, wz, send, busy, entwicklerModus }) {
  wz = wz ?? {}
  return <>
    {section === 'dateien' && <Dateien wz={wz} send={send} />}
    {section === 'editor' && <Editor wz={wz} send={send} />}
    {section === 'terminal' && <Terminal wz={wz} send={send} />}
    {section === 'browser' && <Browser wz={wz} send={send} />}
    {section === 'canvas' && <Canvas wz={wz} send={send} />}
    {section === 'player' && <Player wz={wz} />}
    {section === 'transkript' && <Transkript wz={wz} send={send} />}
    {section === 'kalender' && <Kalender wz={wz} send={send} />}
    {section === 'agenten' && <Agenten wz={wz} send={send} />}
    {section === 'apis' && <Apis wz={wz} send={send} />}
    {section === 'dienste' && <Dienste wz={wz} send={send} />}
    {section === 'bedeutung' && <Bedeutung wz={wz} send={send} />}
    {section === 'profile' && <Profile wz={wz} send={send} />}
    {section === 'ordner' && <Ordner wz={wz} send={send} busy={busy} />}
    {section === 'sicherung' && <Sicherung wz={wz} send={send} />}
    {section === 'sprache' && <Sprache wz={wz} send={send} />}
    {section === 'papierkorb' && <Papierkorb wz={wz} send={send} />}
    {section === 'smarthome' && <SmartHome wz={wz} send={send} />}
    {section === 'uebersicht' && <Uebersicht wz={wz} send={send} entwicklerModus={entwicklerModus} />}
    {section === 'sprachbefehle' && <Sprachbefehle />}
    {section === 'sicherheit' && <Sicherheit wz={wz} send={send} />}
  </>
}

// ---------------------------------------------------------------- Oberflächen-Übersetzung
// Übersetzt sichtbare Texte der Oberfläche (nicht die Gespräche) und merkt sich die Originale.
const SKIP = 'textarea, input, select, pre, code, script, style, [contenteditable], [data-no-translate], .console-log, .studio-row-main span, .wz-reader, .wz-terminal, .wz-pre'
export function useUiSprache(ui, send) {
  const originals = useRef(new WeakMap())
  const pending = useRef(new Set())
  const timer = useRef(null)
  const language = ui?.sprache ?? 'de'
  const texts = ui?.texte ?? {}
  useEffect(() => {
    const root = document.getElementById('root') ?? document.body
    if (language === 'de') {
      // Deutsch: nur einmal die Originale zurückholen, danach nichts mehr überwachen (spart Leistung)
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const original = originals.current.get(node)
        if (original !== undefined && node.nodeValue !== original) node.nodeValue = original
      }
      return
    }
    const apply = () => {
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        if (!node.parentElement || node.parentElement.closest(SKIP)) continue
        const known = originals.current.get(node)
        const original = known ?? node.nodeValue
        const key = original.trim()
        if (!key || key.length < 2 || !/[A-Za-zÄÖÜäöüß]{2}/.test(key)) continue
        if (language === 'de') { if (known !== undefined && node.nodeValue !== original) node.nodeValue = original; continue }
        if (texts[key]) {
          if (known === undefined) originals.current.set(node, original)
          const translated = original.replace(key, texts[key])
          if (node.nodeValue !== translated) node.nodeValue = translated
        } else if (key.length <= 300) pending.current.add(key)
      }
      if (language !== 'de' && pending.current.size) {
        clearTimeout(timer.current)
        timer.current = setTimeout(() => {
          const batch = [...pending.current].slice(0, 100)
          batch.forEach(item => pending.current.delete(item))
          send('wz_ui_uebersetzen', { sprache: language, texte: batch })
        }, 900)
      }
    }
    apply()
    // Änderungen gebündelt höchstens alle 400 ms übersetzen – die Oberfläche bleibt flüssig
    let waiting = null
    const observer = new MutationObserver(() => {
      if (waiting) return
      waiting = setTimeout(() => { waiting = null; observer.disconnect(); apply(); observer.observe(root, { childList: true, subtree: true, characterData: true }) }, 400)
    })
    observer.observe(root, { childList: true, subtree: true, characterData: true })
    return () => { observer.disconnect(); clearTimeout(timer.current); clearTimeout(waiting) }
  }, [language, texts])
}

// ---------------------------------------------------------------- Update von GitHub
function UpdateFortschritt({ u }) {
  return <div className="wz-update-lauf" role="status">
    <div className="wz-update-balken"><i style={{ width: `${u.laeuft ?? 0}%` }} /></div>
    <span>{u.schritt ?? 'Bitte warten …'} · {u.laeuft ?? 0} %</span>
  </div>
}

function UpdateErgebnis({ u, send }) {
  const f = u.fertig
  if (!f) return null
  if (f.angekommen) return <p className="wz-update-ok">Update erfolgreich – Solaris ist jetzt aktuell (Version {f.version}).</p>
  if (f.ohne) return <p className="wz-update-ok">Alles schon auf dem neuesten Stand – es musste nichts geändert werden.</p>
  return <>
    <p className="wz-update-ok">{f.zurueck ? `Das letzte Update wurde rückgängig gemacht (zurück auf Version ${f.version}).`
      : `Update auf Version ${f.version} installiert (${f.dateien} Dateien).`}</p>
    {f.hinweise?.map(h => <p key={h} className="wz-meta">{h}</p>)}
    <p><strong>Bitte Solaris neu starten, damit die Änderungen wirksam werden.</strong></p>
    <div className="studio-actions"><button type="button" onClick={() => send('wz_update_neustart', {})}>Jetzt neu starten</button></div>
  </>
}

export function UpdateFenster({ wz, send }) {
  const u = wz.update ?? {}
  if (!u.fenster) return null
  const schliessen = () => send('wz_update_ueberspringen', {})
  return <div className="zj-modal-hintergrund" role="presentation">
    <section className="zj-modal wz-update-fenster" role="dialog" aria-modal="true" aria-labelledby="wz-update-titel">
      <h2 id="wz-update-titel">{u.fertig?.angekommen ? 'Update abgeschlossen' : u.fertig ? 'Update installiert' : 'Update verfügbar'}</h2>
      {!u.fertig && u.laeuft == null && <>
        <p>Version <strong>{u.neu}</strong> ist auf GitHub verfügbar. Du hast Version {u.aktuell}.{u.datum ? ` Veröffentlicht am ${u.datum}.` : ''}</p>
        {!!u.hinweise?.length && <ul>{u.hinweise.map(h => <li key={h}>{h}</li>)}</ul>}
        <p className="wz-meta">Vor dem Update wird alles gesichert – unter Einstellungen › Update kannst du es jederzeit rückgängig machen.
          Deine Daten, Gespräche und Einstellungen bleiben unverändert.</p>
        <div className="studio-actions">
          <button type="button" className="zj-knopf" autoFocus onClick={() => send('wz_update_ausfuehren', { version: u.neu })}>Update ausführen</button>
          <button type="button" className="secondary" onClick={schliessen}>Überspringen</button>
        </div>
      </>}
      {u.laeuft != null && <UpdateFortschritt u={u} />}
      {u.fehler && <p className="wz-update-fehler" role="alert">{u.fehler}</p>}
      <UpdateErgebnis u={u} send={send} />
      {(u.fertig?.angekommen || u.fehler || (u.fertig && !u.fertig.dateien && !u.fertig.zurueck)) &&
        <div className="studio-actions"><button type="button" className="secondary" onClick={schliessen}>Schließen</button></div>}
      {u.fertig && !u.fertig.angekommen && !u.fertig.ohne && <div className="studio-actions">
        <button type="button" className="text-button" onClick={schliessen}>Später neu starten</button></div>}
    </section>
  </div>
}

export function UpdatePanel({ wz, send }) {
  const u = wz.update ?? {}
  const [token, setToken] = useState('')
  useEffect(() => { send('wz_update_status', {}) }, [])
  return <div className="wz">
    <p>Installierte Version: <strong>{u.aktuell ?? '…'}</strong>{u.datum ? ` vom ${u.datum}` : ''}</p>
    <div className="studio-actions">
      <button type="button" disabled={u.pruefung || u.laeuft != null} onClick={() => send('wz_update_pruefen', {})}>
        {u.pruefung ? 'Prüfe GitHub …' : 'Jetzt nach Updates suchen'}</button>
      {u.verfuegbar && u.laeuft == null && <button type="button" onClick={() => send('wz_update_ausfuehren', { version: u.neu })}>
        Update auf Version {u.neu} ausführen</button>}
    </div>
    {u.geprueft && !u.verfuegbar && !u.fehler && !u.fertig && <p className="wz-update-ok">Solaris ist aktuell.</p>}
    {u.verfuegbar && u.laeuft == null && <p>Neue Version <strong>{u.neu}</strong> verfügbar{u.datum ? ` (vom ${u.datum})` : ''}.</p>}
    {!!u.hinweise?.length && u.verfuegbar && <ul>{u.hinweise.map(h => <li key={h}>{h}</li>)}</ul>}
    {u.laeuft != null && <UpdateFortschritt u={u} />}
    {u.fehler && <p className="wz-update-fehler" role="alert">{u.fehler}</p>}
    <UpdateErgebnis u={u} send={send} />
    {u.zurueck && u.laeuft == null && <div className="studio-row">
      <div className="studio-row-main"><strong>Letztes Update rückgängig machen</strong>
        <span>Von Version {u.zurueck.von} auf {u.zurueck.nach}{u.zurueck.datum ? ` · ${u.zurueck.datum}` : ''}</span></div>
      <div className="studio-row-tools"><button type="button" className="secondary"
        onClick={() => confirm(`Zurück auf Version ${u.zurueck.von}? Danach bitte neu starten.`) && send('wz_update_rueckgaengig', {})}>Rückgängig</button></div>
    </div>}
    <details className="wz-update-zugang">
      <summary>GitHub-Zugang {u.token ? '· hinterlegt' : '· nur für private Repositorys nötig'}</summary>
      <p className="wz-meta">Solange das Repository privat ist, braucht die Update-Prüfung einen GitHub-Token mit Lesezugriff
        (github.com › Settings › Developer settings › Fine-grained tokens › Repository „Contents: Read“). Er bleibt nur auf diesem PC.</p>
      <div className="studio-actions"><input type="password" autoComplete="off" value={token} placeholder={u.token ? 'Neuen Token eingeben …' : 'github_pat_…'}
        onChange={e => setToken(e.target.value)} aria-label="GitHub-Token" />
        <button type="button" className="secondary" disabled={!token} onClick={() => { send('wz_update_zugang', { value: token }); setToken('') }}>Speichern</button>
        {u.token && <button type="button" className="text-button" onClick={() => confirm('GitHub-Token entfernen?') && send('wz_update_zugang', { value: '' })}>Entfernen</button>}</div>
    </details>
    <p className="wz-meta">Beim Start prüft Solaris automatisch, ob es ein Update gibt. Du kannst auch sagen: „Such nach Updates“.</p>
  </div>
}

// ---------------------------------------------------------------- Übersicht: Was ist aktiv?
const GEHIRN = { ollama: 'Ollama (lokal)', gemini: 'Google Gemini', groq: 'Groq', openrouter: 'OpenRouter', openai: 'OpenAI', anthropic: 'Claude' }
const AMPEL = { gruen: ['🟢', 'Aktiv'], orange: ['🟠', 'Achtung'], rot: ['🔴', 'Problem'], grau: ['⚪', 'Optional'] }
const ziel = (tab, section) => () => dispatchEvent(new CustomEvent('solaris:navigate', { detail: { tab, section } }))

function uebersichtGruppen(d) {
  const gruppen = []
  const zugang = Object.fromEntries((d.zugaenge ?? []).map(z => [z.key, z]))
  const tests = d.tests ?? {}
  const datum = sekunden => new Date(sekunden * 1000).toLocaleDateString('de-DE')
  // Solaris selbst
  const selbst = (d.diagnose?.checks ?? []).map(c => ({ name: c.text, ampel: c.ok ? 'gruen' : 'orange', text: c.ok ? 'Bereit' : 'Bitte prüfen – Details im Startbericht' }))
  const u = d.update ?? {}
  selbst.push(u.verfuegbar ? { name: 'Version', ampel: 'orange', text: `Version ${u.aktuell} – Update auf ${u.neu} verfügbar`, los: ziel('settings', 'update'), knopf: 'Zum Update' }
    : { name: 'Version', ampel: u.neu ? 'gruen' : 'grau', text: `Version ${u.aktuell ?? '?'}${u.neu ? ' – aktuell' : ' – Update-Prüfung noch nicht gelaufen'}`, los: ziel('settings', 'update'), knopf: 'Öffnen' })
  selbst.push(d.sicherung ? { name: 'Sicherung', ampel: 'gruen', text: `Letzte Sicherung am ${datum(d.sicherung)}`, los: ziel('studio', 'sicherung'), knopf: 'Öffnen' }
    : { name: 'Sicherung', ampel: 'grau', text: 'Noch keine Sicherung – empfohlen, geht mit einem Klick', los: ziel('studio', 'sicherung'), knopf: 'Sichern' })
  gruppen.push({ name: 'Solaris selbst', zeilen: selbst, notizen: d.diagnose?.notes })
  // Gehirn
  const g = d.gehirn ?? {}
  const gehirn = [{ name: 'Gerade aktiv', ampel: g.grund ? 'orange' : g.aktiv ? 'gruen' : 'grau',
    text: g.aktiv ? `${GEHIRN[g.aktiv] ?? g.aktiv}${g.modell ? ' · ' + g.modell : ''}${g.grund ? ' – ' + g.grund : ''}` : 'Noch keine Antwort gegeben', los: ziel('settings', 'model'), knopf: 'Wechseln' }]
  for (const [key, id] of [['GEMINI_API_KEY', 'gemini'], ['GROQ_API_KEY', 'groq'], ['OPENROUTER_API_KEY', 'openrouter'], ['ANTHROPIC_API_KEY', 'anthropic'], ['OPENAI_CHAT_MODEL', 'openai']]) {
    const gesetzt = zugang[key]?.set
    gehirn.push({ name: GEHIRN[id], ampel: gesetzt ? 'gruen' : 'grau',
      text: gesetzt ? ((g.verfuegbar ?? []).includes(id) ? 'Eingerichtet und auswählbar' : 'Eingerichtet – nach Neustart auswählbar') : 'Optional – nicht eingerichtet',
      los: ziel('studio', 'access'), knopf: gesetzt ? 'Ändern' : 'Einrichten' })
  }
  gruppen.push({ name: 'KI-Gehirn', zeilen: gehirn })
  // Zugänge nach Themen
  for (const gruppe of GRUPPEN.filter(x => !['ki', 'konten', 'zuhause'].includes(x.id))) {
    const zeilen = Object.entries(ZUGAENGE).filter(([key, info]) => info.gruppe === gruppe.id && zugang[key] && !['OPENAI_CHAT_MODEL', 'ANTHROPIC_CHAT_MODEL'].includes(key))
      .map(([key, info]) => ({ name: info.name, ampel: zugang[key].set ? 'gruen' : 'grau', text: zugang[key].set ? 'Eingerichtet' : 'Optional – nicht eingerichtet',
        los: ziel('studio', 'access'), knopf: zugang[key].set ? 'Ändern' : 'Einrichten' }))
    if (zeilen.length) gruppen.push({ name: gruppe.name, zeilen })
  }
  // Online-Konten
  gruppen.push({ name: 'Online-Konten', zeilen: (d.dienste ?? []).filter(x => x.id !== 'sftp').map(x => {
    const t = tests[x.id]
    return { name: x.name, ampel: !x.bereit ? 'grau' : t ? (t.ok ? 'gruen' : 'rot') : 'gruen',
      text: !x.bereit ? 'Optional – nicht verbunden' : t ? (t.ok ? 'Verbunden – Test erfolgreich' : 'Test fehlgeschlagen: ' + t.text.replace(/^Fehler:\s*/, '')) : 'Verbunden',
      los: ziel('studio', 'dienste'), knopf: x.bereit ? 'Öffnen' : 'Einrichten' }
  }) })
  // Smart Home
  const sh = d.smarthome ?? {}
  const aktiveSysteme = (sh.anbieter ?? []).filter(a => a.bereit)
  const zuhause = aktiveSysteme.map(a => ({ name: a.name, ampel: a.fehler ? 'rot' : 'gruen', text: a.fehler ? 'Problem: ' + a.fehler : 'Verbunden',
    los: ziel('studio', 'smarthome'), knopf: 'Öffnen' }))
  zuhause.unshift({ name: 'Geräte', ampel: sh.geraete ? (sh.erreichbar < sh.geraete ? 'orange' : 'gruen') : 'grau',
    text: sh.geraete ? `${sh.geraete} Geräte, davon ${sh.erreichbar} erreichbar` : 'Noch keine Geräte – optional', los: ziel('studio', 'smarthome'), knopf: sh.geraete ? 'Öffnen' : 'Einrichten' })
  gruppen.push({ name: 'Smart Home', zeilen: zuhause })
  // Automatik & Erweiterungen
  const auto = [
    { name: 'Zeitplan', ampel: d.zeitplan ? 'gruen' : 'grau', text: d.zeitplan ? `${d.zeitplan} geplante ${d.zeitplan === 1 ? 'Aufgabe' : 'Aufgaben'}` : 'Keine geplanten Aufgaben', los: ziel('studio', 'schedule'), knopf: 'Öffnen' },
    { name: 'Agenten', ampel: d.agenten ? 'gruen' : 'grau', text: d.agenten ? `${d.agenten} ${d.agenten === 1 ? 'eigener Agent' : 'eigene Agenten'}` : 'Keine eigenen Agenten', los: ziel('studio', 'agenten'), knopf: 'Öffnen' },
    { name: 'API-Befehle', ampel: d.apis ? 'gruen' : 'grau', text: d.apis ? `${d.apis} ${d.apis === 1 ? 'eigener API-Befehl' : 'eigene API-Befehle'}` : 'Keine – optional', los: ziel('studio', 'apis'), knopf: 'Öffnen' },
    ...(d.mcp?.length ? d.mcp.map(m => ({ name: 'Erweiterung ' + m.id, ampel: m.status === 'online' ? 'gruen' : m.status === 'disabled' ? 'grau' : m.status === 'connecting' ? 'orange' : 'rot',
      text: { online: 'Läuft', offline: 'Läuft nicht' + (m.fehler ? ': ' + m.fehler : ''), connecting: 'Verbindet …', disabled: 'Ausgeschaltet' }[m.status] ?? m.status,
      los: ziel('mcp'), knopf: 'Öffnen' }))
      : [{ name: 'Erweiterungen', ampel: 'grau', text: 'Keine – optional', los: ziel('mcp'), knopf: 'Öffnen' }]),
  ]
  gruppen.push({ name: 'Automatik & Erweiterungen', zeilen: auto })
  return gruppen
}

export function EntwicklerVorschlag() {
  const url = 'https://github.com/multistargalaxy-netizen/KI-Assistent-GitHub/issues/new'
  return <section className="zugang-gruppe" aria-label="Vorschläge an die Entwickler">
    <h2>Vorschläge an die Entwickler</h2>
    <p>Schreibe deinen Vorschlag oder Fehlerbericht auf GitHub. Du entscheidest dort, was du öffentlich sendest.</p>
    <button type="button" className="secondary" onClick={() => openInSolaris(url, 'Vorschlag an die Entwickler')}>
      Vorschlag auf GitHub öffnen
    </button>
  </section>
}

function Uebersicht({ wz, send, entwicklerModus }) {
  const d = wz.uebersicht ?? {}
  const [nurAktiv, setNurAktiv] = useState(false)
  const [wunsch, setWunsch] = useState('')
  const [gesendet, setGesendet] = useState(false)
  useEffect(() => { send('wz_uebersicht', {}) }, [])
  if (!d.zugaenge) return <p className="studio-empty">Lade Übersicht …</p>
  const gruppen = uebersichtGruppen(d)
  const alle = gruppen.flatMap(g => g.zeilen)
  const zahl = farbe => alle.filter(z => z.ampel === farbe).length
  return <div className="wz uebersicht">
    <p className="studio-empty">Hier siehst du auf einen Blick, was eingerichtet ist und läuft. <strong>Grau ist kein Fehler</strong> – das ist nur etwas Freiwilliges,
      das du (noch) nicht nutzt. Mit dem Knopf rechts kommst du direkt zum Einrichten.</p>
    <div className="uebersicht-kopf" role="status">
      <span>🟢 {zahl('gruen')} aktiv</span><span>🟠 {zahl('orange')} Achtung</span><span>🔴 {zahl('rot')} Problem</span><span>⚪ {zahl('grau')} optional</span>
    </div>
    <div className="studio-actions">
      <button type="button" disabled={d.testet} onClick={() => send('wz_uebersicht_testen', {})}>{d.testet ? 'Teste alles …' : 'Alles testen'}</button>
      <button type="button" className="secondary" onClick={() => send('wz_uebersicht', {})}>Aktualisieren</button>
      <label className="uebersicht-filter"><input type="checkbox" checked={nurAktiv} onChange={e => setNurAktiv(e.target.checked)} /> Nur Eingerichtetes zeigen</label>
      {d.getestet && !d.testet && <span className="wz-meta">Zuletzt getestet: {new Date(d.getestet * 1000).toLocaleTimeString('de-DE')}</span>}
    </div>
    {gruppen.map(gruppe => {
      const zeilen = nurAktiv ? gruppe.zeilen.filter(z => z.ampel !== 'grau') : gruppe.zeilen
      if (!zeilen.length) return null
      return <section key={gruppe.name} className="zugang-gruppe" aria-label={gruppe.name}>
        <h3>{gruppe.name}</h3>
        <div className="studio-list">{zeilen.map(z => <div key={gruppe.name + z.name} className={'studio-row uebersicht-zeile ampel-' + z.ampel}>
          <div className="studio-row-main"><strong><span aria-hidden="true">{AMPEL[z.ampel][0]} </span>{z.name}</strong>
            <span><span className="sr-only">{AMPEL[z.ampel][1]}: </span>{z.text}</span></div>
          {z.los && <div className="studio-row-tools"><button type="button" className="text-button" onClick={z.los}>{z.knopf}</button></div>}
        </div>)}</div>
        {gruppe.notizen?.length > 0 && <ul className="wz-meta">{gruppe.notizen.map(n => <li key={n}>{n}</li>)}</ul>}
      </section>
    })}
    {entwicklerModus ? <section className="zugang-gruppe" aria-labelledby="uebersicht-wunsch">
      <h3 id="uebersicht-wunsch">Fehlt etwas? Solaris soll es bauen</h3>
      <p className="wz-meta">Beschreib in eigenen Worten, was fehlt oder nicht klappt. Der Wunsch kommt auf die Wunschliste unter Einstellungen › Entwicklung & Vorschläge.
        Dort klickst du „Jetzt vorbereiten“: Solaris baut und testet es selbst – eingebaut wird erst, wenn du es freigibst. Rückgängig geht jederzeit.</p>
      <form className="studio-actions" onSubmit={event => { event.preventDefault(); if (wunsch.trim().length < 6) return
        send('wunsch_add', { text: wunsch.trim() }); setWunsch(''); setGesendet(true) }}>
        <input className="wz-grow" value={wunsch} onChange={e => { setWunsch(e.target.value); setGesendet(false) }} aria-label="Was fehlt?"
          placeholder="z. B. Verbindung zu meinem Spotify-Konto, oder: Lampen sollen abends langsam dunkler werden" />
        <button type="submit" disabled={wunsch.trim().length < 6}>Auf die Wunschliste</button>
        <button type="button" className="text-button" onClick={ziel('forge')}>Zur Wunschliste</button>
      </form>
      {gesendet && <p className="wz-update-ok" role="status">Notiert. Unter Entwicklung & Vorschläge kannst du den Wunsch vorbereiten.</p>}
    </section> : <EntwicklerVorschlag />}
  </div>
}
