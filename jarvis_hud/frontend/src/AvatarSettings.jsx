import React, { useEffect, useId, useRef, useState } from 'react'
import AssistantAvatar, { AVATAR_DESIGNS, AVATAR_IMAGE_URL, avatarPreferences } from './AssistantAvatar.jsx'

const SIZES = [['gross_mitte', 'Groß in der Mitte'], ['klein_ecke', 'Klein in der Ecke'], ['aus', 'Aus']]
const MOTIONS = [['lebhaft', 'Lebhaft'], ['ruhig', 'Ruhig'], ['still', 'Still']]
const FORMATS = { png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', svg: 'image/svg+xml' }
const MAX_SIZE = 2 * 1024 * 1024
export function avatarImage(identity) {
  return identity.avatar_bild ? AVATAR_IMAGE_URL + '?v=' + encodeURIComponent(identity.avatar_bild) : undefined
}

export function AvatarSettings({ identity, palette, onSave, onBack, backLabel = 'Abbrechen', active = true, hologramChoices }) {
  const [values, setValues] = useState(() => avatarPreferences(identity))
  const [upload, setUpload] = useState(null)
  const [preview, setPreview] = useState()
  const [sampling, setSampling] = useState(false)
  const [level, setLevel] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const group = useId()
  const focus = useRef(null)
  const savedImage = avatarImage(identity)
  const [, color, highlight] = palette

  useEffect(() => {
    if (active) focus.current?.focus()
    else setSampling(false)
  }, [active])
  useEffect(() => {
    if (!upload) {
      setPreview(undefined)
      return
    }
    const url = URL.createObjectURL(upload)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [upload])
  useEffect(() => {
    if (!sampling) {
      setLevel(0)
      return
    }
    const start = performance.now()
    const sample = () => {
      const elapsed = (performance.now() - start) / 1000
      setLevel((0.3 + Math.abs(Math.sin(elapsed * 15)) * .65) * Math.min(1, (2 - elapsed) * 5))
    }
    sample()
    const interval = setInterval(sample, 60)
    const timeout = setTimeout(() => setSampling(false), 2000)
    return () => { clearInterval(interval); clearTimeout(timeout) }
  }, [sampling])

  function change(field, value) {
    setValues(current => ({ ...current, [field]: value }))
    setError('')
  }

  function chooseFile(event) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    const extension = file.name.split('.').pop().toLowerCase()
    const type = Object.hasOwn(FORMATS, extension) ? FORMATS[extension] : null
    if (!file.size || file.size > MAX_SIZE || !type) {
      setError('Bitte ein PNG-, JPG- oder SVG-Bild bis 2 MB auswählen.')
      return
    }
    setUpload(file.slice(0, file.size, type))
    setError('')
  }

  async function save() {
    setBusy(true)
    setError('')
    try {
      if (values.avatar === 'eigenes_bild' && upload) {
        const response = await fetch(AVATAR_IMAGE_URL, { method: 'PUT', body: upload })
        if (!response.ok) {
          const message = await response.json().catch(() => null)
          throw new Error(message?.error || 'Das Bild konnte nicht gespeichert werden.')
        }
      }
      if (!onSave(values)) throw new Error('Die Verbindung wurde unterbrochen.')
    } catch (failure) {
      setError(failure.message)
    } finally {
      setBusy(false)
    }
  }

  return <div hidden={!active} className="avatar-settings" aria-busy={busy || undefined}
    style={{ '--avatar-preview-color': color, '--avatar-preview-highlight': highlight }}>
    <fieldset disabled={busy}>
      <legend>Gesicht</legend>
      <div className="avatar-grid avatar-face-grid">
        {AVATAR_DESIGNS.map(([id, label]) => <label key={id} className="avatar-choice">
          <input ref={values.avatar === id ? focus : null} type="radio" name={group} value={id}
            checked={values.avatar === id} onChange={() => change('avatar', id)} />
          <span className="avatar-choice-body">
            <span className="avatar-choice-art" aria-hidden="true">
              <AssistantAvatar design={id} level={level} speaking={sampling} color={color} highlight={highlight} motion={values.avatar_bewegung}
                image={preview || savedImage} placement="preview" />
            </span>
            {label}
          </span>
        </label>)}
      </div>
    </fieldset>
    {hologramChoices && <fieldset disabled={busy}>
      <legend>Hologramm-Design und Farben</legend>
      {hologramChoices}
    </fieldset>}
    <div className="avatar-options">
      {[
        ['avatar_groesse', 'Größe und Platz', SIZES],
        ['avatar_bewegung', 'Bewegung', MOTIONS],
      ].map(([field, title, options]) => <fieldset key={field} disabled={busy}>
        <legend>{title}</legend>
        {options.map(([id, label]) => <label key={id}>
          <input type="radio" name={group + field} value={id} checked={values[field] === id}
            onChange={() => change(field, id)} />
          {label}
        </label>)}
      </fieldset>)}
    </div>
    {values.avatar === 'eigenes_bild' && <label>Bild auswählen <small>PNG, JPG oder SVG bis 2 MB{upload ? ' · Bild ausgewählt' : ''}</small>
      <input type="file" accept=".png,.jpg,.jpeg,.svg,image/png,image/jpeg,image/svg+xml" disabled={busy} onChange={chooseFile} />
    </label>}
    {error && <p className="forge-help" role="alert">{error}</p>}
    <div className="voice-buttons">
      <button type="button" className="secondary" disabled={busy || (values.avatar === 'eigenes_bild' && !upload && !savedImage)}
        onClick={save}>{busy ? 'Speichert …' : 'Übernehmen'}</button>
      <button type="button" className="secondary" disabled={sampling || busy} onClick={() => setSampling(true)}>Sprechen testen</button>
      <button type="button" className="text-button" disabled={busy} onClick={onBack}>{backLabel}</button>
    </div>
  </div>
}

export function AvatarDialog({ identity, palette, onSave, onClose }) {
  const dialog = useRef(null)
  useEffect(() => { dialog.current?.showModal() }, [])
  return <dialog ref={dialog} className="zj-modal name-picker avatar-dialog" aria-labelledby="zj-gesicht-titel"
    onCancel={event => {
      event.preventDefault()
      if (!dialog.current.querySelector('.avatar-settings[aria-busy="true"]')) onClose()
    }}>
    <div className="panel-caption"><h2 id="zj-gesicht-titel">Aussehen</h2></div>
    <AvatarSettings identity={identity} palette={palette} onSave={onSave} onBack={onClose} />
  </dialog>
}
