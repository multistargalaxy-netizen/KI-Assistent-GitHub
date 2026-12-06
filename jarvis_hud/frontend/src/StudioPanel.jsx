import WerkzeugPanel from './Werkzeuge.jsx'
import { WZ_SECTIONS } from './wzSections.js'
import React, { useEffect, useRef, useState } from 'react'
import { GRUPPEN, ZUGAENGE, gehZu, gruppeVon, oeffnen } from './zugangHilfe.js'

export const STUDIO_SECTIONS = { modes: 'Modus', mission: 'Missionen', shortcuts: 'Routinen', presets: 'Persönlichkeiten', chats: 'Gespräche', files: 'Dateien', knowledge: 'Wissensarchiv', images: 'Bilder', schedule: 'Zeitplan', translate: 'Übersetzen', camera: 'Kamera', draw: 'Zeichnen', tools: 'Werkzeugliste', model: 'Lokale Modelle', tune: 'Feinabstimmung', access: 'Zugänge', ...WZ_SECTIONS }

const MEDIA_ACCEPT = '.png,.jpg,.jpeg,.webp,.bmp,.gif,.mp3,.wav,.m4a,.ogg,.flac,.aac,.wma,.opus,.mp4,.mkv,.webm,.mov,.avi,'
const ACCEPT = MEDIA_ACCEPT + '.txt,.md,.markdown,.csv,.tsv,.json,.xml,.yaml,.yml,.ini,.cfg,.toml,.log,.py,.js,.jsx,.ts,.tsx,.css,.scss,.java,.c,.h,.cpp,.hpp,.cs,.go,.rs,.php,.rb,.sh,.bat,.ps1,.sql,.kt,.swift,.lua,.r,.tex,.rtf,.srt,.vtt,.html,.htm,.pdf,.docx'

function when(seconds) {
  if (!seconds) return ''
  const date = new Date(seconds * 1000)
  const today = new Date()
  return date.toDateString() === today.toDateString()
    ? date.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })
    : date.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: '2-digit' })
}

function readFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',', 2)[1] ?? '')
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(file)
  })
}

function waitForUpload(test, timeout = 120000) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => { removeEventListener('jarvis-upload', handler); reject(new Error('Zeitüberschreitung beim Hochladen')) }, timeout)
    const handler = event => {
      if (!test(event.detail)) return
      clearTimeout(timer)
      removeEventListener('jarvis-upload', handler)
      resolve(event.detail)
    }
    addEventListener('jarvis-upload', handler)
  })
}

// Große Dateien in 1-MB-Stücken an JARVIS übertragen.
export async function uploadFile(send, file, target, onProgress) {
  const client = crypto.randomUUID()
  const ready = waitForUpload(detail => detail.phase === 'ready' && detail.client === client)
  send('studio_upload_begin', { name: file.name, size: file.size, client })
  const { ident } = await ready
  const size = 1024 * 1024
  for (let offset = 0; offset < file.size; offset += size) {
    const end = Math.min(file.size, offset + size)
    const confirmed = waitForUpload(detail => detail.phase === 'chunk' && detail.ident === ident && detail.received >= end)
    send('studio_upload_chunk', { ident, data: await readFile(file.slice(offset, end)) })
    await confirmed
    onProgress?.(Math.round(end / file.size * 100))
  }
  send('studio_upload_finish', { ident, target })
}

function Modes({ studio, send }) {
  return <>
  <p className="studio-empty">Ein hier gewählter Einsatzmodus gilt nur, solange du in der Kommandozentrale bist. Im normalen Dialog spricht JARVIS ganz normal. Sagst du zum Beispiel „Wechsel in den Recherche-Modus“, gilt er überall, bis du „Modus aus“ sagst.{studio.scope === 'global' && studio.mode !== 'chat' ? ' Gerade per Zuruf überall aktiv.' : ''}</p>
  <div className="studio-grid" role="radiogroup" aria-label="Modus wählen">
    {studio.modes.map(mode => <button key={mode.id} type="button" role="radio" aria-checked={studio.mode === mode.id}
      className="studio-card" onClick={() => send('studio_mode', { mode: mode.id })}>
      <strong>{mode.label}</strong><span>{mode.hint}</span>
    </button>)}
  </div>
  </>
}

function Presets({ studio, send, draft }) {
  const current = studio.presets.find(item => item.id === studio.preset) ?? studio.presets[0]
  const [editing, setEditing] = useState(null)
  useEffect(() => { if (draft) setEditing({ name: draft.name ?? '', prompt: draft.prompt ?? '', temperature: draft.temperature ?? 0.3 }) }, [draft?.key])
  const save = event => {
    event.preventDefault()
    send('studio_preset_save', editing)
    setEditing(null)
  }
  if (editing) return <form className="studio-form" onSubmit={save}>
    <label>Name<input value={editing.name} maxLength={80} required onChange={event => setEditing({ ...editing, name: event.target.value })} /></label>
    <label>Anweisung an JARVIS (System-Prompt)
      <textarea rows={7} value={editing.prompt} maxLength={8000} placeholder="Zum Beispiel: Du bist ein freundlicher Koch und erklärst Rezepte Schritt für Schritt."
        onChange={event => setEditing({ ...editing, prompt: event.target.value })} /></label>
    <label>Kreativität: {Number(editing.temperature).toFixed(1)}
      <input type="range" min="0" max="1.5" step="0.1" value={editing.temperature}
        onChange={event => setEditing({ ...editing, temperature: Number(event.target.value) })} />
      <small>0 = sachlich und genau · 1,5 = sehr kreativ</small></label>
    <div className="studio-actions">
      <button type="submit" className="send">Speichern & verwenden</button>
      <button type="button" className="secondary" onClick={() => setEditing(null)}>Abbrechen</button>
    </div>
  </form>
  return <>
    <div className="studio-list" role="listbox" aria-label="Persönlichkeiten">
      {studio.presets.map(item => <div key={item.id} className="studio-row" aria-selected={item.id === studio.preset} role="option">
        <button type="button" className="studio-row-main" onClick={() => send('studio_preset', { preset: item.id })}>
          <strong>{item.name}</strong>
          <span>{item.prompt ? item.prompt.slice(0, 110) + (item.prompt.length > 110 ? ' …' : '') : 'Normales JARVIS-Verhalten.'}</span>
        </button>
        {item.source === 'user' && <div className="studio-row-tools">
          <button type="button" className="text-button" onClick={() => setEditing({ ...item })}>Bearbeiten</button>
          <button type="button" className="text-button danger" onClick={() => send('studio_preset_delete', { preset: item.id })}>Löschen</button>
        </div>}
      </div>)}
    </div>
    <div className="studio-actions">
      <button type="button" className="secondary" onClick={() => setEditing({ name: '', prompt: '', temperature: 0.3 })}>Neue Persönlichkeit</button>
      {current && current.source !== 'user' && current.prompt && <button type="button" className="secondary"
        onClick={() => setEditing({ name: current.name.replace(/ \(PyGPT\)$/, '') + ' (Kopie)', prompt: current.prompt, temperature: current.temperature ?? 0.3 })}>
        Aktive Persönlichkeit kopieren</button>}
    </div>
  </>
}

