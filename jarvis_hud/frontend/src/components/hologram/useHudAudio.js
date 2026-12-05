import { useCallback, useEffect, useRef, useState } from 'react'

// Frequency, final frequency, duration and amplitude for each short oscillator tone.
const TONES = {
  boot: [[62, 115, .34, .037], [118, 172, .29, .021, .16], [384, 333, .14, .013, .36]],
  click: [[186, 98, .075, .021], [820, 560, .039, .01, .008]],
  scan: [[218, 350, .21, .023], [705, 462, .19, .013, .10]],
  approval: [[296, 268, .17, .031], [410, 377, .23, .019, .19]],
  drift: [[130, 102, .10, .009]],
}

// Short, filtered bursts evoke air movement and physical switches.
const TEXTURES = {
  boot: [510, .36, .033], hover: [2400, .029, .012], click: [1860, .046, .044],
  scan: [990, .27, .034], approval: [1520, .13, .015], drift: [530, .10, .015],
}

function makeNoise(context) {
  const buffer = context.createBuffer(1, Math.ceil(context.sampleRate * .4), context.sampleRate)
  const samples = buffer.getChannelData(0)
  for (let i = 0; i < samples.length; i++) samples[i] = Math.random() * 2 - 1
  return buffer
}

function texture(context, state, [frequency, duration, volume]) {
  const start = context.currentTime
  const noise = context.createBufferSource()
  const filter = context.createBiquadFilter()
  const gain = context.createGain()
  noise.buffer = state.noise ??= makeNoise(context)
  filter.type = 'bandpass'
  filter.frequency.setValueAtTime(frequency, start)
  filter.frequency.exponentialRampToValueAtTime(frequency * .45, start + duration)
  filter.Q.value = 1.65
  gain.gain.setValueAtTime(.0001, start)
  gain.gain.exponentialRampToValueAtTime(volume, start + Math.min(.022, duration / 4))
  gain.gain.exponentialRampToValueAtTime(.0001, start + duration)
  noise.connect(filter).connect(gain).connect(state.master)
  noise.start(start)
  noise.stop(start + duration)
}

export default function useHudAudio() {
  const [enabled, setEnabled] = useState(() => {
    try { return localStorage.getItem('jarvis-hud-audio') !== 'off' } catch { return true }
  })
  const audio = useRef({ context: null, enabled, boot: true, lastHover: 0 })

  const sound = useCallback((name, unlock = false) => {
    const state = audio.current
    if (!state.enabled) return
    const Context = window.AudioContext || window.webkitAudioContext
    if (!Context) return
    if (!state.context && unlock) {
      try {
        state.context = new Context()
        state.master = state.context.createGain()
        state.master.connect(state.context.destination)
      } catch {
        return
      }
    }
    const context = state.context
    if (!context) return
    function play(cue) {
      if (TEXTURES[cue]) texture(context, state, TEXTURES[cue])
      for (const [from, to, duration, volume, delay = 0] of TONES[cue] ?? []) {
        const start = context.currentTime + delay
        const oscillator = context.createOscillator()
        const gain = context.createGain()
        oscillator.frequency.setValueAtTime(from, start)
        oscillator.frequency.exponentialRampToValueAtTime(to, start + duration)
        gain.gain.setValueAtTime(.0001, start)
        gain.gain.exponentialRampToValueAtTime(volume, start + Math.min(.012, duration / 3))
        gain.gain.exponentialRampToValueAtTime(.0001, start + duration)
        oscillator.connect(gain)
        gain.connect(state.master)
        oscillator.start(start)
        oscillator.stop(start + duration)
      }
    }
    function start() {
      if (!state.enabled || state.context !== context) return
      if (state.boot) { state.boot = false; play('boot') }
      if (name === 'hover' || name === 'drift') {
        const now = performance.now()
        if (now - state.lastHover < 115) return
        state.lastHover = now
      }
      if (name !== 'boot') play(name)
    }
    if (context.state === 'running') start()
    else if (unlock) void context.resume().then(start, () => {})
  }, [])

  useEffect(() => {
    const buttonFor = event => event.target.closest?.('button:not(:disabled), select:not(:disabled), label[for]')
    function click(event) {
      if (event.target.closest?.('[data-hud-audio]')) return
      sound(buttonFor(event) ? 'click' : 'boot', true)
    }
    function hover(event) {
      const target = buttonFor(event)
      if (target && !target.contains(event.relatedTarget)) sound('hover')
    }
    const keyboard = () => sound('boot', true)
    document.addEventListener('click', click, true)
    document.addEventListener('pointerover', hover, true)
    document.addEventListener('keydown', keyboard, true)
    return () => {
      document.removeEventListener('click', click, true)
      document.removeEventListener('pointerover', hover, true)
      document.removeEventListener('keydown', keyboard, true)
      const context = audio.current.context
      audio.current.context = null
      audio.current.noise = null
      if (context) void context.close()
    }
  }, [sound])

  function toggle() {
    const state = audio.current
    state.enabled = !state.enabled
    setEnabled(state.enabled)
    try { localStorage.setItem('jarvis-hud-audio', state.enabled ? 'on' : 'off') } catch {}
    if (state.master) state.master.gain.setValueAtTime(state.enabled ? 1 : 0, state.context.currentTime)
    if (state.enabled) sound('click', true)
  }
  return { enabled, toggle, sound }
}
