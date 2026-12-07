import React, { useState } from 'react'

const NOTE_KEY = 'jarvis-workspace-notepad'
const TEMPLATES = [
  { id: 'summarize', title: 'Text zusammenfassen', text: 'Fasse den folgenden Text in klaren Stichpunkten zusammen:\n\n' },
  { id: 'review', title: 'Code prüfen', text: 'Prüfe den folgenden Code auf Fehler und schlage Korrekturen vor:\n\n' },
  { id: 'plan', title: 'Aufgabe planen', text: 'Erstelle einen konkreten Plan für folgende Aufgabe:\n\n' },
]

export default function WorkspacePanel({ section, library, connected, messages, useDraft, onGespraeche }) {
  const [note, setNote] = useState(() => {
    try { return localStorage.getItem(NOTE_KEY) ?? '' } catch { return '' }
  })
  const [status, setStatus] = useState('')
  const [templateId, setTemplateId] = useState(TEMPLATES[0].id)
  const templates = [...TEMPLATES, ...(library?.templates ?? [])]
  const template = templates.find(item => item.id === templateId) ?? TEMPLATES[0]
  const questions = messages.filter(message => message.role === 'user').slice(-30).reverse()
  const title = { notes: 'Notizbuch', templates: 'Prompt-Vorlagen', history: 'Chatverlauf' }[section]

  function save() {
    try {
      localStorage.setItem(NOTE_KEY, note)
      setStatus('Notiz gespeichert.')
    } catch {
      setStatus('Die Notiz konnte nicht lokal gespeichert werden.')
    }
  }

  return <section className="panel" aria-label={title}>
    <div className="panel-caption"><h2>{title}</h2></div>
    <div className="module-body">
      {section === 'notes' && <>
        {!!library?.notes.length && <label>Vorhandene Notiz in den Editor übernehmen
          <select value="" onChange={event => {
            const item = library.notes.find(entry => String(entry.id) === event.target.value)
            if (item) { setNote(item.text); setStatus('Notiz übernommen. Speichern übernimmt den Text ins J.A.R.V.I.S.-Notizbuch.') }
          }}>
            <option value="" disabled>Notiz auswählen …</option>
            {library.notes.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
          </select>
        </label>}
        {library?.warning && <p role="status">{library.warning}</p>}
        <label>Notiztext
          <textarea rows={9} value={note} maxLength={20000} onChange={event => { setNote(event.target.value); setStatus('') }} />
        </label>
        <div className="hud-switches">
          <button type="button" className="secondary" onClick={save}>Notiz speichern</button>
          <button type="button" className="secondary" disabled={!note.trim()} onClick={() => useDraft(note)}>In die Konsole übernehmen</button>
        </div>
        {status && <p role="status">{status}</p>}
      </>}
      {section === 'templates' && <>
        <label>Vorlage
          <select value={template.id} onChange={event => setTemplateId(event.target.value)}>
            {templates.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
          </select>
        </label>
        {connected && !library && <p role="status">Lokale Vorlagen werden geladen …</p>}
        <pre className="workspace-template">{template.text}</pre>
        <button type="button" className="secondary" onClick={() => useDraft(template.text)}>In die Konsole übernehmen</button>
      </>}
      {section === 'history' && <div className="studio-actions">
        <button type="button" className="secondary" onClick={onGespraeche}>Gespeicherte Gespräche öffnen</button>
      </div>}
      {section === 'history' && (questions.length ? <ul className="workspace-history">
        {questions.map(item => <li key={item.id}><button type="button" className="secondary"
          onClick={() => useDraft(item.text)}>{item.text}</button></li>)}
      </ul> : <p>Hier erscheinen deine letzten Eingaben aus der Konsole.</p>)}
    </div>
  </section>
}