function Chats({ studio, send, busy, onOpened, preset }) {
  const [query, setQuery] = useState(preset?.text ?? '')
  useEffect(() => { if (preset) setQuery(preset.text) }, [preset?.key])
  const [renaming, setRenaming] = useState(null)
  const [confirm, setConfirm] = useState(null)
  useEffect(() => {
    if (!confirm) return
    const timer = setTimeout(() => setConfirm(null), 4000)
    return () => clearTimeout(timer)
  }, [confirm])
  useEffect(() => {
    const timer = setTimeout(() => send('studio_search', { query }), 250)
    return () => clearTimeout(timer)
  }, [query])
  return <>
    <div className="studio-actions">
      <button type="button" className="send" disabled={busy} onClick={() => { send('studio_new', {}); onOpened() }}>Neue Unterhaltung</button>
      <input className="studio-search" type="search" aria-label="Unterhaltungen durchsuchen" placeholder="Suchen …" value={query} onChange={event => setQuery(event.target.value)} />
    </div>
    {!studio.conversations.length && <p className="studio-empty">{query ? 'Keine Treffer.' : 'Noch keine Unterhaltungen. Jede Frage an JARVIS wird hier automatisch gespeichert.'}</p>}
    <div className="studio-list" aria-label="Gespeicherte Unterhaltungen">
      {studio.conversations.map(item => <div key={item.id} className="studio-row" aria-selected={item.id === studio.conversation}>
        {renaming?.id === item.id
          ? <form className="studio-rename" onSubmit={event => { event.preventDefault(); send('studio_rename', { conversation: item.id, title: renaming.title }); setRenaming(null) }}>
              <input autoFocus value={renaming.title} maxLength={120} onChange={event => setRenaming({ ...renaming, title: event.target.value })} />
              <button type="submit" className="secondary">OK</button>
            </form>
          : <button type="button" className="studio-row-main" disabled={busy} onClick={() => { send('studio_open', { conversation: item.id }); onOpened() }}>
              <strong>{item.pinned ? '★ ' : ''}{item.title}</strong>
              <span>{when(item.updated)} · {Math.ceil(item.count / 2)} Fragen</span>
            </button>}
        <div className="studio-row-tools">
          <button type="button" className="text-button" onClick={() => send('studio_pin', { conversation: item.id, pinned: !item.pinned })}>{item.pinned ? 'Lösen' : 'Anheften'}</button>
          <button type="button" className="text-button" onClick={() => setRenaming({ id: item.id, title: item.title })}>Umbenennen</button>
          <button type="button" className="text-button" onClick={() => send('studio_export', { conversation: item.id })}>Kopieren</button>
          <button type="button" className="text-button" onClick={() => send('studio_export_file', { conversation: item.id, format: 'docx' })}>Word</button>
          <button type="button" className="text-button" onClick={() => send('studio_export_file', { conversation: item.id, format: 'pdf' })}>PDF</button>
          {confirm === item.id
            ? <button type="button" className="text-button danger" onClick={() => { send('studio_delete', { conversation: item.id }); setConfirm(null) }}>Wirklich löschen?</button>
            : <button type="button" className="text-button danger" onClick={() => setConfirm(item.id)}>Löschen</button>}
        </div>
      </div>)}
    </div>
  </>
}

