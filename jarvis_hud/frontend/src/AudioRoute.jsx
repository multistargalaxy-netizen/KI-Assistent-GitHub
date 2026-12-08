import React, { useEffect, useState } from 'react'

export default function AudioRoute({ state, send }) {
  const output = state?.output
  const label = !state?.ready ? 'Audio: prüft' : !output ? 'Audio: offline'
    : output.tv ? 'Audio: LG-Fernseher' : output.echo ? 'Audio: Echo Bluetooth' : output.bluetooth ? 'Audio: Bluetooth' : 'Audio: PC'

  return <details className="audio-route" onKeyDown={event => {
    if (event.key === 'Escape' && event.currentTarget.open) {
      event.preventDefault()
      event.currentTarget.open = false
      event.currentTarget.querySelector('summary')?.focus()
    }
  }}>
    <summary className="secondary audio-route-badge" aria-label="Audio-Schnellwahl">
      <span className={'led ' + (output ? 'online' : '')} aria-hidden="true" />{label}
    </summary>
    <div className="panel audio-route-menu">
      <AudioSettings state={state} send={send} />
    </div>
  </details>
}

export function AudioSettings({ state, send }) {
  const output = state?.output
  return <div className="audio-settings">
      <label>Audioauswahl
        <select value={state?.mode ?? 'auto'} disabled={!state?.ready}
          onChange={event => send('audio_select', { mode: event.target.value })}>
          <option value="auto">Automatisch · App-Fenster folgen</option>
          <option value="tv">LG-Fernseher</option>
          <option value="pc">PC-Audio</option>
          <option value="bluetooth">Echo / Bluetooth bevorzugen</option>
        </select>
      </label>
      <MikrofonWahl state={state} send={send} />
      <dl>
        <dt>Mikrofon</dt><dd>{state?.input?.name ?? 'Kein Mikrofon verfügbar'}</dd>
        <dt>Sprachausgabe</dt><dd>{output?.name ?? 'Kein Lautsprecher verfügbar'}</dd>
      </dl>
      {state?.display_tv && <p>App-Fenster auf dem LG-Fernseher</p>}
      {state?.mode === 'tv' && !state.tv_available && <p>LG-Tonausgabe derzeit nicht verfügbar.</p>}
      {state?.mode === 'bluetooth' && !state.bluetooth && <p>Warte auf Bluetooth. PC-Audio wird weiter verwendet.</p>}
  </div>
}

// Mikrofon auswählen, testen und bei Problemen direkt zur passenden Windows-Einstellung führen.
export function MikrofonWahl({ state, send }) {
  const [test, setTest] = useState(null)
  useEffect(() => {
    const pegel = event => {
      const d = event.detail || {}
      setTest(alt => d.fertig ? { ...d, laeuft: false } : { ...(alt || {}), laeuft: true, pegel: d.pegel ?? 0,
        hoechst: Math.max(alt?.laeuft ? alt.hoechst ?? 0 : 0, d.pegel ?? 0) })
    }
    window.addEventListener('solaris-pegel', pegel)
    return () => window.removeEventListener('solaris-pegel', pegel)
  }, [])
  const mikrofone = state?.mikrofone ?? []
  const bereit = !!state?.ready
  const alleStumm = mikrofone.length > 0 && mikrofone.every(m => m.stumm)
  const windows = ziel => send('audio_windows', { ziel })
  const starten = () => { setTest({ laeuft: true, pegel: 0, hoechst: 0 }); send('audio_test') }
  let ergebnis = null
  if (test && !test.laeuft) {
    ergebnis = test.fehler ? <p className="mik-hinweis mik-rot" role="alert">{test.fehler}</p>
      : test.hoechst < 0.15 ? <p className="mik-hinweis mik-gelb" role="status">Kaum etwas gehört. Bitte lauter sprechen oder ein anderes Mikrofon wählen.</p>
      : <p className="mik-hinweis mik-gruen" role="status">✓ Funktioniert ({test.name})</p>
  }
  return <div className="mik-wahl">
    <label>Mikrofon
      <select value={state?.mikrofon_wahl ?? ''} disabled={!bereit || !mikrofone.length}
        onChange={event => { setTest(null); send('audio_mikrofon', { id: event.target.value || null }) }}>
        <option value="">Automatisch · wie in Windows eingestellt</option>
        {mikrofone.map(m => <option key={m.id} value={m.id}>{m.name}{m.stumm ? ' (stumm)' : ''}{m.bluetooth ? ' · Bluetooth' : ''}</option>)}
      </select>
    </label>
    {state?.mikrofon_gesperrt && <div className="mik-hinweis mik-rot" role="alert">
      <span>Windows erlaubt Programmen gerade keinen Zugriff aufs Mikrofon. Bitte dort „Mikrofonzugriff“ und
        „Desktop-Apps den Zugriff erlauben“ einschalten.</span>
      <span className="mik-knoepfe">
        <button type="button" className="secondary" onClick={() => windows('datenschutz')}>Windows-Einstellung öffnen</button>
        <button type="button" className="secondary" onClick={() => send('audio_pruefen')}>Erneut prüfen</button>
      </span>
    </div>}
    {bereit && !mikrofone.length && <div className="mik-hinweis mik-rot" role="alert">
      <span>Windows meldet kein Mikrofon. Ist eins angeschlossen oder im Gerätemanager ausgeschaltet?</span>
      <span className="mik-knoepfe"><button type="button" className="secondary" onClick={() => windows('sound')}>Sound-Einstellungen öffnen</button></span>
    </div>}
    {alleStumm && <div className="mik-hinweis mik-gelb" role="alert">
      <span>Das Mikrofon ist stummgeschaltet – oft über eine Mikrofon-Taste am Laptop (z. B. F4 oder F8).</span>
      <span className="mik-knoepfe"><button type="button" className="secondary" onClick={() => windows('sound')}>Sound-Einstellungen öffnen</button></span>
    </div>}
    <div className="mik-test">
      <button type="button" className="secondary" disabled={!bereit || test?.laeuft} onClick={starten}>
        {test?.laeuft ? 'Bitte jetzt sprechen …' : 'Mikrofon testen'}</button>
      <meter min="0" max="1" value={test?.laeuft ? test.pegel ?? 0 : 0} aria-label="Mikrofonpegel" />
    </div>
    {ergebnis}
  </div>
}
