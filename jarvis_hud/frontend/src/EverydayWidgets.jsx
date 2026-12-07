import React, { useEffect, useState } from 'react'

const blank = { items: [], notices: [], timezone: 'Europe/Berlin' }

function clock(value, zone) {
  return new Intl.DateTimeFormat('de-DE', { timeZone: zone, dateStyle: 'short', timeStyle: 'short' }).format(value * 1000)
}

function countdown(due, now) {
  const remaining = Math.max(0, due - now)
  const hours = Math.floor(remaining / 3600)
  const minutes = Math.floor(remaining / 60) % 60
  const seconds = remaining % 60
  return [hours, minutes, seconds].map(value => value.toString().padStart(2, '0')).join(':')
}

export function NoticeOverlay({ notices, send }) {
  const notice = notices?.[0]
  if (!notice) return null
  return (
    <aside className="notice-overlay" role="status" aria-label="Solaris-Meldung">
      <div className="panel-caption"><span>{notice.title}</span><button type="button" className="secondary"
        aria-label="Meldung schließen" onClick={() => send('assistant_dismiss', { id: notice.id })}>Schließen</button></div>
      <p>{notice.text}</p>
      {notices.length > 1 && <span className="notice-count">{notices.length - 1} weitere</span>}
    </aside>
  )
}