function Files({ studio, send, notify }) {
  const input = useRef(null)
  const [reading, setReading] = useState(false)
  const [progress, setProgress] = useState('')
  const [dragging, setDragging] = useState(false)
  const upload = async files => {
    setReading(true)
    try {
      for (const file of Array.from(files ?? []).slice(0, 6)) {
        if (file.size > 250 * 1024 * 1024) { notify({ text: `„${file.name}“ ist größer als 250 MB.`, error: true }); continue }
        await uploadFile(send, file, 'attach', percent => setProgress(`${file.name}: ${percent} %`))
      }
    } catch (problem) {
      notify({ text: String(problem?.message || problem), error: true })
    } finally {
      setReading(false)
      setProgress('')
      if (input.current) input.current.value = ''
    }
  }
  return <>
    <div className={'studio-drop' + (dragging ? ' active' : '')}
      onDragOver={event => { event.preventDefault(); setDragging(true) }} onDragLeave={() => setDragging(false)}
      onDrop={event => { event.preventDefault(); setDragging(false); upload(event.dataTransfer.files) }}>
      <p>Dateien hierher ziehen oder auswählen. JARVIS liest sie bei jeder Frage mit, bis du sie entfernst.</p>
      <button type="button" className="send" disabled={reading} onClick={() => input.current?.click()}>{reading ? (progress || 'Wird gelesen …') : 'Dateien auswählen'}</button>
      <input ref={input} type="file" hidden multiple accept={ACCEPT} onChange={event => upload(event.target.files)} />
      <small>Text, Code, PDF, Word, CSV, JSON, HTML · Bilder (JARVIS beschreibt sie) · Audio und Video (JARVIS schreibt sie ab) · bis 250 MB · höchstens 6 Dateien</small>
    </div>
    {studio.attachments.length > 0 && <div className="studio-list" aria-label="Angehängte Dateien">
      {studio.attachments.map(item => <div key={item.id} className="studio-row">
        <div className="studio-row-main"><strong>{item.name}</strong><span>{item.chars.toLocaleString('de-DE')} Zeichen{item.cut ? ' · gekürzt' : ''}</span></div>
        <div className="studio-row-tools"><button type="button" className="text-button danger" onClick={() => send('studio_detach', { attachment: item.id })}>Entfernen</button></div>
      </div>)}
      <button type="button" className="text-button" onClick={() => send('studio_detach', {})}>Alle entfernen</button>
    </div>}
    {studio.mode !== 'files' && studio.attachments.length > 0 && <p className="studio-empty">Tipp: Im Modus „Mit Dateien chatten“ antwortet JARVIS nur aus den Dateien.</p>}
  </>
}

const LANGUAGES = ['Englisch', 'Deutsch', 'Französisch', 'Spanisch', 'Italienisch', 'Niederländisch', 'Polnisch', 'Türkisch', 'Russisch', 'Portugiesisch', 'Kroatisch', 'Arabisch', 'Chinesisch', 'Japanisch']

function Translator({ send, translation, busy }) {
  const [text, setText] = useState('')
  const [target, setTarget] = useState('Englisch')
  const working = translation?.phase === 'working'
  return <div className="studio-form">
    <label>Text<textarea rows={6} value={text} maxLength={6000} placeholder="Text zum Übersetzen eingeben …" onChange={event => setText(event.target.value)} /></label>
    <div className="studio-actions">
      <label className="studio-inline">Nach<select value={target} onChange={event => setTarget(event.target.value)}>
        {LANGUAGES.map(language => <option key={language}>{language}</option>)}</select></label>
      <button type="button" className="send" disabled={working || busy || !text.trim()} onClick={() => send('studio_translate', { text, target })}>{working ? 'Übersetze …' : 'Übersetzen'}</button>
    </div>
    {translation?.text && !working && <>
      <label>Übersetzung<textarea rows={6} readOnly value={translation.text} /></label>
      <div className="studio-actions">
        <button type="button" className="secondary" onClick={() => navigator.clipboard?.writeText(translation.text)}>Kopieren</button>
        <button type="button" className="secondary" onClick={() => { setText(translation.text) }}>Als neuen Text nehmen</button>
      </div>
    </>}
  </div>
}

const COLORS = ['#e3f6ff', '#4fb6e8', '#e0a640', '#ff6b5b', '#6be38a', '#b48bff', '#000000']

function Painter({ send }) {
  const canvas = useRef(null)
  const drawing = useRef(null)
  const [color, setColor] = useState(COLORS[1])
  const [size, setSize] = useState(6)
  const [eraser, setEraser] = useState(false)
  const history = useRef([])
  useEffect(() => {
    const context = canvas.current.getContext('2d')
    context.fillStyle = '#04121d'
    context.fillRect(0, 0, canvas.current.width, canvas.current.height)
  }, [])
  const point = event => {
    const rect = canvas.current.getBoundingClientRect()
    return [(event.clientX - rect.left) * canvas.current.width / rect.width, (event.clientY - rect.top) * canvas.current.height / rect.height]
  }
  const down = event => {
    const context = canvas.current.getContext('2d')
    history.current = [...history.current.slice(-19), context.getImageData(0, 0, canvas.current.width, canvas.current.height)]
    canvas.current.setPointerCapture(event.pointerId)
    drawing.current = point(event)
  }
  const move = event => {
    if (!drawing.current) return
    const context = canvas.current.getContext('2d')
    const next = point(event)
    context.strokeStyle = eraser ? '#04121d' : color
    context.lineWidth = eraser ? size * 3 : size
    context.lineCap = 'round'
    context.lineJoin = 'round'
    context.beginPath()
    context.moveTo(...drawing.current)
    context.lineTo(...next)
    context.stroke()
    drawing.current = next
  }
  const up = () => { drawing.current = null }
  const undo = () => {
    const last = history.current.pop()
    if (last) canvas.current.getContext('2d').putImageData(last, 0, 0)
  }
  const clear = () => {
    const context = canvas.current.getContext('2d')
    history.current = [...history.current.slice(-19), context.getImageData(0, 0, canvas.current.width, canvas.current.height)]
    context.fillStyle = '#04121d'
    context.fillRect(0, 0, canvas.current.width, canvas.current.height)
  }
  return <div className="studio-painter">
    <div className="studio-actions">
      {COLORS.map(value => <button key={value} type="button" className="studio-swatch" style={{ background: value }} aria-label={'Farbe ' + value}
        aria-pressed={!eraser && color === value} onClick={() => { setColor(value); setEraser(false) }} />)}
      <label className="studio-inline">Stift<input type="range" min="1" max="40" value={size} onChange={event => setSize(Number(event.target.value))} /></label>
      <button type="button" className="secondary" aria-pressed={eraser} onClick={() => setEraser(value => !value)}>Radierer</button>
      <button type="button" className="secondary" onClick={undo}>Rückgängig</button>
      <button type="button" className="secondary" onClick={clear}>Leeren</button>
      <button type="button" className="send" onClick={() => send('studio_drawing', { data: canvas.current.toDataURL('image/png').split(',', 2)[1] })}>Speichern</button>
    </div>
    <canvas ref={canvas} width={1200} height={760} className="studio-canvas" onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerLeave={up} />
    <small className="studio-empty">Zeichnungen landen in .runtime\studio\zeichnungen.</small>
  </div>
}

