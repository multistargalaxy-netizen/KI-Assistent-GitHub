import React from 'react'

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
      <dl>
        <dt>Mikrofon</dt><dd>{state?.input?.name ?? 'Kein Mikrofon verfügbar'}</dd>
        <dt>Sprachausgabe</dt><dd>{output?.name ?? 'Kein Lautsprecher verfügbar'}</dd>
      </dl>
      {state?.display_tv && <p>App-Fenster auf dem LG-Fernseher</p>}
      {state?.mode === 'tv' && !state.tv_available && <p>LG-Tonausgabe derzeit nicht verfügbar.</p>}
      {state?.mode === 'bluetooth' && !state.bluetooth && <p>Warte auf Bluetooth. PC-Audio wird weiter verwendet.</p>}
  </div>
}
