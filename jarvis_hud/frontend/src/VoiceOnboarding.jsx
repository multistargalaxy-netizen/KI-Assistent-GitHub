import React, { useEffect, useRef, useState } from 'react'
import { MikrofonWahl } from './AudioRoute.jsx'
import HologramCanvas from './components/hologram/HologramCanvas.jsx'
import { VoiceScope } from './DeckGraphics.jsx'
import VoiceSettings, { VoiceChoices, voiceLabel } from './VoiceSettings.jsx'
import LanguagePicker from './Sprachen.jsx'
import { PersonFields } from './PeopleSettings.jsx'
import VoiceSample from './VoiceSample.jsx'

export function Readout({ settings, send }) {
  return <label className="voice-profile"><span>Antworten vorlesen</span>
    <select value={settings?.readout ?? 'always'} disabled={!settings}
      onChange={event => send('voice_readout', { mode: event.target.value })}>
      <option value="always">Immer vorlesen</option><option value="voice">Nur bei Sprache</option><option value="silent">Lautlos</option>
    </select>
  </label>
}

export function InstallationCheck({ disabled = false, onCancel, onStart }) {
  const [launching, setLaunching] = useState(false)
  const [error, setError] = useState('')

  async function check() {
    setLaunching(true)
    setError('')
    onStart?.()
    try {
      const result = await window.pywebview.api.check_installation()
      if (result?.ok) return
      setError(result?.error || 'Die Installationsprüfung konnte nicht geöffnet werden.')
    } catch {
      setError('Die Installationsprüfung konnte nicht geöffnet werden.')
    }
    setLaunching(false)
  }

  return <div className="installation-check">
    <p>Solaris lädt fehlende Dateien in den Ordner deiner aktuellen Installation. Den Fortschritt siehst du im Solaris-Fenster in Prozent. Talos schließt sich für die Prüfung.</p>
    <div className="studio-actions">
      {onCancel && <button type="button" className="secondary" autoFocus disabled={launching} onClick={onCancel}>Später</button>}
      <button type="button" className={onCancel ? 'zj-knopf' : 'secondary'} disabled={disabled || launching} onClick={check}>
        {launching ? 'Einrichtung wird geöffnet …' : onCancel ? 'Prüfen und nachinstallieren' : 'Installation prüfen'}
      </button>
    </div>
    {error && <p role="alert">{error}</p>}
  </div>
}

export function InstallationRepairDialog({ findings, onClose, onStart }) {
  const dialog = useRef(null)
  useEffect(() => {
    const element = dialog.current
    if (element && !element.open) element.showModal()
  }, [])

  function close() {
    dialog.current.close()
    onClose()
  }

  return <dialog ref={dialog} className="zj-modal installation-repair-dialog" aria-labelledby="installation-repair-title"
    onCancel={event => { event.preventDefault(); close() }}>
    <h2 id="installation-repair-title">Solaris II · Installation prüfen</h2>
    <ul>{findings.map((item, index) => <li key={index}>{item}</li>)}</ul>
    <InstallationCheck onCancel={close} onStart={onStart} />
  </dialog>
}