function Tools({ studio, send }) {
  return <>
    <p className="studio-empty">Hier legst du fest, welche Fähigkeiten JARVIS benutzen darf. Ausgeschaltete Werkzeuge bietet er dem Modell gar nicht erst an.</p>
    <div className="studio-list">
      {studio.tools.map(item => <label key={item.name} className="studio-row studio-toggle">
        <span className="studio-row-main"><strong>{item.label}</strong><span>{item.description}</span></span>
        <input type="checkbox" checked={item.enabled} disabled={item.name === 'app_control'}
          onChange={event => send('studio_tool', { tool: item.name, enabled: event.target.checked })} />
      </label>)}
    </div>
  </>
}

function Models({ studio, send }) {
  return <>
    <p className="studio-empty">Welches lokale KI-Modell soll antworten? „Automatisch“ nimmt das schnellste installierte Modell.</p>
    <div className="studio-grid" role="radiogroup" aria-label="KI-Modell">
      <button type="button" role="radio" className="studio-card" aria-checked={!studio.chat_model} onClick={() => send('studio_model', { model: '' })}>
        <strong>Automatisch</strong><span>Empfohlen</span></button>
      {studio.models.map(item => <button key={item.name} type="button" role="radio" className="studio-card" aria-checked={studio.chat_model === item.name}
        onClick={() => send('studio_model', { model: item.name })}><strong>{item.name}</strong><span>{item.hint || 'Lokales Modell'}</span></button>)}
    </div>
    <p className="studio-empty">Weitere Modelle lädst du mit „Schnelles Modell laden.bat“ oder über Ollama.</p>
    <Usage usage={studio.usage} send={send} />
  </>
}

const STEP_LABELS = { waiting: 'Wartet', running: 'Läuft', done: 'Erledigt', failed: 'Fehler', skipped: 'Übersprungen' }
const MISSION_PHASES = { planning: 'Plane Schritte …', running: 'Arbeite Schritte ab …', summarizing: 'Fasse zusammen …', done: 'Mission erfüllt', failed: 'Mission fehlgeschlagen', cancelled: 'Mission abgebrochen' }

function MissionPlanner({ send, mission, busy }) {
  const [goal, setGoal] = useState('')
  const active = mission && ['planning', 'running', 'summarizing'].includes(mission.phase)
  return <div className="studio-form">
    <p className="studio-empty">Gib JARVIS einen größeren Auftrag. Er plant selbst die Schritte und arbeitet sie mit allen Werkzeugen nacheinander ab. Per Stimme: „Plane und erledige: …“</p>
    <label>Auftrag<textarea rows={3} value={goal} maxLength={1500} placeholder="Zum Beispiel: Recherchiere die drei besten Grafikkarten bis 500 € und schreib einen Vergleich ins Notizbuch."
      onChange={event => setGoal(event.target.value)} /></label>
    <div className="studio-actions">
      <button type="button" className="send" disabled={active || busy || !goal.trim()} onClick={() => send('studio_mission_start', { goal })}>Mission starten</button>
      {active && <button type="button" className="secondary" onClick={() => send('studio_mission_stop', {})}>Mission abbrechen</button>}
    </div>
    {mission && <div className="studio-mission">
      <h3>{MISSION_PHASES[mission.phase] ?? mission.phase}</h3>
      <p className="studio-empty">{mission.goal}</p>
      <ol>{mission.steps.map((step, index) => <li key={index} data-status={step.status}>
        <strong>{step.text}</strong><span className="studio-step-state">{STEP_LABELS[step.status]}</span>
        {step.result && <p>{step.result}</p>}
      </li>)}</ol>
      {mission.summary && <p className="studio-mission-summary">{mission.summary}</p>}
    </div>}
  </div>
}

function Knowledge({ studio, send, notify }) {
  const [name, setName] = useState('')
  const [folder, setFolder] = useState('')
  const input = useRef(null)
  const upload = async files => {
    for (const file of Array.from(files ?? []).slice(0, 20)) {
      if (file.size > 250 * 1024 * 1024) { notify({ text: `„${file.name}“ ist größer als 250 MB.`, error: true }); continue }
      try { await uploadFile(send, file, 'knowledge') } catch (problem) { notify({ text: String(problem?.message || problem), error: true }) }
    }
    if (input.current) input.current.value = ''
  }
  return <div className="studio-form">
    <p className="studio-empty">Lege Wissenssammlungen an, zum Beispiel „Rezepte“ oder „Arbeit“. Im Einsatzmodus „Mit Dateien chatten“ antwortet JARVIS aus der gewählten Sammlung.</p>
    <div className="studio-actions">
      <select aria-label="Sammlung" value={studio.collection ?? ''} onChange={event => send('studio_collection_select', { collection: event.target.value })}>
        <option value="">– Sammlung wählen –</option>
        {studio.collections.map(item => <option key={item.id} value={item.id}>{item.name} ({item.documents})</option>)}
      </select>
      <input className="studio-search" value={name} maxLength={80} placeholder="Neue Sammlung …" onChange={event => setName(event.target.value)} />
      <button type="button" className="secondary" disabled={!name.trim()} onClick={() => { send('studio_collection_create', { name }); setName('') }}>Anlegen</button>
    </div>
    {studio.collection && <>
      <div className="studio-actions">
        <button type="button" className="send" onClick={() => input.current?.click()}>Dateien aufnehmen</button>
        <input ref={input} type="file" hidden multiple accept={ACCEPT} onChange={event => upload(event.target.files)} />
        <input className="studio-search" value={folder} placeholder="Ganzen Ordner aufnehmen, z. B. C:\Users\Name\Dokumente" onChange={event => setFolder(event.target.value)} />
        <button type="button" className="secondary" disabled={!folder.trim()} onClick={() => send('studio_knowledge_folder', { folder })}>Ordner einlesen</button>
      </div>
      <div className="studio-list">
        {studio.documents.map(item => <div key={item.id} className="studio-row">
          <div className="studio-row-main"><strong>{item.name}</strong><span>{item.chars.toLocaleString('de-DE')} Zeichen{item.source && item.source !== 'Upload' ? ' · ' + item.source : ''}</span></div>
          <div className="studio-row-tools"><button type="button" className="text-button danger" onClick={() => send('studio_knowledge_remove', { document: item.id })}>Entfernen</button></div>
        </div>)}
        {!studio.documents.length && <p className="studio-empty">Noch keine Dokumente in dieser Sammlung.</p>}
      </div>
      <button type="button" className="text-button danger" onClick={() => send('studio_collection_delete', { collection: studio.collection })}>Ganze Sammlung löschen</button>
    </>}
  </div>
}

