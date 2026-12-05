import React, { useEffect, useRef, useState } from 'react'
import HologramCanvas from './HologramCanvas.jsx'
import { reactorDesignId } from './reactorDesigns.js'
import { restingVoiceColors } from '../../voiceSpectrum.js'
import ModuleConduits, { NODES } from './ModuleConduits.jsx'
import './hologram.css'

const description = 'Ziehen · Drehen / Mausrad · Zoom'

function Reticle() {
  return <div className="hologram-reticle" aria-hidden="true"><i /><i /><i /><i /></div>
}

function Signal({ bands, phase }) {
  const levels = Array.from({ length: 8 }, (_, index) => bands[index] || 0)
  return <div className="hologram-signal" aria-label="Sprachfrequenzen" role="meter" aria-valuemin={0} aria-valuemax={100}
    aria-valuenow={Math.round(Math.max(...levels) * 100)}>
    {levels.map((level, index) => <i key={index} style={{ '--band': Math.max(.07, level) }} />)}
    <span>{phase}</span>
  </div>
}

export function ReactorPanel({ modeLabel, rotation, signals, bands, phase, busy, alarm, sound, showViewer, modulePulse, activeModules, openModule, reactorDesign, onChooseDesign, paused, expanded, onToggleSize, displayTarget, onDisplayReady, resume }) {
  const [reset, setReset] = useState(0)
  const [picked, setPicked] = useState(null)
  return <section className="hologram-panel" aria-label="Hologramm-Kern">
    <div className="hologram-stage" id="cockpit-reactor-stage">
      <div className="projection-deck" aria-hidden="true"><i /><i /><i /></div>
      <div className="flight-crosshair" aria-hidden="true"><i /><i /><i /><i /></div>
      <Reticle />
      <HologramCanvas rotation={rotation} signals={signals} reset={reset} sound={sound} onPick={setPicked}
        reactorDesign={reactorDesign} paused={paused} displayTarget={displayTarget} onDisplayReady={onDisplayReady} />
      <ModuleConduits stamps={modulePulse} active={activeModules} />
      <div className="hologram-info">
        <h2>Ocular Core</h2>
        {alarm && <div className="hologram-kicker"><span className="led online" />{alarm}</div>}
        {!alarm && modeLabel && <div className="hologram-kicker mode-kicker"><span className="led online" />Modus · {modeLabel}</div>}
        <span className="hologram-rule" aria-hidden="true" />
        <Signal bands={bands} phase={phase} />
      </div>
      <div className="hologram-controls">
        <button type="button" className="secondary" onClick={showViewer}>3D-Viewer öffnen <span aria-hidden="true">↗</span></button>
        <button type="button" className="text-button" onClick={onChooseDesign}>Hologramm-Design …</button>
        <button type="button" className="text-button" onClick={() => setReset(value => value + 1)}>Ansicht zurücksetzen</button>
      </div>
      {onToggleSize && <button type="button" className="secondary reactor-size-toggle" onClick={onToggleSize}
        aria-controls="cockpit-reactor-stage" aria-expanded={expanded}>
        {expanded ? 'Kern verkleinern' : 'Kern vergrößern'}
      </button>}
    </div>
    <div className="module-dock" aria-label="Verbundene Module">
      {NODES.map(([key, title]) => <button key={key} type="button" className="module-node" data-active={activeModules.has(key)}
        onClick={() => openModule(key)} title={activeModules.has(key) ? `${title} arbeitet` : `${title} öffnen`}>
        <i key={modulePulse[key]} data-pulse={modulePulse[key] != null} aria-hidden="true" />{title}
      </button>)}
      {resume && <button type="button" className="module-node module-resume" onClick={resume.open}
        title={`Zuletzt geöffnet: ${resume.area} › ${resume.label} – klicken zum Zurückkehren`}>
        <span aria-hidden="true">↩</span><span className="module-resume-text">Zuletzt geöffnet: {resume.label}</span>
      </button>}
    </div>
    <div className="hologram-strip"><span>{description} / Klick · Kernfokus</span><strong aria-live="polite">{picked || (busy ? 'Verarbeitung' : 'Orbitsteuerung')}</strong></div>
  </section>
}