export default function VoiceOnboarding({ audioRoute, settings, calibration, sample, voice, voiceError, send, rotation, signals, sound, identity = null, reactorDesign, installationCheckAvailable }) {
  const [step, setStep] = useState(0)
  const owner = settings.people?.find(person => person.id === 'owner')
  const [name, setName] = useState(owner?.name ?? '')
  const [origin, setOrigin] = useState(owner?.origin ?? '')
  const [anrede, setAnrede] = useState(owner?.anrede ?? '')
  const [feedback, setFeedback] = useState('')
  const [finishing, setFinishing] = useState(false)
  const dialog = useRef(null)
  const player = useRef(null)
  const playback = useRef(0)
  const audioMode = useRef('auto')
  audioMode.current = audioRoute?.mode ?? 'auto'
  const measured = useRef(settings.calibrated)
  const recording = useRef(null)
  const trackLevels = useRef({})
  const playing = useRef(null)
  const wizardSignals = useRef(signals.current)
  recording.current = settings.calibrating ? calibration : sample?.phase === 'recording' ? sample : null

  function stopClip() {
    playback.current += 1
    playing.current = null
    player.current?.pause()
    return window.pywebview?.api?.onboarding_sound?.('stop')?.catch(() => {})
  }

  async function playClip(clip) {
    const stopping = stopClip()
    const turn = playback.current
    setFeedback('')
    await stopping
    if (turn !== playback.current) return
    const playNative = window.pywebview?.api?.onboarding_sound
    if (playNative) {
      try {
        if (await playNative(clip, audioMode.current)) {
          if (turn === playback.current) playing.current = { clip, started: performance.now() }
          return
        }
      } catch {
        // Fall back to the WebView's Windows output if the native route is unavailable.
      }
    }
    if (turn !== playback.current) return
    const audio = new Audio('/assets/onboarding/' + clip + '.wav')
    player.current = audio
    try {
      await audio.play()
      if (turn === playback.current) playing.current = { clip, audio }
    } catch {
      if (turn === playback.current) setFeedback('Die Wiedergabe konnte nicht starten. Versuche es über „Begrüßung anhören“ oder wähle eine Stimme.')
    }
  }

  useEffect(() => {
    dialog.current?.showModal()
    dialog.current?.querySelector('button[aria-pressed=true]')?.focus({ preventScroll: true })
    if (window.pywebview?.api?.onboarding_sound) playClip('welcome')
    else {
      const timer = setTimeout(welcome, 1200)
      window.addEventListener('pywebviewready', welcome, { once: true })
      function welcome() {
        clearTimeout(timer)
        window.removeEventListener('pywebviewready', welcome)
        if (!playback.current) playClip('welcome')
      }
      return () => {
        clearTimeout(timer)
        window.removeEventListener('pywebviewready', welcome)
        stopClip()
      }
    }
    return stopClip
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    fetch('/assets/onboarding/levels.json', { signal: controller.signal }).then(response => response.json())
      .then(data => { trackLevels.current = data }).catch(() => {})
    let frame
    const render = now => {
      const current = playing.current
      const seconds = current && (current.audio ? current.audio.currentTime : (now - current.started) / 1000)
      const sample = current && !current.audio?.ended && trackLevels.current[current.clip]?.[Math.floor(seconds * 14)]
      const mic = recording.current
      wizardSignals.current = sample ? { ...signals.current, phase: 'speaking', level: sample[0], bands: sample[1] }
        : mic ? { ...signals.current, phase: 'recording', level: mic.level, bands: [] } : signals.current
      frame = requestAnimationFrame(render)
    }
    frame = requestAnimationFrame(render)
    return () => { controller.abort(); cancelAnimationFrame(frame) }
  }, [signals])

  useEffect(() => {
    if (settings.calibrated && !measured.current && step === 2) playClip('mic-ready')
    measured.current = settings.calibrated
  }, [settings.calibrated, step])

  useEffect(() => {
    if (!finishing) return
    const timeout = setTimeout(() => {
      setFinishing(false)
      setFeedback('Solaris II hat den Abschluss noch nicht bestätigt. Bitte erneut versuchen.')
    }, 7500)
    return () => clearTimeout(timeout)
  }, [finishing])

  function submit(type, data = {}) {
    setFeedback('')
    if (send(type, data)) return true
    setFeedback('Die Verbindung zu Solaris II ist unterbrochen. Versuche es nach dem Wiederverbinden erneut.')
    return false
  }

  async function go(next) {
    await stopClip()
    if (step === 0 && next === 1 && (name !== (owner?.name ?? '') || origin !== (owner?.origin ?? '') || anrede !== (owner?.anrede ?? ''))) {
      if (!submit('voice_person', { action: 'save', person: 'owner', name, origin, anrede })) return
    }
    if (settings.calibrating) submit('voice_calibrate_cancel')
    setStep(next)
  }

  function finish() {
    stopClip()
    if (submit('voice_onboard_finish')) setFinishing(true)
  }

  return <dialog ref={dialog} className="zj-modal voice-wizard onboarding-dialog" aria-labelledby="voice-wizard-title" onCancel={event => event.preventDefault()}>
    <header className="panel-caption setup-caption"><span>Sprache einrichten</span><span className="bracket">Schritt {step + 1} / 4</span></header>
    <div className="setup-content">
    <div className="zj-einrichtung-bild">
      <div className="wizard-eye">
        <HologramCanvas rotation={rotation} signals={wizardSignals} sound={sound} reactorDesign={reactorDesign} />
      </div>
      <VoiceScope signals={wizardSignals} phase={settings.calibrating ? 'Mikrofon' : 'Sprachassistent'} />
    </div>
    <div className="forge-form">
      <h2 id="voice-wizard-title">{['Willkommen bei Solaris II', 'Stimme auswählen', 'Mikrofon kalibrieren', 'Stimme einlernen'][step]}</h2>
      {step === 0 && <>
        <PersonFields name={name} origin={origin} setName={setName} setOrigin={setOrigin} anrede={anrede} setAnrede={setAnrede} />
        <h3 className="setup-subtitle">Sprachen</h3>
        <LanguagePicker settings={settings} send={submit} />
        <p>Deine Angaben bleiben im portablen Solaris-Ordner.</p>
        {installationCheckAvailable && <InstallationCheck disabled={finishing} />}
        <button type="button" className="text-button replay-welcome" onClick={() => playClip('welcome')}>Begrüßung anhören</button>
      </>}
      {step === 1 && <>
        <p>Wähle die Stimme für deine Antworten. Beim Anklicken hörst du eine Probe. Weitere deutsche und englische Stimmen findest du in den Listen darunter – fehlende werden beim Auswählen einmalig geladen.</p>
        <div className="voice-buttons">{[['uk', 'Englisch (' + voiceLabel(settings, 'en') + ')'], ['de', 'Deutsch (' + voiceLabel(settings, 'de') + ')'],
          ['clone', 'Eigene Stimme (Klon)']].map(([profile, label]) =>
          <button key={profile} type="button" className="secondary" aria-pressed={settings.profile === profile}
            title={profile === 'clone' && !settings.clone_ready ? 'Erst unten eine Sprachprobe aufnehmen, dann ist die eigene Stimme wählbar.' : undefined}
            onClick={() => {
              if (profile === 'clone' && !settings.clone_ready) {
                setFeedback(settings.hint || 'Für die eigene Stimme nimm zuerst unten eine Sprachprobe auf. Danach kannst du sie hier wählen.')
                return
              }
              setFeedback('')
              if (profile === 'clone') {
                stopClip()
                submit('voice_preview', { profile })
              } else {
                submit('voice_profile', { profile })
                playClip('preview-' + profile)
              }
            }}>{label}</button>)}</div>
        <VoiceChoices settings={settings} send={submit} />
        <VoiceSample settings={settings} live={sample} send={submit} />
        <button type="button" className="text-button replay-welcome" onClick={() => playClip('welcome')}>Begrüßung anhören</button>
        <Readout settings={settings} send={submit} />
      </>}
      {step === 2 && <>
        <div className="audio-settings"><MikrofonWahl state={audioRoute} send={submit} /></div>
        <p>Danach: Bleib während der vier Sekunden kurz still. Der Assistent misst den Raumpegel über das gewählte Mikrofon.</p>
        <label>Mikrofonpegel <meter min="0" max="1" value={settings.calibrating ? calibration?.level ?? 0 : 0} /></label>
        <button type="button" className="secondary" disabled={settings.calibrating}
          onClick={() => { stopClip(); submit('voice_calibrate') }}>
          {settings.calibrating ? (calibration?.seconds ? 'Messung läuft · ' + calibration.seconds + ' s' : 'Mikrofon wird geöffnet …')
            : settings.calibrated ? 'Erneut messen' : 'Messung starten'}
        </button>
        {settings.calibrated && !settings.calibrating && <span role="status">Mikrofon kalibriert</span>}
      </>}
      {step === 3 && <VoiceSettings settings={settings} voice={voice} send={submit} onboarding />}
      {(feedback || voiceError || (step !== 3 && settings.error)) && <p role="alert">{feedback || settings.error || voiceError}</p>}
      <div className="voice-buttons">
        {step > 0 && <button type="button" className="secondary" disabled={finishing} onClick={() => go(step - 1)}>Zurück</button>}
        {step < 3 && <button type="button" className="text-button" disabled={finishing} onClick={finish}>Später einrichten</button>}
        <button type="button" className="secondary" disabled={finishing}
          onClick={() => step === 3 ? finish() : go(step + 1)}>
          {finishing ? 'Wird gespeichert …' : step === 3 ? 'Einrichtung abschließen' : step === 2 && !settings.calibrated ? 'Später kalibrieren' : 'Weiter'}
        </button>
      </div>
    </div>
    </div>
  </dialog>
}