function ImageForge({ studio, send, imageBusy }) {
  const [prompt, setPrompt] = useState('')
  const [size, setSize] = useState('1024x1024')
  return <div className="studio-form">
    <p className="studio-empty">Beschreibe ein Bild. JARVIS nutzt ein lokales Stable Diffusion (WebUI mit --api) oder – falls unter Zugänge hinterlegt – OpenAI. Per Stimme: „Erzeuge ein Bild von …“</p>
    <label>Beschreibung<textarea rows={3} value={prompt} maxLength={1500} placeholder="Ein futuristischer Iron-Man-Arbeitsraum bei Nacht, blaue Hologramme, filmisches Licht"
      onChange={event => setPrompt(event.target.value)} /></label>
    <div className="studio-actions">
      <label className="studio-inline">Format<select value={size} onChange={event => setSize(event.target.value)}>
        <option value="1024x1024">Quadrat</option><option value="1536x1024">Quer</option><option value="1024x1536">Hoch</option></select></label>
      <button type="button" className="send" disabled={imageBusy || !prompt.trim()} onClick={() => send('studio_image_generate', { prompt, size })}>{imageBusy ? 'Erzeuge …' : 'Bild erzeugen'}</button>
    </div>
    <div className="studio-gallery">
      {studio.images.map(item => <figure key={item.name}>
        <a href={'/api/studio/image/' + encodeURIComponent(item.name)} target="_blank" rel="noreferrer"><img src={'/api/studio/image/' + encodeURIComponent(item.name)} alt={item.prompt || item.name} loading="lazy" /></a>
        <figcaption>{item.prompt || item.name}</figcaption>
      </figure>)}
      {!studio.images.length && <p className="studio-empty">Noch keine Bilder.</p>}
    </div>
  </div>
}

