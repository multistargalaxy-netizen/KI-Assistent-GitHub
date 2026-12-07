import React, { useEffect, useRef, useState } from 'react'
import '../vendor/leaflet/leaflet-basis.css'
import './welt.css'

// Solaris · Welt – Karte mit Navi (Start → Ziel, Route, Kilometer, Fahrzeit), Live-Ebenen und Nachrichten.
// Daten holt Solaris (backend/werkzeuge/welt.py); die Karte zeichnet Leaflet (BSD-2, unverändert in src/vendor/leaflet).

const ARTEN = [['auto', 'Auto', '🚗'], ['rad', 'Fahrrad', '🚲'], ['fuss', 'Zu Fuß', '🚶']]
const ZUHAUSE = 'solaris-welt-zuhause'
const ANSICHT = 'solaris-welt-ansicht'
const GRUNDKARTE = 'solaris-welt-grundkarte'
const lesen = (schluessel, standard) => { try { return JSON.parse(localStorage.getItem(schluessel)) ?? standard } catch { return standard } }
const merken = (schluessel, wert) => { try { localStorage.setItem(schluessel, JSON.stringify(wert)) } catch {} }
const streetviewLink = (lat, lon) => `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${lat.toFixed(6)},${lon.toFixed(6)}`
const oeffnen = url => window.pywebview?.api?.open_browser ? window.pywebview.api.open_browser(url) : window.open(url, '_blank', 'noopener')
const kurzname = ort => typeof ort === 'string' ? ort : (ort?.name ?? '').split(',').slice(0, 2).join(',')
const escapeHtml = text => String(text ?? '').replace(/[&<>"']/g, z => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[z]))

let leafletLaden = null
function leaflet() {
  leafletLaden ??= import('../vendor/leaflet/leaflet.js').then(() => window.L)
  return leafletLaden
}

function Ortsfeld({ beschriftung, wert, setzen, vorschlaege, suchen, waehlen, aufKarte, karteAktiv, zusatz }) {
  const [offen, setOffen] = useState(false)
  const text = typeof wert === 'string' ? wert : wert?.name ?? ''
  return <div className="zw-ort">
    <label>{beschriftung}
      <div className="zw-ortzeile">
        <input value={text} placeholder="Ort, Adresse oder 52.52, 13.40" onFocus={() => setOffen(true)}
          onBlur={() => setTimeout(() => setOffen(false), 200)}
          onChange={event => { setzen(event.target.value); suchen(event.target.value); setOffen(true) }} />
        <button type="button" className="zw-mini" data-aktiv={karteAktiv || undefined} title="Punkt auf der Karte wählen" onClick={aufKarte}>📍</button>
        {zusatz}
      </div>
    </label>
    {offen && vorschlaege?.length > 0 && typeof wert === 'string' && <ul className="zw-vorschlaege zj-glas">
      {vorschlaege.map((ort, index) => <li key={index}><button type="button" onMouseDown={event => event.preventDefault()}
        onClick={() => { waehlen(ort); setOffen(false) }}>{ort.name}</button></li>)}
    </ul>}
  </div>
}

export default function Welt({ daten, send }) {
  const karteBox = useRef(null)
  const karte = useRef(null)
  const ebenenGruppe = useRef({})
  const routenGruppe = useRef(null)
  const klickZiel = useRef(null)
  const sucheTimer = useRef(null)
  const [bereit, setBereit] = useState(false)
  const [fehler, setFehler] = useState('')
  const [reiter, setReiter] = useState('navi')
  const [start, setStart] = useState(() => lesen(ZUHAUSE, null) ?? '')
  const [ziel, setZiel] = useState('')
  const [art, setArt] = useState('auto')
  const [waehleAufKarte, setWaehleAufKarte] = useState(null)
  const [rechnet, setRechnet] = useState(false)
  const [ebenen, setEbenen] = useState({ erdbeben: false, ereignisse: false, flugzeuge: false })
  const [thema, setThema] = useState('')
  const [zuhause, setZuhause] = useState(() => lesen(ZUHAUSE, null))
  const [grundkarte, setGrundkarte] = useState(() => lesen(GRUNDKARTE, { art: 'karte', namen: true }))
  const grundkarten = useRef({})
  const [versteckt, setVersteckt] = useState(null)
  const [strasse, setStrasse] = useState(null)          // Street-View-Punkt {lat, lon}
  const [svEinrichten, setSvEinrichten] = useState(false)
  const svAktiv = Boolean(daten?.einstellungen?.streetview)
  const svRef = useRef(false)
  svRef.current = svAktiv
  const strassenMarker = useRef(null)
  const route = daten?.route && daten.route !== versteckt ? daten.route : null
  const ersterLauf = useRef(true)
  klickZiel.current = waehleAufKarte

  // Karte anlegen
  useEffect(() => {
    let weg = false
    leaflet().then(L => {
      if (weg || !karteBox.current || karte.current) return
      const ansicht = lesen(ANSICHT, { lat: 51.2, lon: 10.4, zoom: 6 })
      const map = L.map(karteBox.current, { zoomControl: false, worldCopyJump: true, minZoom: 2, maxZoom: 19, attributionControl: true })
      map.attributionControl.setPrefix(false)
      grundkarten.current = {
        karte: L.tileLayer('/welt/karte/karte/{z}/{x}/{y}', { maxZoom: 19, className: 'zw-osm', attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap-Mitwirkende</a>' }),
        satellit: L.tileLayer('/welt/karte/satellit/{z}/{x}/{y}', { maxZoom: 19, maxNativeZoom: 18, attribution: 'Satellit: Esri, Maxar, Earthstar Geographics' }),
        beschriftung: L.tileLayer('/welt/karte/beschriftung/{z}/{x}/{y}', { maxZoom: 19, maxNativeZoom: 18, pane: 'overlayPane' }),
      }
      L.control.zoom({ position: 'bottomleft', zoomInTitle: 'Vergrößern', zoomOutTitle: 'Verkleinern' }).addTo(map)
      map.setView([ansicht.lat, ansicht.lon], ansicht.zoom)
      map.on('moveend', () => { const c = map.getCenter(); merken(ANSICHT, { lat: c.lat, lon: c.lng, zoom: map.getZoom() }) })
      map.on('click', event => {
        const feld = klickZiel.current
        if (!feld) return
        if (feld === 'strasse') {
          const { lat, lng } = event.latlng
          if (svRef.current) setStrasse({ lat, lon: lng })
          else oeffnen(streetviewLink(lat, lng))
          setWaehleAufKarte(null)
          return
        }
        const punkt = { name: `Punkt ${event.latlng.lat.toFixed(5)}, ${event.latlng.lng.toFixed(5)}`, lat: event.latlng.lat, lon: event.latlng.lng }
        feld === 'start' ? setStart(punkt) : setZiel(punkt)
        setWaehleAufKarte(null)
      })
      routenGruppe.current = L.layerGroup().addTo(map)
      for (const name of ['erdbeben', 'ereignisse', 'flugzeuge']) ebenenGruppe.current[name] = L.layerGroup().addTo(map)
      karte.current = map
      setBereit(true)
      setTimeout(() => map.invalidateSize(), 50)
    }).catch(() => setFehler('Die Karte konnte nicht geladen werden.'))
    return () => { weg = true; karte.current?.remove(); karte.current = null }
  }, [])
  useEffect(() => {
    if (!karte.current || !karteBox.current) return
    const beobachter = new ResizeObserver(() => karte.current?.invalidateSize())
    beobachter.observe(karteBox.current)
    return () => beobachter.disconnect()
  }, [bereit])
  useEffect(() => { karteBox.current?.classList.toggle('leaflet-crosshair', Boolean(waehleAufKarte)) }, [waehleAufKarte])
  // Grundkarte: Karte oder Satellit (mit oder ohne Ortsnamen)
  useEffect(() => {
    const map = karte.current, g = grundkarten.current
    if (!bereit || !map || !g.karte) return
    const satellit = grundkarte.art === 'satellit'
    for (const [name, ebene] of Object.entries(g)) {
      const soll = name === 'karte' ? !satellit : name === 'satellit' ? satellit : satellit && grundkarte.namen
      if (soll && !map.hasLayer(ebene)) ebene.addTo(map)
      if (!soll && map.hasLayer(ebene)) map.removeLayer(ebene)
    }
    g.beschriftung.bringToFront?.()
    merken(GRUNDKARTE, grundkarte)
  }, [grundkarte, bereit])

  // Route zeichnen
  useEffect(() => {
    const L = window.L
    if (!bereit || !L || !routenGruppe.current) return
    setRechnet(false)
    routenGruppe.current.clearLayers()
    if (!route?.linie?.length) return
    const farbe = getComputedStyle(karteBox.current).getPropertyValue('--zj-akzent').trim() || '#36d6ff'
    L.polyline(route.linie, { color: '#000', weight: 9, opacity: .45 }).addTo(routenGruppe.current)
    const linie = L.polyline(route.linie, { color: farbe, weight: 5, opacity: .95 }).addTo(routenGruppe.current)
    const punkt = (ort, text, klasse) => L.marker([ort.lat, ort.lon], {
      icon: L.divIcon({ className: '', html: `<span class="zw-pin ${klasse}">${text}</span>`, iconSize: [28, 28], iconAnchor: [14, 14] }),
    }).bindTooltip(escapeHtml(kurzname(ort)), { direction: 'top', offset: [0, -14] }).addTo(routenGruppe.current)
    punkt(route.start, 'A', 'zw-pin-a')
    punkt(route.ziel, 'B', 'zw-pin-b')
    karte.current.fitBounds(linie.getBounds(), { padding: [50, 50] })
    if (typeof start === 'string' && !start) setStart(route.start)
    if (typeof ziel === 'string' && !ziel) setZiel(route.ziel)
  }, [route, bereit])

  // Live-Ebenen zeichnen
  useEffect(() => {
    const L = window.L, ebene = daten?.ebene
    if (!bereit || !L || !ebene || !ebenenGruppe.current[ebene.name]) return
    const gruppe = ebenenGruppe.current[ebene.name]
    gruppe.clearLayers()
    if (!ebenen[ebene.name]) return
    for (const p of ebene.punkte ?? []) {
      if (ebene.name === 'erdbeben') {
        L.circleMarker([p.lat, p.lon], { radius: 3 + Math.max(0, p.staerke - 2) * 3, color: '#ff6b7a', weight: 1, fillColor: '#ff6b7a', fillOpacity: .45 })
          .bindPopup(`<b>Stärke ${String(p.staerke).replace('.', ',')}</b><br>${escapeHtml(p.ort)}<br><small>${new Date(p.zeit * 1000).toLocaleString('de-DE')}</small>`).addTo(gruppe)
      } else if (ebene.name === 'ereignisse') {
        const farbe = { Brand: '#ff9a3c', Vulkan: '#ff4f4f', Sturm: '#7fb2ff' }[p.art] ?? '#ffd35d'
        L.circleMarker([p.lat, p.lon], { radius: 6, color: farbe, weight: 2, fillColor: farbe, fillOpacity: .35 })
          .bindPopup(`<b>${escapeHtml(p.art)}</b><br>${escapeHtml(p.titel)}<br><small>${escapeHtml(p.zeit)}</small>`).addTo(gruppe)
      } else {
        L.marker([p.lat, p.lon], { icon: L.divIcon({ className: '', html: `<span class="zw-flug" style="transform:rotate(${p.kurs}deg)">✈</span>`, iconSize: [18, 18], iconAnchor: [9, 9] }) })
          .bindTooltip(`${escapeHtml(p.kennung || 'unbekannt')}${p.hoehe ? ' · ' + p.hoehe.toLocaleString('de-DE') + ' m' : ''}${p.typ ? ' · ' + escapeHtml(p.typ) : ''}`).addTo(gruppe)
      }
    }
  }, [daten?.ebene, bereit])

  // Ebenen laden und aktuell halten (Flugverkehr alle 30 s und nach dem Verschieben der Karte)
  const ebeneLaden = name => {
    const c = karte.current?.getCenter()
    send('wz_welt_ebene', { ebene: name, lat: c?.lat, lon: c?.lng })
  }
  useEffect(() => {
    if (!bereit) return
    for (const [name, an] of Object.entries(ebenen)) {
      if (an) ebeneLaden(name)
      else ebenenGruppe.current[name]?.clearLayers()
    }
    if (!ebenen.flugzeuge) return
    const takt = setInterval(() => ebeneLaden('flugzeuge'), 30000)
    const bewegt = () => ebeneLaden('flugzeuge')
    karte.current.on('moveend', bewegt)
    return () => { clearInterval(takt); karte.current?.off('moveend', bewegt) }
  }, [ebenen, bereit])
  useEffect(() => { if (reiter === 'news' && !daten?.news) send('wz_welt_news', {}) }, [reiter])

  const suchen = (feld, text) => {
    clearTimeout(sucheTimer.current)
    if (String(text).trim().length < 3) return
    sucheTimer.current = setTimeout(() => send('wz_welt_orte', { text, feld }), 700)
  }
  const berechnen = () => {
    if (!start || !ziel) return
    setRechnet(true)
    send('wz_welt_route', { start, ziel, art })
    setTimeout(() => setRechnet(false), 30000)
  }
  useEffect(() => {  // anderes Verkehrsmittel → gleich neu rechnen
    if (ersterLauf.current) { ersterLauf.current = false; return }
    if (route) berechnen()
  }, [art])
  useEffect(() => { setRechnet(false) }, [daten?.fehlerzeit])
  const vorschlaege = feld => daten?.feld === feld ? daten?.orte : null
  const zuhauseFestlegen = () => {
    if (!start) return
    setZuhause(start)
    merken(ZUHAUSE, start)
    send('wz_welt_einstellungen', { daten: { zuhause: start } })  // auch für „Was kostet die Fahrt nach …?“
  }
  useEffect(() => { send('wz_welt_einstellungen', {}) }, [])
  useEffect(() => {  // Zuhause aus Solaris übernehmen (z. B. nach Neuinstallation des Fensters)
    const z = daten?.einstellungen?.zuhause
    if (z && !zuhause) { setZuhause(z); merken(ZUHAUSE, z); if (!start) setStart(z) }
  }, [daten?.einstellungen])
  // Street-View-Punkt auf der Karte markieren
  useEffect(() => {
    const map = karte.current, L = window.L
    if (!map || !L) return
    strassenMarker.current?.remove()
    strassenMarker.current = strasse ? L.circleMarker([strasse.lat, strasse.lon], { radius: 8, color: '#fbbf24', weight: 3, fillColor: '#fbbf24', fillOpacity: .5 }).addTo(map) : null
  }, [strasse, bereit])
  useEffect(() => { if (!svAktiv) setStrasse(null) }, [svAktiv])
  const hinweis = daten?.ebene && ebenen[daten.ebene.name] ? daten.ebene.satz : ''

  return <div className="zw">
    <div className="zw-karte" ref={karteBox} aria-label="Karte">
      {!bereit && <div className="zw-laden">{fehler || 'Karte wird geladen …'}</div>}
    </div>
    {bereit && <div className="zw-grundkarte" role="radiogroup" aria-label="Kartenansicht">
      {[['karte', 'Karte'], ['satellit', 'Satellit']].map(([id, titel]) => <button key={id} type="button" role="radio" aria-checked={grundkarte.art === id}
        onClick={() => setGrundkarte({ ...grundkarte, art: id })}>{titel}</button>)}
      {grundkarte.art === 'satellit' && <label title="Orts- und Ländernamen über dem Satellitenbild">
        <input type="checkbox" checked={grundkarte.namen} onChange={event => setGrundkarte({ ...grundkarte, namen: event.target.checked })} /> Namen</label>}
      <button type="button" className="zw-sv-knopf" aria-pressed={waehleAufKarte === 'strasse'}
        title={svAktiv ? 'Street View: auf eine Straße klicken' : 'Street View: auf eine Straße klicken – öffnet im Browser (in Solaris nur mit eigenem Google-Schlüssel)'}
        onClick={() => setWaehleAufKarte(waehleAufKarte === 'strasse' ? null : 'strasse')}>Street View</button>
    </div>}
    {strasse && svAktiv && <div className="zw-strasse" role="dialog" aria-label="Street View">
      <div className="zw-strasse-kopf">
        <b>Street View</b><span>{strasse.lat.toFixed(5)}, {strasse.lon.toFixed(5)}</span>
        <button type="button" className="zw-link" onClick={() => oeffnen(streetviewLink(strasse.lat, strasse.lon))}>Im Browser öffnen</button>
        <button type="button" className="zj-knopf zj-klein zj-leer" onClick={() => setWaehleAufKarte('strasse')}>Anderer Punkt</button>
        <button type="button" className="zj-knopf zj-klein zj-leer" aria-label="Street View schließen" onClick={() => setStrasse(null)}>✕</button>
      </div>
      <iframe key={`${strasse.lat},${strasse.lon}`} title="Google Street View" allowFullScreen referrerPolicy="strict-origin-when-cross-origin"
        src={`/welt/strassenansicht?lat=${strasse.lat.toFixed(6)}&lon=${strasse.lon.toFixed(6)}`} />
      <p className="zw-strasse-fuss">Gibt es an diesem Punkt keine Aufnahme, zeigt Google einen Hinweis – dann näher an eine Straße klicken.</p>
    </div>}
    {svEinrichten && <StreetViewEinrichten aktiv={svAktiv} send={send} schliessen={() => setSvEinrichten(false)} />}
    {waehleAufKarte === 'strasse' && <div className="zw-banner">
      {svAktiv ? 'Klick auf eine Straße zeigt Street View.' : 'Klick auf eine Straße öffnet Street View im Browser.'}
      <button type="button" className="zw-link" onClick={() => setSvEinrichten(true)}>{svAktiv ? 'Schlüssel' : 'In Solaris anzeigen …'}</button>
      <button type="button" className="zj-knopf zj-klein zj-leer" onClick={() => setWaehleAufKarte(null)}>Abbrechen</button></div>}
    {waehleAufKarte && waehleAufKarte !== 'strasse' && <div className="zw-banner">Klick auf die Karte setzt den {waehleAufKarte === 'start' ? 'Start' : 'Ziel'}punkt.
      <button type="button" className="zj-knopf zj-klein zj-leer" onClick={() => setWaehleAufKarte(null)}>Abbrechen</button></div>}

    <aside className="zw-seite zj-glas" aria-label="Navi, Ebenen und Nachrichten">
      <div className="zs-reiter" role="tablist">
        {[['navi', 'Navi'], ['ebenen', 'Live-Ebenen'], ['news', 'Nachrichten']].map(([id, titel]) =>
          <button key={id} type="button" role="tab" aria-selected={reiter === id} onClick={() => setReiter(id)}>{titel}</button>)}
      </div>

      {reiter === 'navi' && <div className="zw-navi">
        <Ortsfeld beschriftung="Start" wert={start} setzen={setStart} vorschlaege={vorschlaege('start')} suchen={text => suchen('start', text)}
          waehlen={setStart} aufKarte={() => setWaehleAufKarte(waehleAufKarte === 'start' ? null : 'start')} karteAktiv={waehleAufKarte === 'start'}
          zusatz={zuhause && <button type="button" className="zw-mini" title={'Zuhause: ' + kurzname(zuhause)} onClick={() => setStart(zuhause)}>⌂</button>} />
        <button type="button" className="zw-tauschen" title="Start und Ziel tauschen" onClick={() => { setStart(ziel); setZiel(start) }}>⇅</button>
        <Ortsfeld beschriftung="Ziel" wert={ziel} setzen={setZiel} vorschlaege={vorschlaege('ziel')} suchen={text => suchen('ziel', text)}
          waehlen={setZiel} aufKarte={() => setWaehleAufKarte(waehleAufKarte === 'ziel' ? null : 'ziel')} karteAktiv={waehleAufKarte === 'ziel'} />
        <div className="zw-arten" role="radiogroup" aria-label="Verkehrsmittel">
          {ARTEN.map(([id, titel, symbol]) => <button key={id} type="button" role="radio" aria-checked={art === id} onClick={() => setArt(id)}>
            <span aria-hidden="true">{symbol}</span> {titel}</button>)}
        </div>
        <div className="zw-reihe">
          <button type="button" className="zj-knopf zj-klein zs-start" disabled={!start || !ziel || rechnet} onClick={berechnen}>
            {rechnet ? 'Berechne …' : 'Route berechnen'}</button>
          {route && <button type="button" className="zj-knopf zj-klein zj-leer" onClick={() => setVersteckt(daten.route)}>Route ausblenden</button>}
          <button type="button" className="zw-link" disabled={!start} onClick={zuhauseFestlegen} title="Den Start als Zuhause merken (nur auf diesem PC)">
            Start als Zuhause merken</button>
        </div>

        {daten?.fehler && rechnet === false && daten.fehlerzeit > (route?.zeit ?? 0) && <p className="zs-fehler">{daten.fehler}</p>}
        {route && <div className="zw-ergebnis">
          <div className="zw-zahlen">
            <div><b>{route.strecke}</b><small>Strecke</small></div>
            <div><b>{route.dauer}</b><small>{route.art_name}</small></div>
            <div><b>{route.ankunft}</b><small>Ankunft ca.</small></div>
          </div>
          <p className="zs-leise">{kurzname(route.start)} → {kurzname(route.ziel)} · Luftlinie {route.luftlinie}</p>
          <Reisekosten route={route} daten={daten} send={send} karte={karte} />
          <details className="zw-anweisungen"><summary>Fahranweisungen ({route.schritte.length})</summary>
          <ol className="zw-schritte">
            {route.schritte.map((schritt, index) => <li key={index}>
              <button type="button" onClick={() => schritt.lat != null && karte.current?.flyTo([schritt.lat, schritt.lon], 16)}>
                <span>{schritt.text}</span>{schritt.meter > 0 && <small>{schritt.strecke}</small>}</button></li>)}
          </ol></details>
          <button type="button" className="zw-link" onClick={() => oeffnen(`https://www.openstreetmap.org/directions?engine=fossgis_osrm_${{ auto: 'car', rad: 'bike', fuss: 'foot' }[route.art]}&route=${route.start.lat}%2C${route.start.lon}%3B${route.ziel.lat}%2C${route.ziel.lon}`)}>
            Auf OpenStreetMap öffnen</button>
        </div>}
        <p className="zs-leise">Tipp: Sag einfach „Route von Berlin nach Hamburg“ – Talos öffnet die Karte und nennt Strecke und Fahrzeit.
          „Was kostet die Fahrt nach Hamburg?“ rechnet mit deinen Kosten-Einstellungen. Routen ohne Verkehrslage; Orte und Routen kommen von OpenStreetMap.</p>
      </div>}

      {reiter === 'ebenen' && <div className="zw-ebenen">
        {[['erdbeben', 'Erdbeben (24 Std.)'], ['ereignisse', 'Brände, Vulkane, Stürme'], ['flugzeuge', 'Flugverkehr (Kartenmitte)']].map(([id, titel]) =>
          <label key={id} className="zs-haken"><input type="checkbox" checked={ebenen[id]} onChange={event => setEbenen({ ...ebenen, [id]: event.target.checked })} /> {titel}</label>)}
        {hinweis && <p className="zw-satz">{hinweis}</p>}
        <p className="zs-leise">Quellen: USGS, NASA EONET, adsb.fi. Flugverkehr wird alle 30 Sekunden und beim Verschieben der Karte aktualisiert.</p>
      </div>}

      {reiter === 'news' && <div className="zw-news">
        <form className="zw-reihe" onSubmit={event => { event.preventDefault(); send('wz_welt_news', { thema }) }}>
          <input value={thema} onChange={event => setThema(event.target.value)} placeholder="Thema (leer = Schlagzeilen)" />
          <button type="submit" className="zj-knopf zj-klein">Laden</button>
        </form>
        <ul>{(daten?.news?.eintraege ?? []).map((item, index) => <li key={index}>
          <button type="button" onClick={() => oeffnen(item.link)} title={item.text}>{item.titel}</button>
          <small>{item.quelle}{item.zeit ? ' · ' + new Date(item.zeit * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : ''}</small>
        </li>)}</ul>
        {!daten?.news && <p className="zs-leise">Lade Schlagzeilen …</p>}
      </div>}
      <p className="zw-quelle">Karte: © OpenStreetMap-Mitwirkende · Satellit: Esri, Maxar, Earthstar Geographics. Die Dienste erfahren deine IP-Adresse und den Kartenausschnitt.</p>
    </aside>
  </div>
}


// ---------------------------------------------------------------- Reisekosten (Sprit, Zug, Unterkunft)
const zahlDe = wert => String(wert ?? '').replace('.', ',')
const euro = betrag => betrag == null ? '–' : Number(betrag).toLocaleString('de-DE', { style: 'currency', currency: 'EUR' })
const uhr = text => { const d = new Date(text); return isNaN(d) ? '' : d.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' }) }

function Reisekosten({ route, daten, send, karte }) {
  const [e, setE] = useState(null)
  const [offen, setOffen] = useState(false)
  const [zugpreis, setZugpreis] = useState(null)
  const timer = useRef(null)
  const markierungen = useRef(null)
  const kosten = daten?.kosten?.meter === route.meter ? daten.kosten : null
  useEffect(() => { if (daten?.einstellungen && !e) setE(daten.einstellungen) }, [daten?.einstellungen])
  useEffect(() => { setZugpreis(null) }, [route])
  useEffect(() => {  // neu rechnen bei neuer Route, anderen Einstellungen oder Bahnpreis
    if (!e) return
    clearTimeout(timer.current)
    timer.current = setTimeout(() => send('wz_welt_kosten', { meter: route.meter, daten: e, zugpreis }), 250)
  }, [route, e, zugpreis])
  // günstigster Bahnpreis → Rechnung
  useEffect(() => {
    const preise = (daten?.zug?.fahrten ?? []).map(f => f.preis).filter(Boolean)
    if (daten?.zug && !daten.zug.fehler) setZugpreis(preise.length ? Math.min(...preise) : null)
  }, [daten?.zug])
  // Unterkünfte auf der Karte
  useEffect(() => {
    const L = window.L, map = karte.current
    if (!L || !map) return
    markierungen.current ??= L.layerGroup().addTo(map)
    markierungen.current.clearLayers()
    for (const u of daten?.unterkuenfte?.liste ?? []) {
      L.circleMarker([u.lat, u.lon], { radius: 6, color: '#c58cff', weight: 2, fillColor: '#c58cff', fillOpacity: .4 })
        .bindTooltip(`${escapeHtml(u.name)} · ${escapeHtml(u.art)}${u.sterne ? ' · ' + escapeHtml(u.sterne) + '★' : ''}`).addTo(markierungen.current)
    }
  }, [daten?.unterkuenfte])
  useEffect(() => () => { markierungen.current?.remove(); markierungen.current = null }, [])
  if (!e) return null
  const aendern = felder => {
    const neu = { ...e, ...felder }
    setE(neu)
    send('wz_welt_einstellungen', { daten: felder })
  }
  const auto = kosten?.auto, zug = kosten?.zug, sprit = kosten?.sprit
  return <div className="zw-kosten">
    <div className="zw-kostenkopf"><b>Reisekosten</b>
      <span className="zs-leise">{e.personen} {e.personen === 1 ? 'Person' : 'Personen'} · {e.rueckfahrt ? 'hin & zurück' : 'einfach'}{e.naechte ? ` · ${e.naechte} ${e.naechte === 1 ? 'Nacht' : 'Nächte'}` : ''}</span>
      <button type="button" className="zw-link" onClick={() => setOffen(!offen)}>{offen ? 'fertig' : 'anpassen'}</button></div>
    {offen && <div className="zw-kostenform">
      <label>Antrieb<select value={e.kraftstoff} onChange={ev => aendern({ kraftstoff: ev.target.value })}>
        <option value="super">Super E5</option><option value="e10">Super E10</option><option value="diesel">Diesel</option><option value="strom">Strom</option></select></label>
      <label>Verbrauch ({e.kraftstoff === 'strom' ? 'kWh' : 'l'}/100 km)<input type="number" step="0.1" min="1" max="60" value={e.verbrauch}
        onChange={ev => aendern({ verbrauch: ev.target.value })} /></label>
      {e.kraftstoff === 'strom' && <label>Strompreis (€/kWh)<input type="number" step="0.01" min="0.05" max="2" value={e.strompreis}
        onChange={ev => aendern({ strompreis: ev.target.value })} /></label>}
      <label>Personen<input type="number" min="1" max="9" value={e.personen} onChange={ev => aendern({ personen: Number(ev.target.value) })} /></label>
      <label>Nächte<input type="number" min="0" max="30" value={e.naechte} onChange={ev => aendern({ naechte: Number(ev.target.value) })} /></label>
      <label>Preis pro Nacht (€, Richtwert)<input type="number" min="0" max="2000" step="5" value={e.preis_nacht} onChange={ev => aendern({ preis_nacht: ev.target.value })} /></label>
      <label>Zug-Schätzung (€/km pro Person)<input type="number" min="0.02" max="1" step="0.01" value={e.zug_preis_km} onChange={ev => aendern({ zug_preis_km: ev.target.value })} /></label>
      <label className="zs-haken"><input type="checkbox" checked={e.rueckfahrt} onChange={ev => aendern({ rueckfahrt: ev.target.checked })} /> Hin- und Rückfahrt</label>
    </div>}
    {!kosten && <p className="zs-leise">Rechne …</p>}
    {kosten && <div className="zw-kostenkarten">
      <div className="zw-kostenkarte">
        <span>🚗 Auto</span>
        {auto ? <>
          <b>{euro(auto.gesamt)}</b>
          <small>Sprit {euro(auto.kosten)} · {zahlDe(auto.menge)} {auto.einheit} à {euro(auto.preis)}{e.personen > 1 ? ` · ${euro(auto.pro_person)} p. P.` : ''}</small>
        </> : <small>{sprit?.fehler || 'Kein Spritpreis verfügbar.'}</small>}
      </div>
      <div className="zw-kostenkarte">
        <span>🚆 Zug</span>
        <b>{euro(zug.gesamt)}</b>
        <small>Fahrkarten {euro(zug.kosten)} ({zug.art}){e.personen > 1 ? ` · ${euro(zug.pro_person)} p. P.` : ''}</small>
      </div>
    </div>}
    {kosten?.naechte > 0 && <p className="zs-leise">Enthalten: Unterkunft {euro(kosten.unterkunft)} ({kosten.naechte} × {euro(e.preis_nacht)}, eigener Richtwert).</p>}
    {sprit?.stand && <p className="zs-leise">Spritpreis: {sprit.quelle}, Stand {sprit.stand.slice(8, 10)}.{sprit.stand.slice(5, 7)}. {sprit.stand.slice(11, 16)} Uhr. Maut, Parken und Verschleiß sind nicht enthalten.</p>}

    <div className="zw-reihe">
      <button type="button" className="zj-knopf zj-klein zj-leer" onClick={() => send('wz_welt_zug', { start: route.start, ziel: route.ziel })}>Zugverbindungen</button>
      <button type="button" className="zj-knopf zj-klein zj-leer" onClick={() => send('wz_welt_unterkuenfte', { lat: route.ziel.lat, lon: route.ziel.lon, name: route.ziel.name })}>Unterkünfte am Ziel</button>
    </div>
    {daten?.zug && <div className="zw-zug">
      {daten.zug.fehler ? <>
        <p className="zs-fehler">{daten.zug.fehler}</p>
        {daten.zug.link && <button type="button" className="zw-link" onClick={() => oeffnen(daten.zug.link)}>Auf bahn.de suchen und buchen</button>}
      </> : <>
        <p className="zs-leise">{daten.zug.von} → {daten.zug.nach}</p>
        <ul>{daten.zug.fahrten.map((f, i) => <li key={i}><b>{uhr(f.ab)} → {uhr(f.an)}</b>
          <span>{f.zuege.join(' · ')}{f.umstiege ? ` · ${f.umstiege}× umsteigen` : ' · direkt'}</span>
          <em>{f.preis ? 'ab ' + euro(f.preis) : 'Preis auf bahn.de'}</em></li>)}</ul>
        {!daten.zug.fahrten.length && <p className="zs-leise">Keine Verbindung gefunden.</p>}
        <button type="button" className="zw-link" onClick={() => oeffnen(daten.zug.link)}>Auf bahn.de suchen und buchen</button>
      </>}
    </div>}
    {daten?.unterkuenfte && <div className="zw-unterkunft">
      {daten.unterkuenfte.fehler && <p className="zs-fehler">{daten.unterkuenfte.fehler}</p>}
      <ul>{daten.unterkuenfte.liste.slice(0, 15).map((u, i) => <li key={i}>
        <button type="button" onClick={() => karte.current?.flyTo([u.lat, u.lon], 17)}><b>{u.name}</b>
          <span>{u.art}{u.sterne ? ` · ${u.sterne}★` : ''} · {zahlDe(u.km)} km</span></button>
        {u.webseite && <button type="button" className="zw-link" onClick={() => oeffnen(u.webseite)}>Webseite</button>}</li>)}</ul>
      {!daten.unterkuenfte.liste.length && !daten.unterkuenfte.fehler && <p className="zs-leise">Keine Unterkünfte im Umkreis von 3 km eingetragen.</p>}
      <button type="button" className="zw-link" onClick={() => oeffnen(daten.unterkuenfte.booking)}>Preise auf Booking.com ansehen</button>
      <p className="zs-leise">Unterkünfte aus OpenStreetMap, ohne Preise – Live-Preise gibt es nicht frei.</p>
    </div>}
  </div>
}


// Eigener Google-Schlüssel für Street View in Solaris. Er wird nur in den Zugängen dieses Windows-Benutzers gespeichert
// (Ordner .runtime, nie in Pakete oder auf GitHub) und nie ans Frontend zurückgegeben.
function StreetViewEinrichten({ aktiv, send, schliessen }) {
  const [wert, setWert] = useState('')
  const gueltig = /^AIza[0-9A-Za-z_-]{35}$/.test(wert.trim())
  return <div className="zw-sv-einrichten zj-glas" role="dialog" aria-label="Street View einrichten">
    <div className="zw-strasse-kopf"><b>Street View in Solaris</b>
      <button type="button" className="zj-knopf zj-klein zj-leer" aria-label="Schließen" onClick={schliessen}>✕</button></div>
    <p>{aktiv ? 'Ein Schlüssel ist eingetragen. Street View erscheint direkt über der Karte.'
      : 'Ohne Schlüssel öffnet Street View im Browser. Mit deinem eigenen, kostenlosen Google-Schlüssel erscheint es direkt hier.'}</p>
    {!aktiv && <ol>
      <li>In der Google Cloud Console ein Projekt anlegen (Google verlangt ein Rechnungskonto; die Maps Embed API selbst kostet nichts).</li>
      <li>„Maps Embed API“ aktivieren und unter „Anmeldedaten“ einen API-Schlüssel erstellen.</li>
      <li>Den Schlüssel am besten auf „Maps Embed API“ beschränken und hier einfügen.</li>
    </ol>}
    {!aktiv && <button type="button" className="zw-link" onClick={() => oeffnen('https://console.cloud.google.com/apis/library/maps-embed-backend.googleapis.com')}>Google Cloud Console öffnen</button>}
    <form onSubmit={event => { event.preventDefault(); if (gueltig) { send('wz_welt_streetview', { schluessel: wert.trim() }); setWert(''); schliessen() } }}>
      <input type="password" autoComplete="off" spellCheck={false} placeholder={aktiv ? 'Neuen Schlüssel einfügen (AIza…)' : 'Schlüssel einfügen (AIza…)'}
        value={wert} onChange={event => setWert(event.target.value)} aria-label="Google-Schlüssel" />
      <button type="submit" className="zj-knopf zj-klein" disabled={!gueltig}>Speichern</button>
      {aktiv && <button type="button" className="zj-knopf zj-klein zj-leer" onClick={() => { send('wz_welt_streetview', { schluessel: '' }); schliessen() }}>Schlüssel entfernen</button>}
    </form>
    {wert && !gueltig && <p className="zs-fehler">Ein Google-Schlüssel beginnt mit „AIza“ und hat 39 Zeichen.</p>}
    <p className="zs-leise">Der Schlüssel bleibt nur bei diesem Windows-Benutzer. Google erfährt beim Anzeigen deine IP-Adresse und den Ort.</p>
  </div>
}
