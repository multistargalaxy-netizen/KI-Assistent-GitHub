import React, { useEffect, useRef } from 'react'

const phases = {
  idle: 'Mikrofon aus',
  loading: 'Audio wird vorbereitet',
  listening: 'Wartet auf den Namen des Assistenten oder „Computer“',
  cue: 'Wake-Word erkannt',
  conversation: 'Folgefrage möglich · 12 Sekunden Stille bis zum Ende',
  recording: 'Nimmt Sprache auf',
  verifying: 'Prüft die Stimm-Signatur',
  transcribing: 'Sprache wird in Text umgewandelt',
  thinking: 'Sprachbefehl wird verarbeitet',
  speaking: 'Der Assistent spricht',
}

export default function VoiceControls({ voice, speaker, connected, ready, busy, approval, send, sleep = false }) {
  const held = useRef(null)
  const canTalk = connected && ready && !approval && !busy && ['idle', 'listening', 'loading', 'conversation', 'speaking'].includes(voice.phase)
  const canTalkRef = useRef(false)
  canTalkRef.current = canTalk

  function start(source) {
    if (held.current === null && canTalkRef.current && send('voice_ptt', true)) held.current = source
  }

  function release(source) {
    if (held.current === null || (source && held.current !== source)) return
    held.current = null
    send('voice_ptt', false)
  }

  useEffect(() => {
    function keydown(event) {
      if (event.code !== 'Space' || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
      const target = event.target
      if (target instanceof Element) {
        if (target.closest('input, textarea, select, [contenteditable], [role="textbox"]')) return
        if (target.closest('button:not([data-ptt]), a, dialog')) return
      }
      if (held.current !== 'keyboard' && !canTalkRef.current) return
      event.preventDefault()
      if (!event.repeat) start('keyboard')
    }
    function keyup(event) {
      if (event.code === 'Space' && held.current === 'keyboard') {
        event.preventDefault()
        release('keyboard')
      }
    }
    const blur = () => release()
    const hide = () => { if (document.hidden) release() }
    window.addEventListener('keydown', keydown)
    window.addEventListener('keyup', keyup)
    window.addEventListener('blur', blur)
    document.addEventListener('visibilitychange', hide)
    return () => {
      window.removeEventListener('keydown', keydown)
      window.removeEventListener('keyup', keyup)
      window.removeEventListener('blur', blur)
      document.removeEventListener('visibilitychange', hide)
      release()
    }
  }, [send])

  useEffect(() => {
    if (!connected) held.current = null
  }, [connected])

  const blocked = !canTalk && !voice.ptt
  return (
    <div className="voice-panel" aria-label="Sprachsteuerung">
      <div className="voice-buttons">
        <button type="button" className="secondary voice-toggle" role="switch" aria-checked={voice.always}
          title="Always-Listening: Auf den Namen des Assistenten oder „Computer“ warten"
          disabled={!connected || (!ready && !voice.always)} onClick={() => send('voice_always', !voice.always)}>
          <span className={'led ' + (voice.always ? 'online' : '')} aria-hidden="true" />
          Always-Listening
        </button>
        <button type="button" data-ptt="" className="secondary voice-toggle" aria-pressed={voice.ptt} aria-keyshortcuts="Space"
          title="Zum Sprechen gedrückt halten. Funktioniert auch mit der Leertaste im HUD."
          disabled={blocked}
          onPointerDown={event => {
            if (event.button !== 0 || !canTalkRef.current) return
            event.currentTarget.setPointerCapture(event.pointerId)
            start('pointer')
          }}
          onPointerUp={() => release('pointer')} onPointerCancel={() => release('pointer')}
          onLostPointerCapture={() => release('pointer')}
          onClick={event => {
            if (event.detail === 0 && !held.current) {
              // Assistive technology may activate a button without pointer or Space events.
              if (voice.ptt) send('voice_ptt', false)
              else send('voice_ptt', true)
            }
          }}>
          Push-to-Talk <kbd>Leertaste</kbd>
        </button>
        <button type="button" className="secondary voice-toggle" aria-pressed={voice.muted} disabled={!connected}
          title={voice.muted ? 'Sprachausgabe wieder einschalten' : 'Sprachausgabe sofort stoppen und stummschalten'}
          onClick={() => send('voice_mute', !voice.muted)}>
          {voice.muted ? 'Ton an' : 'Stop / Mute'}
        </button>
        <button type="button" className={'secondary voice-toggle voice-sleep' + (sleep ? ' active' : '')} role="switch" aria-checked={sleep}
          disabled={!connected}
          title={sleep ? 'Schlafmodus beenden – Der Assistent spricht wieder und erzählt, was in der Nacht war'
            : 'Schlafmodus: Der Assistent bleibt komplett stumm und arbeitet im Hintergrund weiter („Gute Nacht“ / „Guten Morgen“)'}
          onClick={() => send('sleep_set', !sleep)}>
          <span aria-hidden="true">☾</span>{sleep ? ' Schlaf' : ''}<span className="sr-only">Schlafmodus</span>
        </button>
      </div>
      <p className="voice-status" role="status">{connected ? (voice.paused ? 'Ansage pausiert' : phases[voice.phase]) : 'Sprachsteuerung offline'}
        {voice.muted && ' · Stumm'}{sleep && ' · Schlafmodus – still, arbeitet im Hintergrund'}{connected && speaker !== undefined && (' · Letzte Stimme: ' + (speaker || 'Unbekannt'))}</p>
    </div>
  )
}