function Schedule({ studio, send }) {
  const [form, setForm] = useState({ title: '', prompt: '', at: '', interval: '' })
  return <div className="studio-form">
    <p className="studio-empty">Lass JARVIS zu einer Uhrzeit oder regelmäßig etwas tun, zum Beispiel jeden Morgen um 8 Uhr ein Briefing. Per Stimme: „Erinnere mich jeden Tag um 8 Uhr an …“</p>
    <label>Was soll JARVIS tun?<input value={form.prompt} maxLength={2000} placeholder="Gib mir das Morgen-Briefing" onChange={event => setForm({ ...form, prompt: event.target.value })} /></label>
    <div className="studio-actions">
      <label className="studio-inline">Wann<input type="datetime-local" value={form.at} onChange={event => setForm({ ...form, at: event.target.value })} /></label>
      <label className="studio-inline">Wiederholen<select value={form.interval} onChange={event => setForm({ ...form, interval: event.target.value })}>
        <option value="">einmalig</option><option value="15">alle 15 Minuten</option><option value="60">stündlich</option>
        <option value="1440">täglich</option><option value="10080">wöchentlich</option></select></label>
      <button type="button" className="send" disabled={!form.prompt.trim() || (!form.at && !form.interval)}
        onClick={() => { send('studio_schedule_create', { prompt: form.prompt, at: form.at || null, interval: form.interval ? Number(form.interval) : null }); setForm({ title: '', prompt: '', at: '', interval: '' }) }}>Planen</button>
    </div>
    <div className="studio-list">
      {studio.schedule.map(item => <div key={item.id} className="studio-row">
        <div className="studio-row-main"><strong>{item.title}</strong>
          <span>Nächstes Mal: {new Date(item.due).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' })}{item.interval ? ` · alle ${item.interval >= 1440 ? item.interval / 1440 + ' Tag(e)' : item.interval >= 60 ? item.interval / 60 + ' Std.' : item.interval + ' Min.'}` : ' · einmalig'}</span></div>
        <div className="studio-row-tools">
          <button type="button" className="text-button" onClick={() => send('studio_schedule_toggle', { task: item.id, enabled: !item.enabled })}>{item.enabled ? 'Pausieren' : 'Fortsetzen'}</button>
          <button type="button" className="text-button danger" onClick={() => send('studio_schedule_delete', { task: item.id })}>Löschen</button>
        </div>
      </div>)}
      {!studio.schedule.length && <p className="studio-empty">Noch nichts geplant.</p>}
    </div>
  </div>
}

function Tune({ studio, send }) {
  const settings = studio.settings
  const update = change => send('studio_settings', { settings: { ...settings, ...change } })
  return <div className="studio-form">
    <h3 className="studio-subtitle">Persönlichkeit</h3>
    <label>Charakter<select value={settings.style ?? 'adaptiv'} onChange={event => update({ style: event.target.value })}>
      <option value="adaptiv">Adaptiv: höflich → schlagfertig → bissig, je nach deinem Ton</option>
      <option value="hoeflich">Immer höflich (klassischer Butler)</option>
      <option value="film">Schlagfertig wie im Film</option>
      <option value="bissig">Bissig und frech</option></select></label>
    <div className="studio-actions">
      <label className="studio-inline"><input type="checkbox" checked={settings.humor ?? true} onChange={event => update({ humor: event.target.checked })} /> Humor und Wortwitz</label>
      <label className="studio-inline"><input type="checkbox" checked={settings.rough ?? false} onChange={event => update({ rough: event.target.checked })} /> Derbe Sprache und Fluchen erlaubt</label>
      <label className="studio-inline"><input type="checkbox" checked={settings.flirt ?? false} onChange={event => update({ flirt: event.target.checked })} /> Charmant zurückflirten</label>
    </div>
    <small className="studio-empty">Bei Beleidigungen kontert JARVIS je nach Charakter, das Auge reagiert gereizt. Explizite sexuelle Inhalte und schädliche Hilfe bleiben ausgeschlossen.</small>
    <h3 className="studio-subtitle">Antworten</h3>
    <label>Antwortlänge<select value={settings.length} onChange={event => update({ length: event.target.value })}>
      <option value="kurz">Kurz und knapp</option><option value="normal">Normal</option><option value="ausfuehrlich">Ausführlich</option></select></label>
    <label>Gedächtnistiefe im Gespräch: {settings.depth} Wortwechsel
      <input type="range" min="1" max="10" value={settings.depth} onChange={event => update({ depth: Number(event.target.value) })} />
      <small>Mehr = JARVIS erinnert sich an mehr vom laufenden Gespräch, antwortet aber etwas langsamer.</small></label>
    <label>Kreativität im normalen Dialog: {settings.creativity == null ? 'Standard' : Number(settings.creativity).toFixed(1)}
      <input type="range" min="0" max="1.5" step="0.1" value={settings.creativity ?? 0.2} onChange={event => update({ creativity: Number(event.target.value) })} />
      <button type="button" className="text-button" onClick={() => update({ creativity: null })}>Auf Standard</button></label>
    <label>Schriftgröße im Dialog: {Math.round(settings.font * 100)} %
      <input type="range" min="0.8" max="1.5" step="0.05" value={settings.font} onChange={event => update({ font: Number(event.target.value) })} /></label>
  </div>
}

function Zugang({ item, info, send }) {
  const [value, setValue] = useState('')
  const [hilfe, setHilfe] = useState(false)
  const speichern = wert => { send('studio_secret', { key: item.key, value: wert }); setValue('') }
  return <div className={'studio-row zugang' + (item.set ? ' eingerichtet' : '')}>
    <div className="studio-row-main"><strong>{info?.name ?? item.label}</strong>
      <span>{item.set ? '✓ Eingerichtet' + (item.hint && item.hint !== 'gesetzt' ? ` (${item.hint})` : '') : 'Optional – noch nicht eingerichtet'}</span></div>
    <div className="studio-row-tools">
      <button type="button" className="text-button" aria-expanded={hilfe} onClick={() => setHilfe(!hilfe)}>{hilfe ? 'Schließen' : item.set ? 'Ändern' : 'Einrichten'}</button>
    </div>
    {hilfe && <div className="wz-full studio-form">
      {info?.wozu && <p>{info.wozu}</p>}
      {info?.schritte && <ol className="zugang-schritte">{info.schritte.map(schritt => <li key={schritt}>{schritt}</li>)}</ol>}
      {info?.link && <div className="studio-actions"><button type="button" className="secondary" onClick={() => oeffnen(info.link, info.name)}>Seite öffnen</button>
        <span className="wz-meta">Anmelden und Schlüssel erstellen machst du dort selbst.</span></div>}
      <span className="studio-actions">
        <input type={item.plain || info?.klar ? 'text' : 'password'} autoComplete="off" value={value} aria-label={(info?.name ?? item.label) + ' eintragen'}
          placeholder={item.set ? 'Neuen Wert einfügen …' : 'Hier einfügen …'} onChange={event => setValue(event.target.value)} />
        <button type="button" className="secondary" disabled={!value.trim()} onClick={() => speichern(value)}>Speichern</button>
        {item.set && <button type="button" className="text-button" onClick={() => confirm('Diesen Zugang entfernen?') && speichern('')}>Entfernen</button>}
      </span>
    </div>}
  </div>
}

function Access({ studio, send }) {
  const nach = {}
  for (const item of studio.secrets) (nach[gruppeVon(item.key)] ??= []).push(item)
  const gruppen = [...GRUPPEN, { id: 'weitere', name: 'Weitere', text: '' }].filter(gruppe => nach[gruppe.id]?.length)
  return <div className="studio-form zugaenge">
    <p className="studio-empty"><strong>Alles hier ist freiwillig.</strong> Solaris funktioniert ohne einen einzigen Zugang – lokal auf deinem PC.
      Trag nur ein, was du wirklich nutzen willst. Zugänge bleiben nur auf diesem PC und kommen nie in Exporte oder auf GitHub.</p>
    {gruppen.map(gruppe => {
      const liste = nach[gruppe.id]
      const fertig = liste.filter(item => item.set).length
      return <section key={gruppe.id} className="zugang-gruppe" aria-labelledby={'zg-' + gruppe.id}>
        <h3 id={'zg-' + gruppe.id}>{gruppe.name} <small>{fertig ? `${fertig} von ${liste.length} eingerichtet` : 'nicht eingerichtet'}</small></h3>
        {gruppe.text && <p className="wz-meta">{gruppe.text}</p>}
        {gruppe.seite
          ? <div className="studio-actions"><button type="button" className="secondary" onClick={() => gehZu(gruppe.seite)}>Einrichten unter {gruppe.seiteName}</button></div>
          : <div className="studio-list">{liste.map(item => <Zugang key={item.key} item={item} info={ZUGAENGE[item.key]} send={send} />)}</div>}
      </section>
    })}
  </div>
}

function CameraEye({ send, camera }) {
  const video = useRef(null)
  const stream = useRef(null)
  const [error, setError] = useState(null)
  const [question, setQuestion] = useState('')
  const [shot, setShot] = useState(null)
  useEffect(() => () => stream.current?.getTracks().forEach(track => track.stop()), [])
  const start = async () => {
    setError(null)
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ video: { width: 1280, height: 720 }, audio: false })
      video.current.srcObject = stream.current
      await video.current.play()
    } catch (problem) {
      setError('Kamera nicht verfügbar: ' + (problem?.message || problem))
    }
  }
  const stop = () => { stream.current?.getTracks().forEach(track => track.stop()); stream.current = null; if (video.current) video.current.srcObject = null }
  const capture = () => {
    const source = video.current
    if (!source?.videoWidth) return setError('Bitte zuerst die Kamera einschalten.')
    const canvas = document.createElement('canvas')
    canvas.width = source.videoWidth
    canvas.height = source.videoHeight
    canvas.getContext('2d').drawImage(source, 0, 0)
    const data = canvas.toDataURL('image/jpeg', 0.85)
    setShot(data)
    send('studio_camera', { data: data.split(',', 2)[1], question })
  }
  return <div className="studio-form">
    <p className="studio-empty">JARVIS schaut durch deine Webcam und beschreibt, was er sieht – oder beantwortet eine Frage dazu. Das Bild wird nur lokal mit dem Vision-Modell ausgewertet.</p>
    <video ref={video} className="studio-video" muted playsInline />
    {error && <p className="studio-notice error">{error}</p>}
    <div className="studio-actions">
      <button type="button" className="secondary" onClick={start}>Kamera einschalten</button>
      <button type="button" className="secondary" onClick={stop}>Ausschalten</button>
      <input className="studio-search" value={question} maxLength={500} placeholder="Frage zum Bild (optional), z. B. Was halte ich in der Hand?" onChange={event => setQuestion(event.target.value)} />
      <button type="button" className="send" disabled={camera?.phase === 'working'} onClick={capture}>{camera?.phase === 'working' ? 'Analysiere …' : 'Foto analysieren'}</button>
    </div>
    {shot && <img className="studio-shot" src={shot} alt="Letztes Kamerabild" />}
    {camera?.text && <p className={'studio-mission-summary' + (camera.phase === 'error' ? ' error' : '')}>{camera.text}</p>}
  </div>
}