export default function EverydayWidgets({ state = blank, player, volume, connected, busy, error, send }) {
  const [agendaForm, setAgendaForm] = useState(false)
  const [timerForm, setTimerForm] = useState(false)
  const [agendaKind, setAgendaKind] = useState('task')
  const [target, setTarget] = useState('active')
  const [level, setLevel] = useState(50)
  const [now, setNow] = useState(() => Math.floor(Date.now() / 1000))
  const { items, timezone } = state
  const events = items.filter(item => item.kind === 'event' && item.due >= now - 60)
  const tasks = items.filter(item => item.kind === 'task')
  const timers = items.filter(item => item.kind === 'timer' || item.kind === 'reminder')
  const control = (operation, rest = {}) => send('assistant_media', { data: { operation, target, ...rest } })

  useEffect(() => {
    if (!timers.length && !events.length) return
    const handle = setInterval(() => setNow(Math.floor(Date.now() / 1000)), 1000)
    return () => clearInterval(handle)
  }, [timers.length, events.length])
  useEffect(() => {
    if (!connected) return
    send('assistant_media', { data: { operation: 'status', target } })
    send('assistant_media', { data: { operation: 'volume_get' } })
    const handle = setInterval(() => send('assistant_media', { data: { operation: 'status', target } }), 8000)
    return () => clearInterval(handle)
  }, [connected, send, target])
  useEffect(() => { if (typeof volume?.volume === 'number') setLevel(volume.volume) }, [volume])

  function agendaSubmit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const title = String(fields.get('title')).trim()
    if (title && send('assistant_agenda', { data: {
      operation: 'add', kind: agendaKind, title, due: fields.get('due') || null, priority: Number(fields.get('priority') || 0),
    } })) setAgendaForm(false)
  }

  function timerSubmit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const seconds = Number(fields.get('amount')) * Number(fields.get('unit'))
    const title = String(fields.get('title')).trim() || 'Timer'
    if (send('assistant_timer', { data: { operation: 'start', seconds, title } })) setTimerForm(false)
  }

  return (
    <section className="everyday" aria-label="Alltags-Tools">
      {error && <p className="memory-error everyday-error" role="status">{error}</p>}
      <div className="panel everyday-agenda">
        <div className="panel-caption"><h2>Kalender &amp; To-Dos</h2><button className="secondary" type="button" disabled={!connected}
          onClick={() => setAgendaForm(!agendaForm)}>{agendaForm ? 'Schließen' : 'Hinzufügen'}</button></div>
        <div className="everyday-body">
          {agendaForm && <form className="everyday-form" onSubmit={agendaSubmit}>
            <label>Typ<select value={agendaKind} onChange={event => setAgendaKind(event.target.value)}><option value="task">Aufgabe</option><option value="event">Termin</option></select></label>
            <label>Titel<input name="title" maxLength={180} required /></label>
            <label>Datum und Uhrzeit<input type="datetime-local" name="due" required={agendaKind === 'event'} /></label>
            {agendaKind === 'task' && <label>Priorität<select name="priority"><option value="0">Normal</option><option value="1">Wichtig</option><option value="2">Dringend</option></select></label>}
            <button type="submit" className="secondary">Speichern</button>
          </form>}
          <div className="everyday-list"><h3>Anstehende Termine</h3>
            {events.length ? events.map(item => <div className="everyday-row" key={item.id}>
              <span>{item.title}<small>{clock(item.due, timezone)}</small></span>
              <button type="button" className="secondary" disabled={!connected} aria-label={'Termin absagen: ' + item.title}
                onClick={() => send('assistant_agenda', { data: { operation: 'cancel', id: item.id } })}>Absagen</button>
            </div>) : <p className="hint">Keine anstehenden Termine.</p>}
          </div>
          <div className="everyday-list"><h3>Offene Aufgaben</h3>
            {tasks.length ? tasks.map(item => <div className="everyday-row" key={item.id}>
              <span>{item.title}{item.due && <small>{clock(item.due, timezone)}</small>}</span>
              <button type="button" className="secondary" disabled={!connected} aria-label={'Aufgabe erledigt: ' + item.title}
                onClick={() => send('assistant_agenda', { data: { operation: 'finish', id: item.id } })}>Erledigt</button>
            </div>) : <p className="hint">Keine offenen Aufgaben.</p>}
          </div>
          <button type="button" className="secondary" disabled={!connected || busy} onClick={() => send('assistant_briefing')}>Morgen-Briefing</button>
        </div>
      </div>
      <div className="panel">
        <div className="panel-caption"><h2>Aktive Timer</h2><button type="button" className="secondary" disabled={!connected}
          onClick={() => setTimerForm(!timerForm)}>{timerForm ? 'Schließen' : 'Neuer Timer'}</button></div>
        <div className="everyday-body">
          {timerForm && <form className="everyday-form" onSubmit={timerSubmit}>
            <label>Bezeichnung<input name="title" maxLength={180} /></label>
            <label>Dauer<input type="number" name="amount" min={1} max={604800} defaultValue={5} required /></label>
            <label>Einheit<select name="unit"><option value={60}>Minuten</option><option value={1}>Sekunden</option><option value={3600}>Stunden</option></select></label>
            <button type="submit" className="secondary">Starten</button>
          </form>}
          {timers.length ? <div className="everyday-list">{timers.map(item => <div className="everyday-row" key={item.id}>
            <span>{item.title}<small>{countdown(item.due, now)}</small></span>
            <button type="button" className="secondary" disabled={!connected} aria-label={'Timer abbrechen: ' + item.title}
              onClick={() => send('assistant_timer', { data: { operation: 'cancel', id: item.id } })}>Abbrechen</button>
          </div>)}</div> : <p className="hint">Kein Timer aktiv.</p>}
        </div>
      </div>
      <div className="panel">
        <div className="panel-caption"><h2>Musik-Steuerung</h2></div>
        <div className="everyday-body">
          <label className="everyday-field">Sitzung<select value={target} onChange={event => setTarget(event.target.value)}>
            <option value="active">Windows · aktiv</option><option value="spotify">Spotify</option><option value="youtube">YouTube</option>
          </select></label>
          <p className="everyday-track">{player?.available ? [player.title || player.app, player.artist].filter(Boolean).join(' · ') : 'Keine passende Mediensitzung.'}</p>
          <div className="everyday-controls">
            <button type="button" className="secondary" onClick={() => control('play')} disabled={!connected}>Play</button>
            <button type="button" className="secondary" onClick={() => control('pause')} disabled={!connected}>Pause</button>
            <button type="button" className="secondary" onClick={() => control('next')} disabled={!connected}>Nächster Song</button>
          </div>
          <form className="everyday-form" onSubmit={event => { event.preventDefault(); control('volume_set', { value: level }) }}>
            <label>Lautstärke {level} %<input type="range" min={0} max={100} value={level} onChange={event => setLevel(Number(event.target.value))} /></label>
            <div className="everyday-controls">
              <button type="submit" className="secondary" disabled={!connected}>Übernehmen</button>
              <button type="button" className="secondary" disabled={!connected} onClick={() => control(volume?.muted ? 'unmute' : 'mute')}>{volume?.muted ? 'Ton an' : 'Stumm'}</button>
            </div>
          </form>
        </div>
      </div>
    </section>
  )
}
