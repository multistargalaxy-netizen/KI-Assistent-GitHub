import React, { useEffect, useRef, useState } from 'react'
import KernOrb from './KernOrb.jsx'
import Widgets from './Widgets.jsx'
import Symbol from './Symbole.jsx'
import './zentrale.css'

// Solaris · Zentrale – die Startseite: Kopfleiste oben, Schiene links, Widgets, lebendiger Kern in der Mitte, Chat rechts.
// Alle Daten und Befehle kommen unverändert aus der bestehenden Solaris-App (main.jsx).

// Schiene: Ziel = Eintrag im bestehenden Solaris-Menü (tab, section)
const SCHIENE = [
  ['verlauf', 'Gespräche', { tab: 'studio', section: 'chats' }],
  ['gehirn', 'Gehirn', { tab: 'memory' }],
  ['agenten', 'Agenten', { tab: 'automatik', section: 'agenten' }],
  ['studio', 'Studio', { tab: 'ablaeufe' }],
  ['welt', 'Welt', { tab: 'welt' }],
  ['zuhause', 'Zuhause', { tab: 'automatik', section: 'smarthome' }],
  ['werkzeuge', 'Werkzeuge', { tab: 'werkzeuge', section: 'dateien' }],
  ['kreativ', 'Kreativ', { tab: 'lab', section: 'images' }],
]

const STIMME = { listening: 'Ich höre …', recording: 'Ich höre …', conversation: 'Ich höre …', cue: 'Ich höre …',
  verifying: 'Prüfe Stimme …', transcribing: 'Verstehe …', thinking: 'Denke nach …', speaking: 'Spreche …', loading: 'Lade …' }