const PROVIDERS = { ollama: 'Lokal (Ollama)', gemini: 'Gemini', groq: 'Groq', openrouter: 'OpenRouter', openai: 'OpenAI', anthropic: 'Claude' }

function Usage({ usage, send }) {
  const rows = bucket => Object.entries(bucket ?? {})
  const table = (title, bucket) => <div className="studio-usage"><h3>{title}</h3>
    {!rows(bucket).length ? <p className="studio-empty">Noch kein Verbrauch.</p> : <table><thead><tr><th>Anbieter</th><th>Anfragen</th><th>Eingabe</th><th>Ausgabe</th></tr></thead>
      <tbody>{rows(bucket).map(([name, entry]) => <tr key={name}><td>{PROVIDERS[name] ?? name}</td><td>{entry.anfragen}</td>
        <td>{entry.eingabe.toLocaleString('de-DE')}</td><td>{entry.ausgabe.toLocaleString('de-DE')}</td></tr>)}</tbody></table>}</div>
  return <div className="studio-form">
    <h3 className="studio-subtitle">Verbrauch (Tokens, bei lokalen Modellen geschätzt)</h3>
    {table('Heute', usage?.heute)}
    {table('Gesamt', usage?.gesamt)}
    <p className="studio-empty">Lokale Modelle kosten nichts. Bei OpenAI und Claude rechnen die Anbieter nach diesen Tokens ab.</p>
    <button type="button" className="text-button" onClick={() => send('studio_usage_reset', {})}>Zähler zurücksetzen</button>
  </div>
}

const ROUTINE_VORLAGEN = [
  ['Feierabend', ['Pausiere die Musik', 'Lautstärke auf 30 Prozent', 'Wie wird das Wetter morgen?', 'Welche Termine habe ich morgen?']],
  ['Arbeitsbeginn', ['Lautstärke auf 40 Prozent', 'Welche Termine habe ich heute?', 'Öffne den Explorer']],
  ['Film', ['Lautstärke auf 60 Prozent', 'Öffne YouTube']],
  ['Konzentration', ['Pausiere die Musik', 'Zeige den Desktop', 'Warte 2 Sekunden', 'Öffne den Editor']],
  ['Gaming', ['Lautstärke auf 70 Prozent', 'Öffne Steam']],
]