export function BlueprintPanel({ file, setFile, rotation, signals, sound, command }) {
  const [model, setModel] = useState(null)
  const [picked, setPicked] = useState(null)
  const [reset, setReset] = useState(0)
  const [state, setState] = useState({ exhibit: false, exploded: false, playing: false, speed: 1, scanning: false, effect: 'none' })
  const [clipIndex, setClipIndex] = useState(0)
  const [hint, setHint] = useState(null)
  const control = useRef(null)
  const pending = useRef(null)
  const ready = Boolean(model && !model.loading && !model.error && model.triangles)
  const canExplode = ready && model.pieces > 1
  const clips = ready ? model.clips ?? [] : []

  useEffect(() => { setClipIndex(0) }, [file])
  useEffect(() => {
    if (!hint) return
    const timeout = setTimeout(() => setHint(null), 4500)
    return () => clearTimeout(timeout)
  }, [hint])

  function run(action) {
    const view = control.current
    if (!view || !ready) {
      if (!file) setHint('Bitte zuerst eine Modelldatei öffnen.')
      else pending.current = action
      return
    }
    if (action === 'explode' || action === 'assemble') {
      if (!canExplode) {
        setHint('Dieses Modell besteht aus einem durchgehenden Stück und lässt sich nicht zerlegen.')
        return
      }
      view.explode(action === 'explode')
    } else if (action === 'rotate') view.exhibit(true)
    else if (action === 'still') view.exhibit(false)
    else if (action === 'scan') view.scan()
    else if (['float', 'pulse', 'glitch', 'calm'].includes(action)) view.effect(action)
    else if (action === 'play') {
      if (!clips.length) { setHint('Dieses Modell enthält keine eingebaute Animation.'); return }
      if (state.playing) return
      if (state.exploded) { setHint('Erst zusammenbauen, dann läuft die Animation weiter.'); return }
      if (!view.resume()) view.play(clipIndex)
    } else if (action === 'pause') {
      if (!clips.length) { setHint('Dieses Modell enthält keine eingebaute Animation.'); return }
      view.pause()
    }
  }

  useEffect(() => { if (command?.action) run(command.action) }, [command?.key])
  useEffect(() => {
    if (ready && pending.current) {
      const action = pending.current
      pending.current = null
      run(action)
    }
  }, [ready])

  return <section className="hologram-panel blueprint-panel" aria-label="3D-Hologramm-Viewer">
    <div className="hologram-stage">
      <Reticle />
      <HologramCanvas viewer file={file} rotation={rotation} signals={signals} reset={reset} sound={sound} onModel={setModel} onPick={setPicked}
        control={control} onViewer={setState} />
      <div className="hologram-info">
        <div className="hologram-kicker"><span className="led online" />{state.scanning ? 'Aufbau läuft' : state.exploded ? 'Explosionsansicht'
          : state.playing ? 'Animation läuft' : state.exhibit ? 'Ausstellung' : { float: 'Schwebt', pulse: 'Pulsiert', glitch: 'Signalstörung' }[state.effect] ?? 'Wireframe'}</div>
        <h2>BLUEPRINT<br />VIEWER</h2>
        <span className="hologram-rule" aria-hidden="true" />
        <span className="blueprint-file" title={file?.name}>{file?.name || 'GLB / STL'}</span>
        {file && <span className="blueprint-metadata" role="status">{model?.loading ? 'Modell wird geladen …' :
          model?.error ? model.error : model ?
            `${model.triangles.toLocaleString('de-DE')} ${model.triangles === 1 ? 'Dreieck' : 'Dreiecke'} · ${Math.max(model.parts, model.pieces || 0)} ${Math.max(model.parts, model.pieces || 0) === 1 ? 'Teil' : 'Teile'}`
            + (clips.length ? ` · ${clips.length} ${clips.length === 1 ? 'Animation' : 'Animationen'}` : '') : ''}</span>}
        {hint && <span className="blueprint-hint" role="status">{hint}</span>}
      </div>
      <div className="hologram-controls">
        <label className="secondary blueprint-upload" htmlFor="blueprint-file">Modelldatei öffnen <span aria-hidden="true">+</span></label>
        <input id="blueprint-file" type="file" className="sr-only" accept=".glb,.stl"
          onChange={event => {
            const next = event.target.files[0]
            if (next) { sound('scan', true); setFile(next) }
            event.target.value = ''
          }} />
        {file && <button type="button" className="text-button" onClick={() => setFile(null)}>Modell schließen</button>}
        <button type="button" className="text-button" onClick={() => setReset(value => value + 1)}>Ansicht zurücksetzen</button>
      </div>
    </div>
    <div className="blueprint-tools" role="toolbar" aria-label="Modell bewegen">
      <button type="button" className="secondary" role="switch" aria-checked={state.exhibit} disabled={!ready}
        onClick={() => run(state.exhibit ? 'still' : 'rotate')} title="Modell dreht sich langsam auf einem Sockel">Ausstellung</button>
      <button type="button" className="secondary" role="switch" aria-checked={state.exploded} disabled={!canExplode}
        title={canExplode ? 'Einzelteile oder Körperteile auseinanderfahren und beschriften' : ready ? 'Das Modell ist ein durchgehendes Stück ohne Skelett' : 'Erst ein Modell öffnen'}
        onClick={() => run(state.exploded ? 'assemble' : 'explode')}>{state.exploded ? 'Zusammenbauen' : 'Zerlegen'}</button>
      <button type="button" className="secondary" disabled={!ready || state.scanning} onClick={() => run('scan')}
        title="Scan-Linie baut das Modell neu auf">Aufbau-Scan</button>
      <label className="blueprint-speed">Effekt
        <select value={state.effect === 'none' ? 'calm' : state.effect} disabled={!ready} onChange={event => run(event.target.value)}>
          <option value="calm">Keiner</option>
          <option value="float">Schweben</option>
          <option value="pulse">Pulsieren</option>
          <option value="glitch">Glitch</option>
        </select>
      </label>
      {clips.length > 0 && <>
        <span className="blueprint-divider" aria-hidden="true" />
        {clips.length > 1 && <select aria-label="Animation wählen" value={clipIndex} onChange={event => {
          const index = Number(event.target.value)
          setClipIndex(index)
          if (state.playing) control.current?.play(index)
        }}>
          {clips.map((name, index) => <option key={index} value={index}>{name}</option>)}
        </select>}
        <button type="button" className="secondary" onClick={() => {
          if (state.playing) control.current?.pause()
          else if (!control.current?.resume()) control.current?.play(clipIndex)
        }}>{state.playing ? 'Pause' : 'Abspielen'}</button>
        <button type="button" className="text-button" onClick={() => control.current?.play(clipIndex)}>Von vorn</button>
        <label className="blueprint-speed">Tempo
          <select value={String(state.speed)} onChange={event => control.current?.speed(Number(event.target.value))}>
            {[.25, .5, 1, 1.5, 2].map(value => <option key={value} value={String(value)}>{String(value).replace('.', ',')}×</option>)}
          </select>
        </label>
      </>}
    </div>
    <div className="hologram-strip"><span>{description} / Rechts ziehen · Verschieben / Klick · Teilwahl</span>
      <strong aria-live="polite">{picked ?? 'Modellauswahl'}</strong></div>
  </section>
}

