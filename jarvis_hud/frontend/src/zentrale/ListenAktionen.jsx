import React, { useState } from 'react'

export function NameBearbeiten({ name, label, maxLength, speichern, abbrechen }) {
  const [entwurf, setEntwurf] = useState(name)
  const wert = entwurf.trim()
  return <form className="zj-zeilenaktion" onSubmit={event => {
    event.preventDefault()
    if (wert && wert !== name) speichern(wert)
  }} onKeyDown={event => {
    if (event.key === 'Escape') { event.preventDefault(); abbrechen() }
  }}>
    <input autoFocus aria-label={label} value={entwurf} maxLength={maxLength} onChange={event => setEntwurf(event.target.value)} />
    <button type="submit" className="secondary" disabled={!wert || wert === name}>Speichern</button>
    <button type="button" className="secondary" onClick={abbrechen}>Abbrechen</button>
  </form>
}

export function LoeschenBestaetigen({ name, loeschen, abbrechen, gesperrt }) {
  return <div className="zj-zeilenaktion">
    <span>„{name}“ in den Papierkorb verschieben?</span>
    <button type="button" className="zj-knopf zj-gefahr" disabled={gesperrt} onClick={loeschen}>In den Papierkorb</button>
    <button type="button" className="secondary" autoFocus onClick={abbrechen}>Abbrechen</button>
  </div>
}