export function ShutdownConfirm({ status, send, name = 'Solaris', rotation, signals, sound, reactorDesign }) {
  const dialog = useRef(null)
  const weiterlaufen = useRef(null)
  useEffect(() => {
    dialog.current?.showModal()
    weiterlaufen.current?.focus({ preventScroll: true })
  }, [])
  const closing = status.phase === 'closing'
  const cancel = () => send('shutdown_decision', { approved: false })
  return <dialog ref={dialog} className="zj-abschalten" aria-labelledby="shutdown-title"
    onCancel={event => { event.preventDefault(); if (!closing) cancel() }}>
    <div className="zj-abschalten-auge">
      <HologramCanvas rotation={rotation} signals={signals} sound={sound} reactorDesign={reactorDesign} />
    </div>
    <div className="zj-abschalten-inhalt">
      <h2 id="shutdown-title" aria-live="polite">{closing ? name + ' wird beendet' : name + ' beenden?'}</h2>
      {status.phase === 'listening' && <p role="status">Sage innerhalb von zehn Sekunden „Ja“ oder „Nein“.</p>}
      {!closing && <div className="zj-abschalten-aktionen">
        <button type="button" className="zj-knopf zj-leer" ref={weiterlaufen} onClick={cancel}>Im Hintergrund weiterlaufen</button>
        <button type="button" className="zj-knopf zj-gefahr" onClick={() => send('shutdown_decision', { approved: true })}>Ja, beenden</button>
      </div>}
    </div>
  </dialog>
}