export default function Zentrale({
  name, logo, auge, avatar, kernAnsicht, onKernAnsicht, akzent, schema = 'dunkel', connected, canChat, modelText, lokal,
  messages, reply, busy, approval, userLabel, draft, setDraft, submit,
  voice, level, sendVoice, metrics, facts, notHalt, schlaf, diktat, notice,
  onNavigate, onSuche, onFarbe, onKlassisch, onNotHalt, desktop, windowAction, startWindowDrag, resizeEdges, dialoge, send,
}) {
  const buehne = useRef(null)
  const verlauf = useRef(null)
  const eingabe = useRef(null)
  const [chatZu, setChatZu] = useState(false)

  useEffect(() => { send?.('memory_get', {}) }, [send, connected])
  useEffect(() => {
    if (verlauf.current) verlauf.current.scrollTop = verlauf.current.scrollHeight
  }, [messages, reply, busy])
  useEffect(() => {  // Eingabefeld wächst mit
    const feld = eingabe.current
    if (!feld) return
    feld.style.height = 'auto'
    feld.style.height = Math.min(160, feld.scrollHeight) + 'px'
    if (feld.scrollHeight > 160) feld.dataset.voll = ''
    else delete feld.dataset.voll
  }, [draft])

  const phase = voice?.phase || 'idle'
  const zustand = notHalt ? 'Not-Halt aktiv' : !connected ? 'Verbindung wird aufgebaut …'
    : STIMME[phase] || (busy ? (approval ? 'Warte auf deine Freigabe …' : 'Arbeite …') : 'Bereit')
  const hoert = ['listening', 'recording', 'conversation', 'cue'].includes(phase)
  const letzteAntwort = reply || ''
  const sichtbar = messages.slice(-40)

  const senden = event => {
    event?.preventDefault()
    if (draft.trim()) submit(draft)
  }

  return <div className="zj" data-schema={schema} style={{ '--zj-akzent': akzent || '#36d6ff' }}>
    {resizeEdges}
    {!auge && <KernOrb ziel={buehne} zustand={{ phase, level, busy }} />}

    <header className="zj-kopf zj-glas"
      onMouseDown={event => desktop && (event.target === event.currentTarget || event.target.closest('.zj-luecke, .zj-marke')) && startWindowDrag?.(event)}
      onDoubleClick={event => desktop && event.target.closest('.zj-luecke, .zj-marke') && windowAction?.('maximize')}>
      <div className="zj-marke">{logo || <div className="zj-ring" aria-hidden="true" />}<span>{(name || 'Solaris').toUpperCase()}</span></div>
      <span className="zj-abzeichen" data-art={notHalt ? 'halt' : connected ? undefined : 'aus'} title="Wo arbeitet die KI?">
        {notHalt ? 'NOT-HALT' : !connected ? 'GETRENNT' : lokal ? 'LOKAL' : 'CLOUD'}</span>
      <span className="zj-zustand" aria-live="polite">{zustand} · {modelText}</span>
      {diktat && <span className="zj-hinweis" data-fehler={diktat.error || undefined} title={diktat.text || undefined}>
        {{ aufnahme: '🎙 Diktat – sprich jetzt …', erkennen: '✎ Diktat wird erkannt …', fertig: diktat.error ? '⚠ ' + diktat.text : '✓ ' + diktat.text,
          leer: diktat.text || 'Diktat: nichts aufgenommen', fehler: '⚠ ' + diktat.text }[diktat.phase] ?? ''}</span>}
      {notice && <span className="zj-hinweis" data-fehler={notice.error || undefined} role="status">{notice.text}</span>}
      <div className="zj-luecke" />
      {avatar && <div className="zj-kopf-avatar" aria-hidden="true">{avatar}</div>}
      <div className="zj-kopf-knoepfe">
        <button type="button" className="zj-farbpunkt" onClick={onFarbe} title="Grundfarbe und Aussehen ändern" aria-label="Grundfarbe ändern" />
        <button type="button" className="zj-knopf zj-leer zj-klein" onClick={onSuche} title="Alles durchsuchen (Strg+K)"><Symbol name="suche" />Suchen</button>
        <button type="button" className="zj-knopf zj-gefahr zj-klein" onClick={onNotHalt} disabled={!connected}
          title={notHalt ? 'Not-Halt aufheben' : 'Alles Automatische sofort anhalten'}>{notHalt ? 'Not-Halt aufheben' : '⛔ Not-Halt'}</button>
      </div>
      {desktop && <div className="zj-fenster">
        <button type="button" onClick={() => windowAction?.('minimize')} aria-label="Minimieren" title="Minimieren">─</button>
        <button type="button" onClick={() => windowAction?.('maximize')} aria-label="Maximieren oder wiederherstellen" title="Maximieren">□</button>
        <button type="button" className="zj-zu" onClick={() => windowAction?.('close')} aria-label="Beenden" title="Beenden">×</button>
      </div>}
    </header>

    <nav className="zj-schiene zj-glas" aria-label="Bereiche">
      <button type="button" aria-pressed={!chatZu} onClick={() => setChatZu(zu => !zu)} title="Chat ein- oder ausblenden">
        <Symbol name="chat" /><span>Chat</span></button>
      {SCHIENE.map(([symbol, titel, ziel]) => <button key={titel} type="button" onClick={() => onNavigate(ziel)} title={titel}>
        <Symbol name={symbol} /><span>{titel}</span></button>)}
      <button type="button" className="zj-unten" onClick={onKlassisch} title="Klassische Solaris-Oberfläche mit allen Bereichen">
        <Symbol name="klassisch" /><span>Klassisch</span></button>
      <button type="button" onClick={() => onNavigate({ tab: 'settings', section: 'model' })} title="Einstellungen">
        <Symbol name="einstellungen" /><span>Einstellungen</span></button>
    </nav>

    <Widgets metrics={metrics} facts={facts} modelText={modelText} voice={voice} notHalt={notHalt} schlaf={schlaf}
      onOpenMemory={() => onNavigate({ tab: 'memory' })} />

    <main ref={buehne} className="zj-buehne" data-auge={auge ? '' : undefined} aria-label="Kern">
      {auge && <div className="flight-deck zj-auge"><div className="workspace-main v1-grid">
        <section className="v1-center" data-home=""><div id="panel-hud" className="dashboard v1-stage">{auge}</div></section>
      </div></div>}
      {onKernAnsicht && <div className="zj-ansicht" role="group" aria-label="Ansicht in der Mitte">
        <button type="button" aria-pressed={kernAnsicht !== 'kern'} onClick={() => onKernAnsicht('auge')}>Solaris-Auge</button>
        <button type="button" aria-pressed={kernAnsicht === 'kern'} onClick={() => onKernAnsicht('kern')}>Kern</button>
      </div>}
      <div className="zj-untertitel" aria-hidden={!chatZu}>{chatZu ? letzteAntwort : ''}</div>
    </main>

    <section className="zj-chat zj-glas" data-zu={chatZu || undefined} aria-label="Chat">
      <div ref={verlauf} className="zj-nachrichten" role="log" aria-label="Gespräch">
        {!sichtbar.length && !reply && <div className="zj-willkommen">
          <strong>Zu deinen Diensten.</strong>Schreib oder sprich mit {name || 'Solaris'} …</div>}
        {sichtbar.map(item => <article key={item.id} className="zj-nachricht" data-rolle={item.role === 'user' ? 'user' : 'jarvis'}>
          <small>{item.role === 'user' ? userLabel : (name || 'Solaris').toUpperCase()}</small>{item.text}</article>)}
        {reply && <article className="zj-nachricht" data-rolle="jarvis" aria-live="off"><small>{(name || 'Solaris').toUpperCase()}</small>{reply}</article>}
        {busy && !reply && <p className="zj-arbeit">{approval ? 'Warte auf deine Freigabe' : 'Arbeite'}</p>}
      </div>
      <form className="zj-eingabe" onSubmit={senden}>
        <button type="button" className="zj-knopf zj-rund zj-mikro" data-phase={phase} aria-pressed={Boolean(voice?.always)}
          disabled={!connected} onClick={() => sendVoice('voice_always', !voice?.always)}
          title={voice?.always ? 'Zuhören ausschalten' : 'Zuhören einschalten (Weckwort)'} aria-label="Mikrofon">
          <Symbol name="mikro" /></button>
        <textarea ref={eingabe} rows={1} maxLength={6000} value={draft} placeholder={`Schreib oder sprich mit ${name || 'Solaris'} …`}
          aria-label="Nachricht" onChange={event => setDraft(event.target.value)}
          onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey) senden(event) }} />
        <button type="submit" className="zj-knopf" disabled={!connected || !canChat || busy || !draft.trim()}>Senden</button>
      </form>
    </section>

    <footer className="zj-fuss">
      <span>{name || 'Solaris'} · {hoert ? 'hört zu' : 'bereit'}</span>
    </footer>
    <div className="zj-dialoge">{dialoge}</div>
  </div>
}
