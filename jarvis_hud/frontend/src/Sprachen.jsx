import React from 'react'

// Sprachen für Erkennung und Antworten: nur die gewählten werden benutzt.
export function languageName(settings, code) {
  return settings?.language_names?.[code] ?? code
}

function options(settings) {
  const listed = settings?.language_options ?? []
  if (listed.length > 2) return listed
  // Stimmen-Verzeichnis noch nicht geladen: trotzdem alle bekannten Sprachen anbieten.
  const names = settings?.language_names ?? { de: 'Deutsch', en: 'Englisch' }
  return Object.entries(names).map(([code, name]) => ({ code, name }))
    .sort((a, b) => (a.code === 'de' ? -2 : a.code === 'en' ? -1 : 0) - (b.code === 'de' ? -2 : b.code === 'en' ? -1 : 0) || a.name.localeCompare(b.name, 'de'))
}

export default function LanguagePicker({ settings, send }) {
  const active = settings?.languages ?? ['de', 'en']
  const [primary, ...others] = active
  const list = options(settings)
  const save = codes => send('voice_languages', { languages: codes })
  const toggle = code => {
    if (others.includes(code)) save([primary, ...others.filter(item => item !== code)])
    else if (active.length < 6) save([primary, ...others, code])
  }
  return <div className="language-picker">
    <label className="voice-profile">
      <span>Hauptsprache</span>
      <select value={primary ?? 'de'} disabled={!settings}
        onChange={event => save([event.target.value, ...active.filter(code => code !== event.target.value)].slice(0, 6))}>
        {list.map(item => <option key={item.code} value={item.code}>{item.name}</option>)}
      </select>
    </label>
    <p>Weitere Sprachen, die ich verstehen und sprechen soll (höchstens 5). Alles andere wird ignoriert und als Hauptsprache gelesen.</p>
    <div className="language-chips">
      {list.filter(item => item.code !== primary).map(item =>
        <button key={item.code} type="button" className="secondary" disabled={!settings || (!others.includes(item.code) && active.length >= 6)}
          aria-pressed={others.includes(item.code)} onClick={() => toggle(item.code)}>{item.name}</button>)}
    </div>
    <p className="language-active">Aktiv: {active.map(code => languageName(settings, code)).join(' · ')}</p>
    {(settings?.language_options ?? []).length <= 2 && <p role="status">Stimmen-Verzeichnis wird geladen … Für neue Sprachen wird die passende Stimme automatisch heruntergeladen.</p>}
  </div>
}
