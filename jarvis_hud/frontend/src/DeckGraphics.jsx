import React, { useEffect, useRef } from 'react'
import { audioMode, bandLevel, bandPalette, spectra } from './voiceSpectrum.js'

const shapes = {
  core: <><path d="M6 22 17 4l9 23-10-6Z" /><path d="m16 21 1-17M6 22l10-6 10 11" /></>,
  viewer: <><path d="M5 11V5h6m10 0h6v6m0 10v6h-6m-10 0H5v-6" /><circle cx="16" cy="16" r="6" /><path d="M16 12v8m-4-4h8" /></>,
  vault: <><rect x="5" y="6" width="22" height="20" rx="3" /><circle cx="16" cy="16" r="5" /><path d="M16 11v4l3 2M8 9v14m16-14v14" /></>,
  routines: <><rect x="5" y="8" width="22" height="19" rx="2" /><path d="M5 13h22M11 5v6m10-6v6M11 18h2m5 0h2m-9 5h2m5 0h2" /></>,
  mcp: <><path d="M7 16h5m8 0h5M16 5v5m0 12v5" /><circle cx="16" cy="16" r="6" /><circle cx="16" cy="16" r="2" /><path d="M5 10 2 16l3 6m22-12 3 6-3 6" /></>,
  voice: <><rect x="12" y="4" width="8" height="16" rx="4" /><path d="M8 15v2a8 8 0 0 0 16 0v-2m-8 10v4m-5 0h10m-9-18h4m-4 4h4" /></>,
  forge: <><path d="m16 4 3 12 9 2-9 3-3 7-3-7-9-3 9-2Z" /><path d="M24 7v7m-3-3h6M8 6v7m-3-4h6" /></>,
  studio: <><path d="M6 8h14a3 3 0 0 1 3 3v6a3 3 0 0 1-3 3h-7l-5 4v-4H6a3 3 0 0 1-3-3v-6a3 3 0 0 1 3-3Z" /><path d="M26 12h1a3 3 0 0 1 3 3v5a3 3 0 0 1-3 3h-1v3l-4-3h-4" /><path d="M8 14h10M8 17h6" /></>,
  lab: <><path d="M12 4h8M14 4v8l-8 13a2 2 0 0 0 2 3h16a2 2 0 0 0 2-3l-8-13V4" /><path d="M9 20h14" /><circle cx="14" cy="24" r="1" /><circle cx="19" cy="22.5" r="1" /></>,
  syscore: <><rect x="9" y="9" width="14" height="14" rx="2" /><rect x="13" y="13" width="6" height="6" /><path d="M13 5v4m6-4v4m-6 14v4m6-4v4M5 13h4m-4 6h4m14-6h4m-4 6h4" /></>,
  work: <><rect x="5" y="6" width="22" height="21" rx="2" /><path d="M5 12h22m-14 0v15m4-10h6m-6 5h4" /></>,
  settings: <><path d="M16 4l3 4 5 1 1 5 3 2-3 4-1 4-5 1-3 3-3-3-5-1-1-4-3-4 3-3 1-4 5-1Z" /><circle cx="16" cy="16" r="5" /></>,
}

export function DeckIcon({ name }) {
  return <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {shapes[name]}
  </svg>
}

export function VoiceScope({ signals, phase }) {
  const visual = useRef(null)
  useEffect(() => {
    const canvas = visual.current
    const context = canvas.getContext('2d')
    const reduce = matchMedia('(prefers-reduced-motion: reduce)')
    let frame
    const draw = now => {
      const width = canvas.width, height = canvas.height, middle = height / 2
      const { bands = [], level = 0, phase: audioPhase, alarm } = signals.current
      const palette = alarm ? spectra.alarm : spectra[audioMode(audioPhase)]
      context.clearRect(0, 0, width, height)
      context.strokeStyle = '#0a5688'
      context.beginPath()
      context.moveTo(0, middle)
      context.lineTo(width, middle)
      context.stroke()
      context.shadowBlur = 5
      const tick = reduce.matches ? 0 : now * .013
      for (let index = 0; index < 70; index++) {
        const x = width * (index + .5) / 70
        const progress = index / 69
        const span = Math.sin(progress * Math.PI) ** .42
        const energy = bandLevel(bands, progress, level)
        const beat = Math.abs(Math.sin(index * 2.24 + tick) * Math.cos(index * .131 - tick * .3))
        const size = 1 + span * energy * (2 + 23 * beat)
        const color = bandPalette(palette, progress)
        context.strokeStyle = color
        context.shadowColor = color
        context.beginPath()
        context.moveTo(x, middle - size)
        context.lineTo(x, middle + size)
        context.stroke()
      }
      context.shadowBlur = 0
      frame = requestAnimationFrame(draw)
    }
    frame = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(frame)
  }, [signals])
  return <div className="visor-voice-scope">
    <DeckIcon name="voice" />
    <div><span className="visor-voice-label">{phase}</span><canvas ref={visual} width="174" height="48" aria-hidden="true" /></div>
  </div>
}
