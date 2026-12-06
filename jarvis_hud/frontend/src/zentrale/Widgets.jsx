import React, { useEffect, useState } from 'react'

// Widgets der Zentrale (linke Spalte): Zeit, System, Gedächtnis, Status.
// Sie zeigen nur, was das Solaris-Backend ohnehin schickt (telemetry, memory_facts, voice_status …).

function Zeit() {
  const [jetzt, setJetzt] = useState(() => new Date())
  useEffect(() => {
    const takt = setInterval(() => setJetzt(new Date()), 1000)
    return () => clearInterval(takt)
  }, [])
  return <section className="zj-widget zj-glas" aria-label="Zeit">
    <h2>Zeit</h2>
    <div className="zj-gross">{jetzt.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })}</div>
    <div className="zj-leise">{jetzt.toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long' })}</div>
  </section>
}

function Balken({ titel, prozent, text }) {
  const wert = Number.isFinite(prozent) ? Math.max(0, Math.min(100, prozent)) : null
  return <div className="zj-balken" data-hoch={wert != null && wert >= 85 ? '' : undefined}>
    <span>{titel}{text ? ' · ' + text : wert != null ? ' · ' + Math.round(wert) + ' %' : ''}</span>
    <i role="progressbar" aria-label={titel} aria-valuemin={0} aria-valuemax={100} aria-valuenow={wert ?? undefined}>
      <b style={{ width: (wert ?? 0) + '%' }} /></i>
  </div>
}

function System({ metrics }) {
  const gpu = metrics?.gpus?.[0]
  const ram = metrics?.ram
  const zahl = wert => Number(wert ?? 0).toLocaleString('de-DE', { maximumFractionDigits: 1 })
  return <section className="zj-widget zj-glas" aria-label="System">
    <h2>System</h2>
    {metrics?.cpu == null && !ram && <p className="zj-leise">Noch keine Messwerte.</p>}
    {metrics?.cpu != null && <Balken titel="CPU" prozent={metrics.cpu} />}
    {ram && <Balken titel="Arbeitsspeicher" prozent={ram.percent} text={`${zahl(ram.used_gib)} / ${zahl(ram.total_gib)} GB`} />}
    {gpu && <Balken titel="Grafikkarte" prozent={gpu.percent} />}
    {gpu?.total_mib > 0 && <Balken titel="Grafikspeicher" prozent={gpu.used_mib / gpu.total_mib * 100}
      text={`${zahl(gpu.used_mib / 1024)} / ${zahl(gpu.total_mib / 1024)} GB`} />}
  </section>
}

function Gedaechtnis({ facts, onOpen }) {
  const liste = (facts ?? []).slice(0, 5)
  return <section className="zj-widget zj-glas" aria-label="Gedächtnis">
    <h2>Gedächtnis</h2>
    {!liste.length && <p className="zj-leise">Noch nichts gemerkt.</p>}
    {!!liste.length && <ul className="zj-liste">{liste.map((item, index) =>
      <li key={item.id ?? index}>{String(item.text ?? item).slice(0, 120)}</li>)}</ul>}
    <button type="button" className="zj-knopf zj-leer zj-klein" onClick={onOpen}>{(facts ?? []).length} Notizen · öffnen</button>
  </section>
}

function Status({ modelText, voice, notHalt, schlaf }) {
  const stimme = voice?.muted ? 'stumm' : voice?.always ? 'hört auf das Weckwort' : 'Mikrofon aus'
  return <section className="zj-widget zj-glas" aria-label="Status">
    <h2>Status</h2>
    <ul className="zj-liste">
      <li>KI: {modelText}</li>
      <li>Stimme: {stimme}</li>
      {schlaf && <li>Schlafmodus an</li>}
      {notHalt && <li style={{ color: 'var(--zj-gefahr)' }}>Not-Halt aktiv</li>}
    </ul>
  </section>
}

export default function Widgets({ metrics, facts, modelText, voice, notHalt, schlaf, onOpenMemory }) {
  return <aside className="zj-widgets" aria-label="Widgets">
    <Zeit />
    <System metrics={metrics} />
    <Gedaechtnis facts={facts} onOpen={onOpenMemory} />
    <Status modelText={modelText} voice={voice} notHalt={notHalt} schlaf={schlaf} />
  </aside>
}
