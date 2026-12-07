import React, { useEffect, useRef } from 'react'
import Eingabe from './Eingabe.jsx'
import { SCHIENE } from './Zentrale.jsx'
import { Kopfmitte } from './Widgets.jsx'
import KopfForm from './KopfForm.jsx'
import Fehlergrenze from './Fehlergrenze.jsx'
import { UNTERPUNKT } from './Unterpunkte.js'
import Symbol, { BEREICH_SYMBOL } from './Symbole.jsx'
import './zentrale.css'

// Solaris · Seite – alle Bereiche außerhalb der Zentrale im festen Layout:
// Kopf oben, links immer dieselbe Leiste wie auf der Zentrale, daneben die Unterpunkte des Bereichs,
// rechts der Inhalt, unten die Schreibfläche.
// Der Inhalt sind die bestehenden Solaris-Panels; zentrale.css passt ihr Aussehen an.

// Einstellungen in der Leiste zeigen System und Verbindungen zusammen
const EINSTELLUNGEN = ['system', 'verbindungen']
const EINSTELLUNGEN_ZIEL = { tab: 'settings', section: 'model' }
const passt = (eintrag, ziel) => eintrag.tab === ziel.tab && (ziel.section == null || eintrag.section === ziel.section)

export default function Seite({
  name, logo, akzent, schema = 'dunkel', bereiche, aktuell, onOeffnen, onZentrale, onNavigate, onSuche, onNotHalt, connected,
  inhalt, breit, notice, notHalt, uebersicht, desktop, windowAction, startWindowDrag, resizeEdges, dialoge, version, kopfZusatz, eingabe,
}) {
  const karte = useRef(null)
  const kopf = useRef(null)
  useEffect(() => { karte.current?.scrollTo?.({ top: 0 }) }, [aktuell?.key])

  const bereichVon = ziel => bereiche.find(bereich => bereich.eintraege.some(eintrag => passt(eintrag, ziel)))?.id
  const einstellungen = EINSTELLUNGEN.includes(aktuell?.area)
  // Welcher Leisten-Knopf leuchtet: erst genau dieser Eintrag, sonst der erste Knopf des Bereichs
  const aktiv = einstellungen ? 'einstellungen'
    : (SCHIENE.find(([, , ziel]) => aktuell && passt(aktuell, ziel) && (ziel.section ?? null) === (aktuell.section ?? null))
      ?? SCHIENE.find(([, , ziel]) => bereichVon(ziel) === aktuell?.area))?.[0]
  const gruppen = einstellungen ? EINSTELLUNGEN.map(id => bereiche.find(bereich => bereich.id === id)).filter(Boolean)
    : bereiche.filter(bereich => bereich.id === aktuell?.area)

  return <div className="zj zj-seite" data-schema={schema} data-breit={breit || undefined} style={{ '--zj-akzent': akzent || '#36d6ff' }}>
    {resizeEdges}
    <header ref={kopf} className="zj-kopf"
      onMouseDown={event => desktop && !event.target.closest('button, a, select, input') && startWindowDrag?.(event)}
      onDoubleClick={event => desktop && !event.target.closest('button, a, select, input') && windowAction?.('maximize')}>
      <KopfForm />
      {uebersicht && <Kopfmitte {...uebersicht} onOpenMemory={() => onNavigate?.({ tab: 'memory' })} />}
      <div className="zj-marke">{logo}<span>{(name || 'Solaris').toUpperCase()}</span></div>
      <div className="zj-seitentitel">
        <h1>{aktuell?.label ?? 'Einstellungen'}</h1>
        <span className="zj-leise">{aktuell?.areaLabel && aktuell.area !== 'start' ? aktuell.areaLabel : ''}{version ? ' · Version ' + version : ''}</span>
      </div>
      {notice && <span className="zj-hinweis" data-fehler={notice.error || undefined} role="status">{notice.text}</span>}
      <div className="zj-luecke" />
      <div className="zj-kopf-knoepfe">
        {kopfZusatz}
        {onSuche && <button type="button" className="zj-knopf zj-leer zj-klein" onClick={onSuche} title="Alles durchsuchen (Strg+K)"><Symbol name="suche" />Suchen</button>}
        {onNotHalt && <button type="button" className="zj-knopf zj-gefahr zj-klein" onClick={onNotHalt} disabled={!connected} aria-pressed={notHalt}
          title={notHalt ? 'Not-Halt aufheben' : 'Alles Automatische sofort anhalten'}>{notHalt ? 'Not-Halt aufheben' : '⛔ Not-Halt'}</button>}
      </div>
      {desktop && <div className="zj-fenster">
        <button type="button" onClick={() => windowAction?.('minimize')} aria-label="Minimieren" title="Minimieren">─</button>
        <button type="button" onClick={() => windowAction?.('maximize')} aria-label="Maximieren oder wiederherstellen" title="Maximieren">□</button>
        <button type="button" className="zj-zu" onClick={() => windowAction?.('close')} aria-label="Beenden" title="Beenden">×</button>
      </div>}
    </header>

    <nav className="zj-schiene zj-glas" aria-label="Bereiche">
      <button type="button" onClick={onZentrale} title="Zurück zur Zentrale mit Chat"><Symbol name="chat" /><span>Chat</span></button>
      {SCHIENE.map(([symbol, titel, ziel]) => <button key={titel} type="button" title={titel}
        aria-current={aktiv === symbol ? 'page' : undefined} onClick={() => onNavigate?.(ziel)}>
        <Symbol name={symbol} /><span>{titel}</span></button>)}
      <button type="button" className="zj-unten" aria-current={aktiv === 'einstellungen' ? 'page' : undefined}
        onClick={() => onNavigate?.(EINSTELLUNGEN_ZIEL)} title="Einstellungen">
        <Symbol name="einstellungen" /><span>Einstellungen</span></button>
    </nav>

    <nav className="zj-unterliste zj-glas" aria-label="Unterpunkte">
      {gruppen.map(bereich => <div key={bereich.id} className="zj-untergruppe">
        <h3 className="zj-untertitel-gruppe">{bereich.label}</h3>
        {bereich.eintraege.map(eintrag => <button key={eintrag.key} type="button"
          aria-current={eintrag.key === aktuell?.key ? 'page' : undefined} onClick={() => onOeffnen(eintrag)} title={UNTERPUNKT[eintrag.key]?.[1]}>
          <i aria-hidden="true">{UNTERPUNKT[eintrag.key]?.[0] ?? eintrag.label.slice(0, 1)}</i>
          <span>{eintrag.label}{UNTERPUNKT[eintrag.key] && <small>{UNTERPUNKT[eintrag.key][1]}</small>}</span></button>)}
      </div>)}
    </nav>

    <section ref={karte} className="zj-inhalt zj-glas" aria-label={aktuell?.label}>
      <Fehlergrenze key={aktuell?.key}>{inhalt}</Fehlergrenze>
    </section>
    {eingabe && <Eingabe {...eingabe} mitAntwort />}
    <div className="zj-dialoge">{dialoge}</div>
  </div>
}
