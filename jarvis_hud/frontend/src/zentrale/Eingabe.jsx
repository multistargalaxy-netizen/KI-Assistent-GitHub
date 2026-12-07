import React, { useEffect, useRef, useState } from 'react'
import Symbol from './Symbole.jsx'
import { SPEECH_COLORS, bandLevel, bandPalette } from '../voiceSpectrum.js'

const WELLEN_BALKEN = 12

// Solaris · Schreibfläche – eine durchgehende Leiste ganz unten, auf der Zentrale und auf jeder Seite.
// Auf den Seiten (ohne Chat-Fenster) zeigt sie die Antwort kurz über der Leiste an.

export default function Eingabe({
  name, connected, canChat, busy, approval, draft, setDraft, submit, voice, sendVoice,
  messages, reply, userLabel, mitAntwort = false, mikrofon,
}) {
  const feld = useRef(null)
  const [offen, setOffen] = useState(false)
  const phase = voice?.phase || 'idle'
  const direktaufnahme = Boolean(voice?.ptt)
  const kannAufnehmen = !busy && !approval && ['idle', 'listening', 'loading', 'conversation', 'speaking'].includes(phase)
  const mikrofonAktiv = connected && ['listening', 'recording', 'conversation'].includes(phase)
  const pegel = mikrofonAktiv && mikrofon?.pegel >= .025 ? Math.min(1, mikrofon.pegel) : 0
  const spricht = pegel > 0

  useEffect(() => {  // Eingabefeld wächst mit
    const f = feld.current
    if (!f) return
    f.style.height = 'auto'
    f.style.height = Math.min(160, f.scrollHeight) + 'px'
    if (f.scrollHeight > 160) f.dataset.voll = ''
    else delete f.dataset.voll
  }, [draft])

  const senden = event => {
    event?.preventDefault()
    if (!draft.trim()) return
    submit(draft)
    setOffen(true)
  }

  const letzte = [...(messages || [])].reverse()
  const frage = letzte.find(item => item.role === 'user')
  const antwort = reply || letzte.find(item => item.role !== 'user')?.text || ''
  const zeigen = mitAntwort && offen && (busy || antwort)

  return <div className="zj-schreibflaeche">
    {zeigen && <div className="zj-kurzantwort zj-glas" role="status" aria-live="polite">
      <button type="button" className="zj-kurzantwort-zu" onClick={() => setOffen(false)} aria-label="Antwort ausblenden" title="Ausblenden">×</button>
      {frage && <p className="zj-kurzfrage"><small>{userLabel || 'Du'}</small>{frage.text}</p>}
      <p><small>{(name || 'Solaris').toUpperCase()}</small>
        {reply || (busy ? (approval ? 'Warte auf deine Freigabe …' : 'Arbeite …') : antwort)}</p>
    </div>}
    <form className="zj-eingabe zj-glas" onSubmit={senden}>
      <button type="button" className={'zj-knopf zj-rund zj-mikro' + (mikrofonAktiv || direktaufnahme ? '' : ' zj-leer')}
        data-phase={phase} aria-pressed={direktaufnahme}
        disabled={!connected || (!direktaufnahme && !kannAufnehmen)} onClick={() => sendVoice('voice_ptt', !direktaufnahme)}
        title={direktaufnahme ? 'Aufnahme beenden' : 'Direkt sprechen (ohne Weckwort)'} aria-label="Mikrofon">
        <Symbol name={mikrofonAktiv || direktaufnahme ? 'mikro' : 'mikroaus'} /></button>
      <div className="zj-mikro-pegel" role="meter" aria-label="Mikrofonpegel"
        aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(pegel * 100)}
        data-signal={spricht ? '' : undefined}
        title={mikrofonAktiv ? 'Mikrofonpegel' : 'Mikrofon nimmt gerade nicht auf'}>
        {Array.from({ length: WELLEN_BALKEN }, (_, index) => {
          const position = index / WELLEN_BALKEN
          const energie = spricht ? bandLevel(mikrofon.baender, position, pegel) : 0
          const hoehe = Math.min(1, .10 + .30 * Math.sqrt(pegel) + 1.10 * energie)
          return <i key={index} aria-hidden="true"
            style={{ '--zj-wellen-hoehe': hoehe, '--zj-wellen-farbe': bandPalette(SPEECH_COLORS, position) }} />
        })}
      </div>
      <textarea ref={feld} rows={1} maxLength={6000} value={draft} placeholder={`Schreib oder sprich mit ${name || 'Solaris'} …`}
        aria-label="Nachricht" onChange={event => setDraft(event.target.value)}
        onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey) senden(event) }} />
      <button type="submit" className="zj-knopf" disabled={!connected || !canChat || busy || !draft.trim()}>Senden</button>
    </form>
  </div>
}
