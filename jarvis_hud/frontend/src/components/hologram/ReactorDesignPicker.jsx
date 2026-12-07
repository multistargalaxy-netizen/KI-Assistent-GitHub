import React, { useEffect, useId, useRef, useState } from 'react'
import { REACTOR_DESIGNS, reactorColors } from './reactorDesigns.js'
import { restingVoiceColors } from '../../voiceSpectrum.js'

export function ReactorPreview({ paths, colors }) {
  return <svg viewBox="-2.7 -2.7 5.4 5.4" aria-hidden="true" focusable="false">
    <g transform="scale(1 -1)" fill="none" strokeWidth=".038" strokeLinecap="round" strokeLinejoin="round">
      {paths.map(({ points, tone, opacity }, index) => <polyline key={index}
        points={points.map(([x, y]) => x.toFixed(3) + ',' + y.toFixed(3)).join(' ')}
        stroke={colors[tone]} opacity={opacity} />)}
      <circle r=".54" stroke={colors[1]} />
      <circle r=".27" stroke={colors[2]} opacity=".65" />
      <circle r=".11" fill={colors[2]} />
    </g>
  </svg>
}

export function ReactorDesignChoices({ value, onChange, color, customColor }) {
  const radioGroup = useId()
  return <div className="zj-reaktor-auswahl">
    {Object.entries(REACTOR_DESIGNS).map(([id, { label, paths }]) => {
      const colors = reactorColors(id, color, customColor)
      return <label key={id} className="zj-reaktor-option" style={{ '--reactor-swatch': colors[1] }}>
        <input type="radio" name={radioGroup} value={id} checked={value === id}
          onChange={() => onChange(id)} />
        <span className="zj-reaktor-karte">
          <ReactorPreview colors={restingVoiceColors(colors)} paths={paths} />
          {label}
        </span>
      </label>
    })}
  </div>
}

export default function ReactorDesignPicker({ value, color, customColor, onSave, onClose }) {
  const [picked, setPicked] = useState(value)
  const dialog = useRef(null)
  useEffect(() => {
    const current = dialog.current
    current.showModal()
    current.querySelector('input:checked')?.focus({ preventScroll: true })
    return () => current.close()
  }, [])

  return <dialog ref={dialog} className="zj-reaktor-dialog" aria-labelledby="zj-reaktor-titel"
    onCancel={event => { event.preventDefault(); onClose() }}>
    <h2 id="zj-reaktor-titel">Hologramm-Design</h2>
    <ReactorDesignChoices value={picked} onChange={setPicked} color={color} customColor={customColor} />
    <div className="zj-reaktor-aktionen">
      <button type="button" className="zj-knopf zj-leer" onClick={onClose}>Abbrechen</button>
      <button type="button" className="zj-knopf" onClick={() => onSave(picked)}>Übernehmen</button>
    </div>
  </dialog>
}
