import React from 'react'

const LABELS = {
  observing: 'Beobachten', planning: 'Planen', approval: 'Freigabe', acting: 'Ausführen',
  verifying: 'Prüfen', checking: 'Ergebnis prüfen', learning: 'Skill vorbereiten',
  paused: 'Pausiert', resumed: 'Fortgesetzt', done: 'Abgeschlossen',
  blocked: 'Angehalten', failed: 'Fehler', cancelled: 'Abgebrochen', interrupted: 'Verbindung getrennt',
}
const FINAL = new Set(['done', 'blocked', 'failed', 'cancelled', 'interrupted'])

export default function AutonomousTask({ task, control }) {
  if (!task) return null
  const { phase, step, limit, app, history } = task
  return <section className="autonomous-tracker" aria-labelledby="autonomous-title">
    <header>
      <div>
        <h3 id="autonomous-title">Autonomous Task</h3>
        <p>{app} · Schritt {step} / {limit}</p>
      </div>
      {!FINAL.has(phase) && <div className="autonomous-actions">
        <button type="button" className="secondary" onClick={() => control(phase === 'paused' ? 'resume' : 'pause')}>
          {phase === 'paused' ? 'Fortsetzen' : 'Pause'}
        </button>
        <button type="button" className="secondary" onClick={() => control('cancel')}>Abbrechen</button>
      </div>}
    </header>
    <ol aria-label="Letzte Arbeitsschritte">
      {history.slice(-6).reverse().map(({ phase, detail }, index) =>
        <li key={index}><span data-phase={phase}>{LABELS[phase] ?? phase}</span><p>{detail}</p></li>)}
    </ol>
    <p className="sr-only" role="status">{LABELS[phase]} · Schritt {step}</p>
  </section>
}
