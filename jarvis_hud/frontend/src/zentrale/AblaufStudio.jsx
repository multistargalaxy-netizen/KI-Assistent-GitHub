import React, { useEffect, useMemo, useRef, useState } from 'react'
import './ablauf-studio.css'

// Solaris · Studio – Abläufe aus Bausteinen zusammenklicken, verbinden, speichern, starten und planen.
// Die Ausführung macht Solaris selbst (backend/werkzeuge/ablaeufe.py) – mit Not-Halt und Freigabe-Regeln.

const BREITE = 190
const HOEHE = 84
const FLAECHE = { breite: 2600, hoehe: 1500 }

export const BAUSTEINE = [
  ['auftrag', 'Solaris-Auftrag', 'Talos bekommt eine Aufgabe'],
  ['werkzeug', 'Werkzeug', 'Smart Home, Programme, Dateien …'],
  ['agent', 'Agent', 'einen eigenen Agenten laufen lassen'],
  ['sagen', 'Sprechen', 'Talos sagt etwas laut'],
  ['telegram', 'Telegram', 'Nachricht an dein Telegram'],
  ['warten', 'Warten', 'Pause in Sekunden'],
  ['bedingung', 'Bedingung', 'Ja/Nein je nach Ergebnis'],
  ['frage', 'Rückfrage', 'fragt dich, bevor es weitergeht'],
  ['ende', 'Ende', 'Ablauf beenden'],
]
const TITEL = { start: 'Start', ...Object.fromEntries(BAUSTEINE.map(([typ, titel]) => [typ, titel])) }
const SYMBOL = { start: '▶', auftrag: '✦', werkzeug: '⚙', agent: '◎', sagen: '♪', telegram: '✈', warten: '⏱', bedingung: '◇', frage: '?', ende: '■' }
const TAGE = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So']
const KATEGORIEN = {
  smarthome: ['Smart Home', ['Schalte das Licht im Wohnzimmer aus', 'Starte die Szene Abend']],
  programm: ['Programme & Webseiten', ['Öffne Spotify', 'Öffne die Webseite wetter.de']],
  dateien: ['Dateien', ['Sortiere die Dateien im Ordner Downloads nach Dateiart in Unterordner', 'Lege im Ordner Dokumente einen Ordner „Rechnungen“ an']],
  ton: ['Lautstärke & Musik', ['Lautstärke auf 30 Prozent', 'Pausiere die Musik']],
  web: ['Web', ['Recherchiere im Web: aktuelle Nachrichten zu Solarenergie']],
  pc: ['PC', ['Sperre den PC', 'Mach einen Screenshot']],
  sonstiges: ['Sonstiges', []],
}
const PRUEFUNGEN = { enthaelt: 'Ergebnis enthält …', enthaelt_nicht: 'Ergebnis enthält nicht …', leer: 'Ergebnis ist leer', nicht_leer: 'Ergebnis ist nicht leer' }
const PHASE = { laeuft: 'läuft', fertig: 'fertig', fehler: 'Fehler', abgebrochen: 'abgebrochen', angehalten: 'angehalten (Not-Halt)' }

const neueId = () => Math.random().toString(36).slice(2, 10)
const ausgaenge = typ => typ === 'bedingung' || typ === 'frage' ? ['ja', 'nein'] : typ === 'ende' ? [] : ['aus']
const portY = (typ, ausgang) => ausgaenge(typ).length === 2 ? (ausgang === 'ja' ? 30 : 62) : HOEHE / 2

export function leererAblauf(name = 'Neuer Ablauf') {
  return { id: '', name, aktiv: true, knoten: [{ id: 's', typ: 'start', x: 60, y: 160, ausloeser: 'manuell', uhrzeit: '07:00', tage: [0, 1, 2, 3, 4, 5, 6], minuten: 60, wort: '' }], kanten: [] }
}

export function kurztext(k, agenten = []) {
  if (k.typ === 'start') return { manuell: 'von Hand', zeit: `täglich ${k.uhrzeit ?? '07:00'} · ${(k.tage ?? []).length === 7 ? 'jeden Tag' : (k.tage ?? []).map(t => TAGE[t]).join(' ')}`,
    intervall: `alle ${k.minuten ?? 60} Minuten`, sprache: `Sprachwort „${k.wort || '…'}“` }[k.ausloeser ?? 'manuell']
  if (k.typ === 'warten') return `${k.sekunden ?? 10} Sekunden`
  if (k.typ === 'bedingung') return PRUEFUNGEN[k.pruefung ?? 'enthaelt'].replace('…', `„${k.wert || '…'}“`)
  if (k.typ === 'agent') return (agenten.find(a => a.id === k.agent)?.name ?? 'Agent wählen') + (k.text ? ': ' + k.text : '')
  if (k.typ === 'ende') return 'Ablauf beenden'
  return k.text || 'Text eintragen …'
}

