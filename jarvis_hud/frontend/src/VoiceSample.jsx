import React, { useRef, useState } from 'react'

const CHUNK = 512 * 1024

async function uploadSample(file) {
  const id = crypto.randomUUID().replaceAll('-', '')
  const parts = Math.max(1, Math.ceil(file.size / CHUNK))
  for (let index = 0; index < parts; index++) {
    const response = await fetch(`/api/voice/sample/upload/${id}/${index}`, {
      method: 'PUT', headers: { 'Content-Type': 'application/octet-stream' },
      body: file.slice(index * CHUNK, (index + 1) * CHUNK),
    })
    if (!response.ok) throw new Error((await response.json().catch(() => ({}))).error || 'Upload fehlgeschlagen.')
  }
  const response = await fetch(`/api/voice/sample/upload/${id}/finish`, { method: 'POST' })
  const result = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(result.error || 'Die Datei konnte nicht umgewandelt werden.')
  return result
}

/** Eigene Stimme (XTTS-v2): bis 30 s aufnehmen (endet von selbst), .wav/.mp3 hochladen, anhören, löschen. */
export default function VoiceSample({ settings, live, send }) {
  const input = useRef(null)
  const [busy, setBusy] = useState('')
  const [message, setMessage] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)
  const ready = Boolean(settings)
  const recording = Boolean(settings?.sample_recording) && live?.phase !== 'idle' && live?.phase !== 'saved'
  const hasSample = Boolean(settings?.clone_sample_exists)
  const blocked = !ready || recording || Boolean(busy)

  async function upload(event) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    if (!/\.(wav|mp3)$/i.test(file.name)) {
      setMessage('Bitte eine .wav- oder .mp3-Datei auswählen.')
      return
    }
    setBusy('upload')
    setMessage('Datei wird entrauscht und umgewandelt …')
    try {
      const result = await uploadSample(file)
      setMessage(result.clone_ready ? `Stimmprobe gespeichert (${result.seconds} s). XTTS-v2 ist aktiv.`
        : `Stimmprobe gespeichert (${result.seconds} s). ${result.hint ?? ''}`)
    } catch (error) {
      setMessage(error.message)
    } finally {
      setBusy('')
      send('voice_settings_get', {})
    }
  }

  async function remove() {
    if (!confirmDelete) {
      setConfirmDelete(true)
      setTimeout(() => setConfirmDelete(false), 5000)
      return
    }
    setConfirmDelete(false)
    setBusy('delete')
    try {
      const response = await fetch('/api/voice/sample', { method: 'DELETE' })
      if (!response.ok) throw new Error('Löschen fehlgeschlagen.')
      setMessage('Stimmprobe gelöscht. Die Standardstimme ist wieder aktiv.')
    } catch (error) {
      setMessage(error.message)
    } finally {
      setBusy('')
      send('voice_settings_get', {})
    }
  }

  const seconds = live?.phase === 'recording' ? live.seconds : null
  return <section className="voice-sample" aria-labelledby="voice-sample-title">
    <h3 id="voice-sample-title">Custom Voice Clone (XTTS-v2)</h3>
    <p>XTTS-v2 und die damit erzeugte Sprachausgabe sind nur für nicht-kommerzielle Nutzung vorgesehen.</p>
    <p>Status: {settings?.clone_ready ? 'bereit' : hasSample ? (settings?.clone_sample ? 'Probe vorhanden' : 'Probe ungültig') : 'keine Stimmprobe'}
      {settings?.profile === 'clone' && ' · aktiv'}</p>
    {!recording && settings?.sample_text && <div className="voice-sample-live">
      <p>So geht es: Auf „Eigene Stimme aufnehmen“ klicken und diesen Text in Ruhe vorlesen. Die Aufnahme endet von selbst,
        wenn Sie fertig gesprochen haben – oder mit „Fertig“.</p>
      <blockquote>{settings.sample_text}</blockquote>
    </div>}
    {recording && <div className="voice-sample-live" role="status">
      <p>Bitte laut und deutlich vorlesen:</p>
      <blockquote>{settings?.sample_text}</blockquote>
      <meter min="0" max="1" value={live?.level ?? 0} aria-label="Mikrofonpegel" />
      <span>{live?.phase === 'processing' ? 'Wird entrauscht und gespeichert …'
        : seconds != null ? `Aufnahme läuft – endet automatisch nach einer Sprechpause (höchstens noch ${seconds} s)` : 'Mikrofon wird geöffnet …'}</span>
    </div>}
    <div className="voice-buttons">
      {recording
        ? <>
          <button type="button" className="secondary" disabled={live?.phase === 'processing'}
            onClick={() => send('voice_sample_finish', {})}>Fertig – Aufnahme speichern</button>
          <button type="button" className="text-button" onClick={() => send('voice_sample_cancel', {})}>Abbrechen</button>
        </>
        : <button type="button" className="secondary" disabled={blocked} onClick={() => { setMessage(''); send('voice_sample_record', {}) }}>
          Eigene Stimme aufnehmen</button>}
      <button type="button" className="secondary" disabled={blocked} onClick={() => input.current?.click()}>
        {busy === 'upload' ? 'Wird umgewandelt …' : 'Audio-Datei hochladen (.wav / .mp3)'}</button>
      <input ref={input} type="file" accept=".wav,.mp3,audio/wav,audio/mpeg" hidden onChange={upload} />
      <button type="button" className="secondary" disabled={!settings?.clone_ready || blocked}
        onClick={() => send('voice_preview', { profile: 'clone' })}>Hörprobe abspielen</button>
      <button type="button" className="secondary voice-sample-delete" disabled={!hasSample || blocked} onClick={remove}>
        {busy === 'delete' ? 'Wird gelöscht …' : confirmDelete ? 'Wirklich löschen?' : 'Stimmprobe löschen (.wav)'}</button>
    </div>
    {!settings?.clone_ready && settings?.clone_hint && hasSample && <p className="voice-settings-error">{settings.clone_hint}</p>}
    {live?.error && !recording && <p className="voice-settings-error" role="alert">{live.error}</p>}
    {live?.phase === 'saved' && !message && <p role="status">{settings?.clone_ready ? 'Stimmprobe gespeichert. XTTS-v2 ist aktiv.' : 'Stimmprobe gespeichert.'}</p>}
    {message && <p role="status">{message}</p>}
  </section>
}