function Shortcuts({ studio, send }) {
  const [phrase, setPhrase] = useState('')
  const [steps, setSteps] = useState('')
  const [editing, setEditing] = useState(null)
  const reset = () => { setPhrase(''); setSteps(''); setEditing(null) }
  return <div className="studio-form">
    <p className="studio-empty">Eine Routine startet mit einem Stichwort mehrere Befehle nacheinander – zum Beispiel „Feierabend“: Musik pausieren,
      Lautstärke runter, Wetter und Termine für morgen. Starten per Sprache: „Feierabend“, „Starte Feierabend“ oder „Feierabend-Modus an“.
      Ein Schritt „Warte 5 Sekunden“ legt eine Pause ein. Per Sprache anlegen: „Lege Routine Kino an: Lautstärke auf 60 Prozent, öffne Netflix“.</p>
    <div className="routine-vorlagen" aria-label="Vorlagen">
      <span className="wz-meta">Vorlage übernehmen:</span>
      {ROUTINE_VORLAGEN.map(([name, schritte]) => <button key={name} type="button" className="secondary"
        onClick={() => { setPhrase(name); setSteps(schritte.join('\n')); setEditing(null) }}>{name}</button>)}
    </div>
    <label>Stichwort<input value={phrase} maxLength={80} placeholder="Feierabend" onChange={event => setPhrase(event.target.value)} /></label>
    <label>Befehle (ein Befehl pro Zeile, höchstens 12)<textarea rows={5} value={steps}
      placeholder={'Pausiere die Musik\nLautstärke auf 30 Prozent\nWarte 2 Sekunden\nWie wird das Wetter morgen?'} onChange={event => setSteps(event.target.value)} /></label>
    <div className="studio-actions">
      <button type="button" className="send" disabled={!phrase.trim() || !steps.trim()}
        onClick={() => { send('studio_shortcut_save', { phrase, steps: steps.split('\n').map(line => line.trim()).filter(Boolean), id: editing }); reset() }}>
        {editing ? 'Änderung speichern' : 'Routine speichern'}</button>
      {(editing || phrase || steps) && <button type="button" className="secondary" onClick={reset}>Abbrechen</button>}
    </div>
    <div className="studio-list">
      {studio.shortcuts.map(item => <div key={item.id} className="studio-row" data-editing={editing === item.id || undefined}>
        <div className="studio-row-main"><strong>„{item.phrase}“</strong><span>{item.steps.join(' → ')}</span></div>
        <div className="studio-row-tools">
          <button type="button" className="text-button" onClick={() => send('studio_shortcut_run', { id: item.id })}>Ausführen</button>
          <button type="button" className="text-button" onClick={() => { setPhrase(item.phrase); setSteps(item.steps.join('\n')); setEditing(item.id) }}>Bearbeiten</button>
          <button type="button" className="text-button danger" title="Landet im Papierkorb (System › Papierkorb) und lässt sich zurückholen"
            onClick={() => { if (editing === item.id) reset(); send('studio_shortcut_delete', { id: item.id }) }}>Löschen</button>
        </div>
      </div>)}
      {!studio.shortcuts.length && <p className="studio-empty">Noch keine Routinen. Nimm oben eine Vorlage oder lege eine eigene an.</p>}
    </div>
  </div>
}

export function StudioStatus({ studio, onOpen }) {
  if (!studio) return null
  const mode = studio.modes.find(item => item.id === studio.mode)
  const preset = studio.presets.find(item => item.id === studio.preset)
  return <button type="button" className="studio-status" onClick={onOpen} title="Einsatzmodus und Persönlichkeit ändern">
    <span>{mode?.label ?? 'Chat'}</span>
    {preset && preset.id !== 'jarvis' && <span>{preset.name}</span>}
    {studio.attachments.length > 0 && <span>📎 {studio.attachments.length}</span>}
  </button>
}

export default function StudioPanel({ section, studio, send, busy, notice, notify, draft, query, translation, active, mission, imageBusy, camera, onOpened, wz }) {
  if (!studio) return <section className="panel"><div className="panel-caption"><h2>Kommandozentrale</h2></div>
    <div className="module-body"><p className="studio-empty">Verbindung zum lokalen Backend wird aufgebaut …</p></div></section>
  return <section className="panel studio-panel" aria-label={STUDIO_SECTIONS[section]}>
    <div className="panel-caption"><h2>{STUDIO_SECTIONS[section]}</h2><StudioStatus studio={active ? studio : null} />
      {(studio.mode !== 'chat' || studio.preset !== 'jarvis' || studio.attachments.length > 0) &&
        <button type="button" className="text-button studio-reset" onClick={() => send('studio_reset', {})}>Alles zurücksetzen</button>}</div>
    <div className="module-body">
      {notice && <p className={'studio-notice' + (notice.error ? ' error' : '')} role="status">{notice.text}</p>}
      {section === 'modes' && <Modes studio={studio} send={send} />}
      {section === 'presets' && <Presets studio={studio} send={send} draft={draft} />}
      {section === 'chats' && <Chats studio={studio} send={send} busy={busy} onOpened={onOpened} preset={query} />}
      {section === 'files' && <Files studio={studio} send={send} notify={notify} />}
      {section === 'translate' && <Translator send={send} translation={translation} busy={busy} />}
      {section === 'camera' && <CameraEye send={send} camera={camera} />}
      {section === 'shortcuts' && <Shortcuts studio={studio} send={send} />}
      {section === 'mission' && <MissionPlanner send={send} mission={mission} busy={busy} />}
      {section === 'knowledge' && <Knowledge studio={studio} send={send} notify={notify} />}
      {section === 'images' && <ImageForge studio={studio} send={send} imageBusy={imageBusy} />}
      {section === 'schedule' && <Schedule studio={studio} send={send} />}
      {section === 'tune' && <Tune studio={studio} send={send} />}
      {section === 'access' && <Access studio={studio} send={send} />}
      {section === 'draw' && <Painter send={send} />}
      {section === 'tools' && <Tools studio={studio} send={send} />}
      {section === 'model' && <Models studio={studio} send={send} />}
      {WZ_SECTIONS[section] && <WerkzeugPanel section={section} wz={wz} send={send} />}
    </div>
  </section>
}
