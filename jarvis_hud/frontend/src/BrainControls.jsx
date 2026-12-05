import React from 'react'

const LABELS = {
  ollama: 'OLLAMA LOCAL', smart: 'Smart Hybrid', gemini: 'GEMINI FREE',
  groq: 'GROQ SPEED', openrouter: 'OPENROUTER FREE', openai: 'OPENAI (kostenpflichtig)', anthropic: 'CLAUDE (kostenpflichtig)',
}
const ROUTES = ['ollama', 'smart', 'gemini', 'groq', 'openrouter', 'openai', 'anthropic']
const REASONS = {
  fallback: 'Ollama-Fallback', gpu: 'GPU über 95 %', gpu_return: 'Gratisdienste ausgelastet · Ollama',
  local_task: 'Lokaler Auftrag',
}

export default function BrainControls({ brain, connected, localStatus, models, busy, onSelect }) {
  const active = brain?.active ?? 'ollama'
  const note = REASONS[brain?.reason]
  return <div className="brain-controls">
    <div className="brain-indicator" role="status" aria-label="Aktives Gehirn">
      <strong data-provider={active}>{LABELS[active]}</strong>
      {brain?.attempting ? <span>{LABELS[brain.attempting]} wird geprüft …</span> :
        <span>{connected ? (active === 'ollama' ? localStatus : brain?.model) : 'Backend getrennt'}</span>}
      {connected && note && <span className="brain-reason">{note}</span>}
    </div>
    <label className="brain-route">
      <span>Gehirn-Route</span>
      <select value={brain?.mode ?? 'ollama'} disabled={!connected || !brain || busy}
        onChange={event => onSelect(event.target.value)}>
        {ROUTES.map(route => <option key={route} value={route} disabled={route === 'smart' ? !brain?.available.length :
          route !== 'ollama' && !brain?.available.includes(route)}>{LABELS[route]}</option>)}
      </select>
    </label>
    {models && <details className="brain-local-models">
      <summary>Lokale Modelle</summary>
      <ul>{Object.values(models).map(model => <li key={model.name}>
        <code>{model.name}</code><span>{({ ready: 'Bereit', missing: 'Fehlt', offline: 'Ollama offline' })[model.status]}</span>
      </li>)}</ul>
    </details>}
    {brain?.can_remote && <p className="brain-network-note">Chatfragen können an Gratisanbieter gehen.</p>}
  </div>
}
