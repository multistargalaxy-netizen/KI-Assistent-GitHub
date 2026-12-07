import React, { useState } from 'react'
import { LoeschenBestaetigen, NameBearbeiten } from './ListenAktionen.jsx'

export default function GespraechZeile({ item, aktuell, busy, send, oeffnen, aktualisieren, exportieren, children }) {
  const [aktion, setAktion] = useState('')
  const abbrechen = () => setAktion('')
  const aendern = (typ, daten) => {
    if (!send(typ, { conversation: item.id, ...daten })) return
    abbrechen()
    aktualisieren?.()
  }
  return <div className="studio-row" data-aktuell={aktuell || undefined}>
    <button type="button" className="studio-row-main" disabled={busy} onClick={() => oeffnen(item.id)}>
      <strong>{item.pinned ? '★ ' : ''}{item.title}</strong>
      <span>{new Date(item.updated * 1000).toLocaleString('de-DE')} · {Math.ceil(item.count / 2)} Fragen</span>
    </button>
    <div className="studio-row-tools">
      {children}
      <button type="button" className="text-button" aria-pressed={Boolean(item.pinned)}
        onClick={() => aendern('studio_pin', { pinned: !item.pinned })}>{item.pinned ? 'Anheftung lösen' : 'Anheften'}</button>
      <button type="button" className="text-button" onClick={() => setAktion('name')}>Umbenennen</button>
      <button type="button" className="text-button danger" disabled={busy} onClick={() => setAktion('loeschen')}>Löschen</button>
      {exportieren && <details className="zj-zeilenexport">
        <summary>Export</summary>
        <div className="studio-row-tools">
          <button type="button" className="text-button" onClick={() => send('studio_export', { conversation: item.id })}>Kopieren</button>
          <button type="button" className="text-button" onClick={() => send('studio_export_file', { conversation: item.id, format: 'docx' })}>Word</button>
          <button type="button" className="text-button" onClick={() => send('studio_export_file', { conversation: item.id, format: 'pdf' })}>PDF</button>
        </div>
      </details>}
    </div>
    {aktion === 'name' && <NameBearbeiten name={item.title} label="Gesprächstitel" maxLength={120}
      speichern={title => aendern('studio_rename', { title })} abbrechen={abbrechen} />}
    {aktion === 'loeschen' && <LoeschenBestaetigen name={item.title} gesperrt={busy}
      loeschen={() => aendern('studio_delete', {})} abbrechen={abbrechen} />}
  </div>
}