function Kante({ von, nach, ausgang, gewaehlt, onWaehlen, onLoeschen }) {
  const x1 = von.x + BREITE, y1 = von.y + portY(von.typ, ausgang), x2 = nach.x, y2 = nach.y + HOEHE / 2
  const dx = Math.max(50, Math.abs(x2 - x1) / 2)
  const pfad = `M${x1},${y1} C${x1 + dx},${y1} ${x2 - dx},${y2} ${x2},${y2}`
  return <g className="zs-kante" data-gewaehlt={gewaehlt || undefined} data-ausgang={ausgang}>
    <path d={pfad} className="zs-kante-treffer" onPointerDown={event => { event.stopPropagation(); onWaehlen() }} />
    <path d={pfad} className="zs-kante-linie" markerEnd="url(#zs-pfeil)" />
    {gewaehlt && <g className="zs-kante-weg" role="button" aria-label="Verbindung löschen" transform={`translate(${(x1 + x2) / 2},${(y1 + y2) / 2})`}
      onPointerDown={event => event.stopPropagation()} onClick={event => { event.stopPropagation(); onLoeschen() }}>
      <title>Verbindung löschen</title><circle r="11" /><text textAnchor="middle" dy="4">✕</text></g>}
  </g>
}

export default function AblaufStudio({ daten, agenten = [], send, notHalt }) {
  const liste = daten?.liste ?? []
  const lauf = daten?.lauf
  const [entwurf, setEntwurf] = useState(() => leererAblauf())
  const [geaendert, setGeaendert] = useState(false)
  const [auswahl, setAuswahl] = useState(null)       // {art:'knoten'|'kante', id}
  const [ziehen, setZiehen] = useState(null)         // Verbindung ziehen: {von, ausgang, x, y}
  const [frage, setFrage] = useState(null)           // Rückfrage: { text, knopf, weiter }
  const [reiter, setReiter] = useState('eigenschaften')
  const [austausch, setAustausch] = useState(null)   // {art:'export'|'import', text}
  const flaeche = useRef(null)
  const [zoom, setZoom] = useState(1)
  const zoomRef = useRef(1)
  zoomRef.current = zoom
  const geladen = useRef(false)
  const warteAufId = useRef(null)

  useEffect(() => {
    send('wz_ablaeufe', {})
    send('wz_agenten', {})
  }, [])
  // Nach dem ersten Laden den ersten Ablauf öffnen; nach dem Speichern den gespeicherten übernehmen
  useEffect(() => {
    if (!daten?.liste) return
    const ziel = daten.gespeichert && liste.find(item => item.id === daten.gespeichert)
    if (ziel && warteAufId.current !== ziel.geaendert) {
      warteAufId.current = ziel.geaendert
      oeffnen(ziel)
      return
    }
    if (!geladen.current) {
      geladen.current = true
      if (liste.length) oeffnen(liste[0])
    }
  }, [daten?.liste, daten?.gespeichert])
  useEffect(() => {
    if (!daten?.export) return
    setAustausch({ art: 'export', text: JSON.stringify(daten.export, null, 2) })
  }, [daten?.export])

  const knotenNach = useMemo(() => Object.fromEntries(entwurf.knoten.map(k => [k.id, k])), [entwurf])
  const gewaehlterKnoten = auswahl?.art === 'knoten' ? knotenNach[auswahl.id] : null
  const meinLauf = lauf && lauf.ablauf === entwurf.id ? lauf : null
  const laeuft = Boolean(daten?.laeuft || lauf?.phase === 'laeuft')

  function oeffnen(ablauf) {
    setEntwurf(JSON.parse(JSON.stringify(ablauf)))
    setOeffnung(n => n + 1)
    setGeaendert(false)
    setAuswahl(null)
    setFrage(null)
  }
  function wennGespeichert(weiter) {
    if (!geaendert) return weiter()
    setFrage({ text: 'Ungespeicherte Änderungen gehen verloren.', knopf: 'Ja, weiter', weiter })
  }
  const aendern = funktion => { setEntwurf(alt => funktion(JSON.parse(JSON.stringify(alt)))); setGeaendert(true) }
  const knotenSetzen = (id, felder) => aendern(ablauf => {
    ablauf.knoten = ablauf.knoten.map(k => k.id === id ? { ...k, ...felder } : k)
    return ablauf
  })

  function hinzufuegen(typ) {
    const box = flaeche.current
    const z = zoomRef.current
    const x = Math.round((((box?.scrollLeft ?? 0) + (box?.clientWidth ?? 800) / 2) / z - BREITE / 2) / 10) * 10
    const y = Math.round((((box?.scrollTop ?? 0) + (box?.clientHeight ?? 500) / 2) / z - HOEHE / 2 + (entwurf.knoten.length % 5) * 20) / 10) * 10
    const k = { id: neueId(), typ, x, y, text: '', titel: '' }
    if (typ === 'warten') k.sekunden = 10
    if (typ === 'bedingung') Object.assign(k, { pruefung: 'enthaelt', wert: '' })
    if (typ === 'werkzeug') k.kategorie = 'smarthome'
    if (typ === 'agent') k.agent = agenten[0]?.id ?? ''
    aendern(ablauf => {
      // Neuen Baustein gleich an den gewählten anhängen, wenn dessen Ausgang noch frei ist
      const quelle = auswahl?.art === 'knoten' && ablauf.knoten.find(item => item.id === auswahl.id)
      if (quelle && ausgaenge(quelle.typ).length === 1 && !ablauf.kanten.some(kante => kante.von === quelle.id)) {
        k.x = quelle.x + BREITE + 60
        k.y = quelle.y
        ablauf.kanten.push({ von: quelle.id, nach: k.id, ausgang: 'aus' })
      }
      ablauf.knoten.push(k)
      return ablauf
    })
    setAuswahl({ art: 'knoten', id: k.id })
    setReiter('eigenschaften')
  }

  function entfernen() {
    if (!auswahl) return
    if (auswahl.art === 'knoten') {
      if (knotenNach[auswahl.id]?.typ === 'start') return
      aendern(ablauf => ({ ...ablauf, knoten: ablauf.knoten.filter(k => k.id !== auswahl.id),
        kanten: ablauf.kanten.filter(k => k.von !== auswahl.id && k.nach !== auswahl.id) }))
    } else {
      const [von, ausgang] = auswahl.id.split('|')
      aendern(ablauf => ({ ...ablauf, kanten: ablauf.kanten.filter(k => !(k.von === von && k.ausgang === ausgang)) }))
    }
    setAuswahl(null)
  }
  useEffect(() => {
    const taste = event => {
      if ((event.key === 'Delete' || event.key === 'Entf') && !event.target.closest?.('input, textarea, select')) entfernen()
    }
    addEventListener('keydown', taste)
    return () => removeEventListener('keydown', taste)
  })

  const punkt = event => {
    const box = flaeche.current.getBoundingClientRect()
    const z = zoomRef.current
    return { x: (event.clientX - box.left + flaeche.current.scrollLeft) / z, y: (event.clientY - box.top + flaeche.current.scrollTop) / z }
  }
  // Ansicht so einpassen, dass alle Bausteine sichtbar sind (höchstens 100 %)
  function einpassen(knoten = entwurf.knoten) {
    const box = flaeche.current
    if (!box || !knoten.length) return
    const links = Math.min(...knoten.map(k => k.x)) - 40, oben = Math.min(...knoten.map(k => k.y)) - 40
    const rechts = Math.max(...knoten.map(k => k.x + BREITE)) + 40, unten = Math.max(...knoten.map(k => k.y + HOEHE)) + 40
    const z = Math.max(0.4, Math.min(1, box.clientWidth / (rechts - links), box.clientHeight / (unten - oben)))
    setZoom(z)
    requestAnimationFrame(() => {
      box.scrollLeft = Math.max(0, links * z - (box.clientWidth - (rechts - links) * z) / 2)
      box.scrollTop = Math.max(0, oben * z - (box.clientHeight - (unten - oben) * z) / 2)
    })
  }
  const zoomen = faktor => {
    const box = flaeche.current
    const alt = zoomRef.current, neu = Math.max(0.4, Math.min(1.5, Math.round(alt * faktor * 10) / 10))
    const mitte = { x: (box.scrollLeft + box.clientWidth / 2) / alt, y: (box.scrollTop + box.clientHeight / 2) / alt }
    setZoom(neu)
    requestAnimationFrame(() => { box.scrollLeft = mitte.x * neu - box.clientWidth / 2; box.scrollTop = mitte.y * neu - box.clientHeight / 2 })
  }
  const [oeffnung, setOeffnung] = useState(0)
  useEffect(() => { if (oeffnung) einpassen() }, [oeffnung])
  function knotenZiehen(event, k) {
    if (event.button !== 0 || event.target.closest('.zs-port')) return
    event.stopPropagation()
    setAuswahl({ art: 'knoten', id: k.id })
    const start = punkt(event)
    const ursprung = { x: k.x, y: k.y }
    let bewegt = false
    const bewegen = e => {
      const jetzt = punkt(e)
      const x = Math.max(0, Math.min(FLAECHE.breite - BREITE, Math.round((ursprung.x + jetzt.x - start.x) / 10) * 10))
      const y = Math.max(0, Math.min(FLAECHE.hoehe - HOEHE, Math.round((ursprung.y + jetzt.y - start.y) / 10) * 10))
      if (!bewegt && Math.abs(jetzt.x - start.x) + Math.abs(jetzt.y - start.y) < 4) return
      bewegt = true
      setEntwurf(alt => ({ ...alt, knoten: alt.knoten.map(item => item.id === k.id ? { ...item, x, y } : item) }))
    }
    const los = () => {
      removeEventListener('pointermove', bewegen)
      removeEventListener('pointerup', los)
      if (bewegt) setGeaendert(true)
    }
    addEventListener('pointermove', bewegen)
    addEventListener('pointerup', los)
  }
  function verbindungZiehen(event, k, ausgang) {
    event.stopPropagation()
    event.preventDefault()
    const p = punkt(event)
    setZiehen({ von: k.id, ausgang, ...p })
    const bewegen = e => setZiehen(alt => alt && { ...alt, ...punkt(e) })
    const los = e => {
      removeEventListener('pointermove', bewegen)
      removeEventListener('pointerup', los)
      setZiehen(null)
      const ziel = document.elementFromPoint(e.clientX, e.clientY)?.closest?.('[data-knoten]')?.dataset.knoten
      if (!ziel || ziel === k.id || knotenNach[ziel]?.typ === 'start') return
      aendern(ablauf => {
        ablauf.kanten = [...ablauf.kanten.filter(item => !(item.von === k.id && item.ausgang === ausgang)), { von: k.id, nach: ziel, ausgang }]
        return ablauf
      })
    }
    addEventListener('pointermove', bewegen)
    addEventListener('pointerup', los)
  }
  function flaecheZiehen(event) {
    if (event.button !== 0 || event.target.closest('[data-knoten]')) return
    setAuswahl(null)
    const box = flaeche.current
    const start = { x: event.clientX, y: event.clientY, l: box.scrollLeft, t: box.scrollTop }
    const bewegen = e => { box.scrollLeft = start.l - (e.clientX - start.x); box.scrollTop = start.t - (e.clientY - start.y) }
    const los = () => { removeEventListener('pointermove', bewegen); removeEventListener('pointerup', los) }
    addEventListener('pointermove', bewegen)
    addEventListener('pointerup', los)
  }

  const speichern = (starten = false) => send('wz_ablauf_speichern', { ablauf: entwurf, starten, still: starten })
  const startknoten = entwurf.knoten.find(k => k.typ === 'start')
  const ziehStart = ziehen && knotenNach[ziehen.von]

  return <div className="zs" data-laeuft={laeuft || undefined}>
    <div className="zs-leiste">
      <select aria-label="Ablauf wählen" value={entwurf.id || ''} onChange={event => {
        const ziel = liste.find(item => item.id === event.target.value)
        if (ziel) wennGespeichert(() => oeffnen(ziel))
      }}>
        {!entwurf.id && <option value="">– neuer Ablauf –</option>}
        {liste.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
      <input className="zs-name" aria-label="Name des Ablaufs" value={entwurf.name} maxLength={60}
        onChange={event => aendern(ablauf => ({ ...ablauf, name: event.target.value }))} />
      <label className="zs-schalter" title="Zeitplan und Sprachwort gelten nur, wenn der Ablauf eingeschaltet ist">
        <input type="checkbox" checked={entwurf.aktiv} onChange={event => aendern(ablauf => ({ ...ablauf, aktiv: event.target.checked }))} />
        <span>{entwurf.aktiv ? 'Eingeschaltet' : 'Ausgeschaltet'}</span>
      </label>
      {geaendert && <span className="zs-ungespeichert">● nicht gespeichert</span>}
      <span className="zs-luecke" />
      <button type="button" className="zj-knopf zj-klein zj-leer" onClick={() => wennGespeichert(() => { oeffnen(leererAblauf()); setGeaendert(true) })}>Neu</button>
      <select className="zs-vorlage" aria-label="Vorlage wählen" value="" onChange={event => {
        const name = event.target.value
        if (name) wennGespeichert(() => send('wz_ablauf_vorlage', { name }))
      }}>
        <option value="">Vorlage …</option>
        {(daten?.vorlagen ?? []).map(item => <option key={item.name} value={item.name} title={item.beschreibung}>{item.name}</option>)}
      </select>
      <button type="button" className="zj-knopf zj-klein" onClick={() => speichern()}>Speichern</button>
      <button type="button" className="zj-knopf zj-klein zj-gefahr zs-loeschen" disabled={laeuft || (!entwurf.id && !geaendert)}
        title={laeuft ? 'Läuft gerade – erst stoppen' : entwurf.id ? 'Diesen Ablauf löschen (kommt in den Papierkorb)' : 'Neuen Ablauf verwerfen'}
        onClick={() => setFrage(entwurf.id
          ? { text: `Ablauf „${entwurf.name || 'Ohne Namen'}“ wirklich löschen? Er kommt in den Papierkorb und lässt sich wiederherstellen.`, knopf: 'Ja, löschen',
              weiter: () => { send('wz_ablauf_loeschen', { id: entwurf.id }); oeffnen(leererAblauf()) } }
          : { text: 'Diesen neuen, nicht gespeicherten Ablauf verwerfen?', knopf: 'Ja, verwerfen', weiter: () => oeffnen(leererAblauf()) })}>🗑 Löschen</button>
      <details className="zs-mehr">
        <summary className="zj-knopf zj-klein zj-leer">Mehr ▾</summary>
        <div className="zs-menue zj-glas" onClick={event => event.target.closest('button') && event.currentTarget.closest('details')?.removeAttribute('open')}>
          <button type="button" disabled={!entwurf.id} onClick={() => send('wz_ablauf_kopieren', { id: entwurf.id })}>Kopieren</button>
          <button type="button" disabled={!entwurf.id} onClick={() => send('wz_ablauf_export', { id: entwurf.id })}>Exportieren</button>
          <button type="button" onClick={() => setAustausch({ art: 'import', text: '' })}>Importieren</button>
        </div>
      </details>
      {laeuft
        ? <button type="button" className="zj-knopf zj-klein zj-gefahr" onClick={() => send('wz_ablauf_stoppen', {})}>■ Stopp</button>
        : <button type="button" className="zj-knopf zj-klein zs-start" disabled={notHalt} title={notHalt ? 'Not-Halt ist aktiv' : 'Ablauf jetzt starten'}
            onClick={() => geaendert || !entwurf.id ? speichern(true) : send('wz_ablauf_starten', { id: entwurf.id })}>▶ Starten</button>}
    </div>

    {frage && <div className="zs-frage" role="alertdialog">
      <span>{frage.text}</span>
      <button type="button" className="zj-knopf zj-klein zj-gefahr" onClick={() => { const { weiter } = frage; setFrage(null); weiter() }}>{frage.knopf}</button>
      <button type="button" className="zj-knopf zj-klein zj-leer" onClick={() => setFrage(null)}>Abbrechen</button>
    </div>}

    {austausch && <div className="zs-austausch zj-glas">
      <strong>{austausch.art === 'export' ? 'Ablauf als Vorlage – kopieren und weitergeben' : 'Ablauf-Vorlage einfügen'}</strong>
      <textarea rows={6} value={austausch.text} readOnly={austausch.art === 'export'} aria-label="Vorlage als Text"
        onChange={event => setAustausch({ ...austausch, text: event.target.value })} />
      <div className="zs-reihe">
        {austausch.art === 'export'
          ? <button type="button" className="zj-knopf zj-klein" onClick={() => navigator.clipboard?.writeText(austausch.text)}>In Zwischenablage kopieren</button>
          : <button type="button" className="zj-knopf zj-klein" onClick={() => {
              try { send('wz_ablauf_import', { daten: JSON.parse(austausch.text) }); setAustausch(null) }
              catch { setAustausch({ ...austausch, fehler: 'Das ist kein gültiger Vorlagen-Text.' }) }
            }}>Importieren</button>}
        <button type="button" className="zj-knopf zj-klein zj-leer" onClick={() => setAustausch(null)}>Schließen</button>
        {austausch.fehler && <span className="zs-fehler">{austausch.fehler}</span>}
      </div>
    </div>}

    <div className="zs-raster">
      <aside className="zs-palette" aria-label="Bausteine">
        <h3>Bausteine</h3>
        {BAUSTEINE.map(([typ, titel, info]) => <button key={typ} type="button" className="zs-baustein" data-typ={typ}
          onClick={() => hinzufuegen(typ)} title={info}><i aria-hidden="true">{SYMBOL[typ]}</i><span>{titel}<small>{info}</small></span></button>)}
        <p className="zs-tipp">Klicken fügt den Baustein ein – hinter dem gewählten, wenn dessen Ausgang frei ist. Vom Punkt rechts auf einen anderen
          Baustein ziehen verbindet. <kbd>Entf</kbd> löscht das Gewählte.</p>
      </aside>

      <div className="zs-rahmen">
        <div className="zs-zoom" >
          <button type="button" onClick={() => zoomen(1 / 1.2)} title="Verkleinern" aria-label="Verkleinern">−</button>
          <span>{Math.round(zoom * 100)} %</span>
          <button type="button" onClick={() => zoomen(1.2)} title="Vergrößern" aria-label="Vergrößern">+</button>
          <button type="button" onClick={() => einpassen()} title="Alle Bausteine zeigen">Einpassen</button>
        </div>
      <div ref={flaeche} className="zs-flaeche" onPointerDown={flaecheZiehen} aria-label="Arbeitsfläche">
        <div style={{ width: FLAECHE.breite * zoom, height: FLAECHE.hoehe * zoom }}>
        <div className="zs-welt" style={{ width: FLAECHE.breite, height: FLAECHE.hoehe, transform: `scale(${zoom})` }}>
          <svg className="zs-linien" width={FLAECHE.breite} height={FLAECHE.hoehe}>
            <defs><marker id="zs-pfeil" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M0,0 L10,5 L0,10 z" /></marker></defs>
            {entwurf.kanten.map(kante => knotenNach[kante.von] && knotenNach[kante.nach] &&
              <Kante key={kante.von + '|' + kante.ausgang} von={knotenNach[kante.von]} nach={knotenNach[kante.nach]} ausgang={kante.ausgang}
                gewaehlt={auswahl?.art === 'kante' && auswahl.id === kante.von + '|' + kante.ausgang}
                onWaehlen={() => setAuswahl({ art: 'kante', id: kante.von + '|' + kante.ausgang })} onLoeschen={entfernen} />)}
            {ziehen && ziehStart && <path className="zs-kante-vorschau"
              d={`M${ziehStart.x + BREITE},${ziehStart.y + portY(ziehStart.typ, ziehen.ausgang)} L${ziehen.x},${ziehen.y}`} />}
          </svg>
          {entwurf.knoten.map(k => {
            const status = meinLauf?.status?.[k.id]
            return <div key={k.id} className="zs-knoten" data-knoten={k.id} data-typ={k.typ} data-aus={k.aus || undefined}
              data-status={status} data-gewaehlt={auswahl?.art === 'knoten' && auswahl.id === k.id || undefined}
              style={{ left: k.x, top: k.y, width: BREITE, height: HOEHE }} onPointerDown={event => knotenZiehen(event, k)}
              title={meinLauf?.ergebnisse?.[k.id] || undefined}>
              {k.typ !== 'start' && <span className="zs-port zs-eingang" aria-hidden="true" />}
              {k.typ !== 'start' && auswahl?.art === 'knoten' && auswahl.id === k.id &&
                <button type="button" className="zs-knoten-weg" title="Baustein löschen (Entf)" aria-label="Baustein löschen"
                  onPointerDown={event => event.stopPropagation()} onClick={event => { event.stopPropagation(); entfernen() }}>✕</button>}
              <div className="zs-kopf"><i aria-hidden="true">{SYMBOL[k.typ]}</i><b>{k.titel || TITEL[k.typ]}</b>
                {status && <em className="zs-status">{{ laeuft: 'läuft …', fertig: '✓', fehler: '✗', ja: 'Ja', nein: 'Nein', aus: 'aus' }[status] ?? status}</em>}</div>
              <p>{kurztext(k, agenten)}</p>
              {ausgaenge(k.typ).map(ausgang => <span key={ausgang} className="zs-port zs-ausgang" data-ausgang={ausgang}
                style={{ top: portY(k.typ, ausgang) - 7 }} title={ausgang === 'aus' ? 'Ziehen zum Verbinden' : ausgang === 'ja' ? 'Ja-Weg' : 'Nein-Weg'}
                onPointerDown={event => verbindungZiehen(event, k, ausgang)}>{ausgang !== 'aus' && <small>{ausgang === 'ja' ? 'Ja' : 'Nein'}</small>}</span>)}
            </div>
          })}
        </div>
        </div>
      </div>
      </div>

      <aside className="zs-seite" aria-label="Eigenschaften und Verlauf">
        <div className="zs-reiter" role="tablist">
          <button type="button" role="tab" aria-selected={reiter === 'eigenschaften'} onClick={() => setReiter('eigenschaften')}>Eigenschaften</button>
          <button type="button" role="tab" aria-selected={reiter === 'verlauf'} onClick={() => { setReiter('verlauf'); send('wz_ablaeufe', {}) }}>
            Verlauf{laeuft ? ' ●' : ''}</button>
        </div>
        {reiter === 'eigenschaften' && (auswahl?.art === 'kante'
          ? <div className="zs-feld"><p>Verbindung gewählt.</p>
              <button type="button" className="zj-knopf zj-klein zj-gefahr" onClick={entfernen}>Verbindung löschen</button></div>
          : gewaehlterKnoten
            ? <Eigenschaften k={gewaehlterKnoten} agenten={agenten} setzen={felder => knotenSetzen(gewaehlterKnoten.id, felder)}
                entfernen={entfernen} ergebnis={meinLauf?.ergebnisse?.[gewaehlterKnoten.id]} />
            : <div className="zs-feld zs-hilfe">
                <p><b>So geht’s:</b> Links einen Baustein anklicken, auf der Fläche anordnen und vom Punkt rechts zum nächsten Baustein ziehen.
                  Jeder Ablauf beginnt beim <b>Start</b> – dort stellst du ein, ob er von Hand, zu einer Uhrzeit, regelmäßig oder per Sprachwort startet.</p>
                <p>In Texten setzt <code>{'{vorher}'}</code> das Ergebnis des vorigen Schritts ein, <code>{'{datum}'}</code> und <code>{'{uhrzeit}'}</code> das Heute.</p>
                <p>Not-Halt und deine Freigabe-Regeln gelten auch hier: Was Solaris sonst nicht darf, darf ein Ablauf auch nicht.</p>
                {startknoten && <p className="zs-leise">Start: {kurztext(startknoten)}{startknoten.ausloeser !== 'manuell' && !entwurf.aktiv ? ' – zurzeit ausgeschaltet' : ''}</p>}
              </div>)}
        {reiter === 'verlauf' && <Verlauf lauf={lauf} protokoll={daten?.protokoll ?? []} />}
      </aside>
    </div>
  </div>
}

function Eigenschaften({ k, agenten, setzen, entfernen, ergebnis }) {
  const text = (beschriftung, platzhalter) => <label className="zs-feld">{beschriftung}
    <textarea rows={5} maxLength={2000} value={k.text ?? ''} placeholder={platzhalter} onChange={event => setzen({ text: event.target.value })} /></label>
  return <div className="zs-eigenschaften">
    <div className="zs-feldkopf"><i aria-hidden="true">{SYMBOL[k.typ]}</i><b>{TITEL[k.typ]}</b></div>
    {k.typ !== 'start' && k.typ !== 'ende' && <label className="zs-feld">Name (optional)
      <input maxLength={60} value={k.titel ?? ''} placeholder={TITEL[k.typ]} onChange={event => setzen({ titel: event.target.value })} /></label>}

    {k.typ === 'start' && <>
      <label className="zs-feld">Wann startet der Ablauf?
        <select value={k.ausloeser ?? 'manuell'} onChange={event => setzen({ ausloeser: event.target.value })}>
          <option value="manuell">Von Hand (Knopf „Starten“ oder „Starte Ablauf …“)</option>
          <option value="zeit">Täglich zu einer Uhrzeit</option>
          <option value="intervall">Regelmäßig alle … Minuten</option>
          <option value="sprache">Per Sprachwort</option>
        </select></label>
      {k.ausloeser === 'zeit' && <>
        <label className="zs-feld">Uhrzeit<input type="time" value={k.uhrzeit ?? '07:00'} onChange={event => setzen({ uhrzeit: event.target.value })} /></label>
        <div className="zs-feld">Wochentage<div className="zs-tage">{TAGE.map((tag, index) => {
          const an = (k.tage ?? []).includes(index)
          return <button key={tag} type="button" aria-pressed={an} onClick={() => setzen({ tage: an ? k.tage.filter(t => t !== index) : [...(k.tage ?? []), index].sort() })}>{tag}</button>
        })}</div></div>
      </>}
      {k.ausloeser === 'intervall' && <label className="zs-feld">Alle … Minuten (mindestens 5)
        <input type="number" min={5} max={1440} value={k.minuten ?? 60} onChange={event => setzen({ minuten: Number(event.target.value) })} /></label>}
      {k.ausloeser === 'sprache' && <label className="zs-feld">Sprachwort (z. B. „Feierabend“)
        <input maxLength={60} value={k.wort ?? ''} onChange={event => setzen({ wort: event.target.value })} /></label>}
      <p className="zs-leise">Zeitplan und Sprachwort gelten, solange der Ablauf eingeschaltet und Solaris geöffnet ist. Verpasste Termine (über 15 Minuten) werden nicht nachgeholt.</p>
    </>}
    {k.typ === 'auftrag' && text('Aufgabe für Solaris', 'z. B. Fasse {vorher} in drei Sätzen zusammen')}
    {k.typ === 'werkzeug' && <>
      <label className="zs-feld">Bereich
        <select value={k.kategorie ?? 'sonstiges'} onChange={event => setzen({ kategorie: event.target.value })}>
          {Object.entries(KATEGORIEN).map(([id, [titel]]) => <option key={id} value={id}>{titel}</option>)}
        </select></label>
      {text('Befehl', 'z. B. Schalte das Licht im Wohnzimmer aus')}
      {(KATEGORIEN[k.kategorie]?.[1] ?? []).length > 0 && <div className="zs-beispiele">{KATEGORIEN[k.kategorie][1].map(beispiel =>
        <button key={beispiel} type="button" onClick={() => setzen({ text: beispiel })}>{beispiel}</button>)}</div>}
    </>}
    {k.typ === 'agent' && <>
      <label className="zs-feld">Agent
        <select value={k.agent ?? ''} onChange={event => setzen({ agent: event.target.value })}>
          <option value="">– Agent wählen –</option>
          {agenten.map(agent => <option key={agent.id} value={agent.id}>{agent.name}</option>)}
        </select></label>
      {!agenten.length && <p className="zs-leise">Noch keine Agenten – anlegen unter Zuhause & Automatik › Agenten.</p>}
      {text('Auftrag an den Agenten (optional)', 'leer = sein eigenes Ziel')}
    </>}
    {k.typ === 'sagen' && text('Das sagt Solaris', 'z. B. {vorher}')}
    {k.typ === 'telegram' && <>{text('Nachricht', 'z. B. Briefing: {vorher}')}
      <p className="zs-leise">Geht nur an dein eigenes Telegram. Senden folgt der Stufe „Senden & Veröffentlichen“ unter Sicherheit.</p></>}
    {k.typ === 'frage' && <>{text('Frage an dich', 'z. B. Soll ich das wirklich senden?')}
      <p className="zs-leise">Ja geht oben weiter, Nein unten. Ohne Antwort innerhalb einer Minute gilt Nein.</p></>}
    {k.typ === 'warten' && <label className="zs-feld">Sekunden (1 bis 3600)
      <input type="number" min={1} max={3600} value={k.sekunden ?? 10} onChange={event => setzen({ sekunden: Number(event.target.value) })} /></label>}
    {k.typ === 'bedingung' && <>
      <label className="zs-feld">Prüfung
        <select value={k.pruefung ?? 'enthaelt'} onChange={event => setzen({ pruefung: event.target.value })}>
          {Object.entries(PRUEFUNGEN).map(([id, titel]) => <option key={id} value={id}>{titel}</option>)}
        </select></label>
      {(k.pruefung ?? 'enthaelt').startsWith('enthaelt') && <label className="zs-feld">Wort oder Satzteil
        <input maxLength={200} value={k.wert ?? ''} onChange={event => setzen({ wert: event.target.value })} /></label>}
      <p className="zs-leise">Geprüft wird das Ergebnis des vorigen Schritts (Groß-/Kleinschreibung egal). Ja geht oben weiter, Nein unten.</p>
    </>}
    {k.typ !== 'start' && <label className="zs-haken"><input type="checkbox" checked={Boolean(k.aus)} onChange={event => setzen({ aus: event.target.checked })} />
      Ausgeschaltet (wird übersprungen)</label>}
    {ergebnis && <div className="zs-feld">Letztes Ergebnis<pre className="zs-ergebnis">{ergebnis}</pre></div>}
    {k.typ !== 'start' && <button type="button" className="zj-knopf zj-klein zj-gefahr" onClick={entfernen}>Baustein löschen</button>}
  </div>
}

function Verlauf({ lauf, protokoll }) {
  const zeit = sekunden => sekunden ? new Date(sekunden * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : ''
  return <div className="zs-verlauf">
    {lauf && <div className="zs-lauf" data-phase={lauf.phase}>
      <b>{lauf.name}</b> <span className="zs-phase">{PHASE[lauf.phase] ?? lauf.phase}</span>
      {lauf.meldung && <p>{lauf.meldung}</p>}
      <ol>{lauf.protokoll.map((schritt, index) => <li key={index} data-ok={schritt.ok}>
        <b>{schritt.titel}</b>{schritt.ergebnis && <span>{schritt.ergebnis}</span>}</li>)}</ol>
    </div>}
    <h4>Frühere Läufe</h4>
    {!protokoll.length && <p className="zs-leise">Noch keine Läufe.</p>}
    <ul className="zs-fruehere">{protokoll.map(eintrag => <li key={eintrag.id} data-phase={eintrag.phase}>
      <span>{zeit(eintrag.beginn)}</span> <b>{eintrag.name}</b> <em>{PHASE[eintrag.phase] ?? eintrag.phase}</em>
      <small>{{ manuell: 'von Hand', zeitplan: 'Zeitplan', sprache: 'Sprache' }[eintrag.ausloeser] ?? eintrag.ausloeser}</small>
    </li>)}</ul>
  </div>
}
