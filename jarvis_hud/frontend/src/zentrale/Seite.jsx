import React, { useEffect, useRef } from 'react'
import Symbol, { BEREICH_SYMBOL } from './Symbole.jsx'
import './zentrale.css'

// Solaris · Seite – alle Bereiche außerhalb der Zentrale (Einstellungen, Gedächtnis, Werkzeuge …) im selben Stil:
// großer Kopf mit Logo, links die Liste der Bereiche, rechts eine Glas-Karte mit dem Inhalt.
// Der Inhalt sind die bestehenden Solaris-Panels; zentrale.css passt ihr Aussehen an.

export default function Seite({
  name, logo, akzent, schema = 'dunkel', bereiche, aktuell, onOeffnen, onZentrale, inhalt, breit, notice, notHalt,
  desktop, windowAction, startWindowDrag, resizeEdges, dialoge, version, kopfZusatz,
}) {
  const karte = useRef(null)
  useEffect(() => { karte.current?.scrollTo?.({ top: 0 }) }, [aktuell?.key])

  return <div className="zj zj-seite" data-schema={schema} style={{ '--zj-akzent': akzent || '#36d6ff' }}>
    {resizeEdges}
    <header className="zj-seitenkopf"
      onMouseDown={event => desktop && !event.target.closest('button, a') && startWindowDrag?.(event)}
      onDoubleClick={event => desktop && !event.target.closest('button, a') && windowAction?.('maximize')}>
      <div className="zj-seitenring" aria-hidden="true">{logo}</div>
      <div className="zj-seitentitel">
        <h1>{aktuell?.label ?? 'Einstellungen'}</h1>
        <p className="zj-leise">
          {aktuell?.areaLabel && aktuell.area !== 'start' ? aktuell.areaLabel + ' · ' : ''}
          <button type="button" className="zj-link" onClick={onZentrale}>zurück zur Zentrale</button>
          {' · '}Alles bleibt auf diesem PC{version ? ' · Version ' + version : ''} · {name || 'Solaris'}
        </p>
      </div>
      {notHalt && <span className="zj-abzeichen" data-art="halt">NOT-HALT</span>}
      {notice && <span className="zj-hinweis" data-fehler={notice.error || undefined} role="status">{notice.text}</span>}
      {kopfZusatz && <div className="zj-kopf-knoepfe zj-seite-zusatz">{kopfZusatz}</div>}
      {desktop && <div className="zj-fenster">
        <button type="button" onClick={() => windowAction?.('minimize')} aria-label="Minimieren" title="Minimieren">─</button>
        <button type="button" onClick={() => windowAction?.('maximize')} aria-label="Maximieren oder wiederherstellen" title="Maximieren">□</button>
        <button type="button" className="zj-zu" onClick={() => windowAction?.('close')} aria-label="Beenden" title="Beenden">×</button>
      </div>}
    </header>

    <div className="zj-seitenraster" data-breit={breit || undefined}>
      <nav className="zj-bereiche zj-glas" aria-label="Bereiche">
        <button type="button" className="zj-bereich" onClick={onZentrale} title="Zentrale"><Symbol name="zurueck" /><span>Zentrale</span></button>
        {bereiche.map(bereich => {
          const offen = bereich.id === aktuell?.area
          return <div key={bereich.id} className="zj-bereichsgruppe" data-offen={offen || undefined}>
            <button type="button" className="zj-bereich" title={bereich.label} aria-expanded={offen} aria-current={offen && bereich.eintraege.length === 1 ? 'page' : undefined}
              onClick={() => onOeffnen(bereich.eintraege[0])}>
              <Symbol name={BEREICH_SYMBOL[bereich.id] ?? 'start'} /><span>{bereich.label}</span>
              {bereich.eintraege.length > 1 && <i className="zj-zahl">{bereich.eintraege.length}</i>}
            </button>
            {offen && bereich.eintraege.length > 1 && <div className="zj-unterpunkte">
              {bereich.eintraege.map(eintrag => <button key={eintrag.key} type="button"
                aria-current={eintrag.key === aktuell?.key ? 'page' : undefined} onClick={() => onOeffnen(eintrag)}>{eintrag.label}</button>)}
            </div>}
          </div>
        })}
      </nav>

      <section ref={karte} className="zj-inhalt zj-glas" aria-label={aktuell?.label}>
        <h2 className="zj-inhaltstitel"><Symbol name={BEREICH_SYMBOL[aktuell?.area] ?? 'einstellungen'} />{aktuell?.label}</h2>
        {inhalt}
      </section>
    </div>
    <div className="zj-dialoge">{dialoge}</div>
  </div>
}