export function BootSequence({ connected, ready, name, reactorDesign, palette, displayRef, painted }) {
  const [visible, setVisible] = useState(() => !matchMedia('(prefers-reduced-motion: reduce)').matches)
  const [renderTimedOut, setRenderTimedOut] = useState(false)
  const finishing = painted || renderTimedOut
  useEffect(() => {
    if (!ready || !visible || finishing) return
    const timeout = setTimeout(() => setRenderTimedOut(true), 4000)
    return () => clearTimeout(timeout)
  }, [ready, visible, finishing])
  useEffect(() => {
    if (!visible || !finishing) return
    const timeout = setTimeout(() => setVisible(false), 2000)
    return () => clearTimeout(timeout)
  }, [visible, finishing])
  if (!ready || !visible) return null
  const design = reactorDesignId(reactorDesign)
  const colors = restingVoiceColors(palette)
  const [gold, orange, red] = colors
  return <div className="hologram-boot" data-reactor-design={design} data-finishing={finishing || undefined} aria-hidden="true"
    style={{ '--boot-tint': palette[1], '--boot-gold': gold, '--boot-orange': orange, '--boot-red': red }}>
    <div className="boot-display">
      <div className="boot-iris" ref={displayRef} />
      <span>{name}</span>
      <strong>SYSTEMCHECK</strong>
      <div className="boot-progress"><i /></div>
      <span>{connected ? 'BACKEND VERBUNDEN' : 'BACKEND WIRD GEPRÜFT'} · WEBCAM AUS</span>
    </div>
  </div>
}
