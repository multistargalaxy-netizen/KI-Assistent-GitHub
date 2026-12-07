import React, { useEffect, useRef, useState } from 'react'
import { Kopfmitte } from './Widgets.jsx'
import KopfForm from './KopfForm.jsx'
import Eingabe from './Eingabe.jsx'
import Symbol from './Symbole.jsx'
import './zentrale.css'

// Solaris · Zentrale – die Startseite: Kopfleiste oben (Mitte: Zeit, System, Status, Gedächtnis), Schiene links, Solaris-Auge in der Mitte, Chat rechts.
// Alle Daten und Befehle kommen unverändert aus der bestehenden Solaris-App (main.jsx).

// Schiene: Ziel = Eintrag im bestehenden Solaris-Menü (tab, section)
export const SCHIENE = [
  ['verlauf', 'Gespräche', { tab: 'studio', section: 'chats' }],
  ['gehirn', 'Gehirn', { tab: 'memory' }],
  ['agenten', 'Agenten', { tab: 'automatik', section: 'agenten' }],
  ['studio', 'Studio', { tab: 'ablaeufe' }],
  ['welt', 'Welt', { tab: 'welt' }],
  ['zuhause', 'Zuhause', { tab: 'automatik', section: 'smarthome' }],
  ['werkzeuge', 'Werkzeuge', { tab: 'werkzeuge', section: 'dateien' }],
  ['kreativ', 'Kreativ', { tab: 'lab', section: 'images' }],
  ['dreid', '3D-Ansicht', { tab: 'blueprint' }],
]

const STIMME = { listening: 'Ich höre …', recording: 'Ich höre …', conversation: 'Ich höre …', cue: 'Ich höre …',
  verifying: 'Prüfe Stimme …', transcribing: 'Verstehe …', thinking: 'Denke nach …', speaking: 'Spreche …', loading: 'Lade …' }

export default function Zentrale({
  name, logo, auge, dreiD, avatar, akzent, schema = 'dunkel', connected, canChat, modelText, lokal,
  messages, reply, busy, approval, userLabel, draft, setDraft, submit,
  voice, sendVoice, mikrofon, metrics, facts, notHalt, schlaf, diktat, notice,
  onNavigate, onSuche, onFarbe, onNotHalt, desktop, windowAction, startWindowDrag, resizeEdges, dialoge, send, kopfZusatz,
}) {
  const buehne = useRef(null)
  const kopf = useRef(null)
  const verlauf = useRef(null)
  const [chatZu, setChatZu] = useState(false)

  useEffect(() => { send?.('memory_get', {}) }, [send, connected])
  useEffect(() => {
    if (verlauf.current) verlauf.current.scrollTop = verlauf.current.scrollHeight
  }, [messages, reply, busy])

  const phase = voice?.phase || 'idle'
  const zustand = !connected ? 'Verbindung wird aufgebaut …'
    : voice?.ptt && phase === 'loading' ? 'Mikrofon wird geöffnet …'
    : STIMME[phase] || (busy ? (approval ? 'Warte auf deine Freigabe …' : 'Arbeite …') : 'Bereit')
  const hoert = ['listening', 'recording', 'conversation', 'cue'].includes(phase)
  const letzteAntwort = reply || ''
  const sichtbar = messages.slice(-40)


  return <div className="zj" data-schema={schema} style={{ '--zj-akzent': akzent || '#36d6ff' }}>
    {resizeEdges}

    <header ref={kopf} className="zj-kopf"
      onMouseDown={event => desktop && (event.target === event.currentTarget || event.target.closest('.zj-luecke, .zj-marke, .zj-kopf-form')) && startWindowDrag?.(event)}
      onDoubleClick={event => desktop && event.target.closest('.zj-luecke, .zj-marke, .zj-kopf-form') && windowAction?.('maximize')}>
      <KopfForm />
      <Kopfmitte metrics={metrics} facts={facts} modelText={modelText} voice={voice} schlaf={schlaf} avatar={avatar}
        onOpenMemory={() => onNavigate({ tab: 'memory' })} />
      <div className="zj-marke">{logo || <div className="zj-ring" aria-hidden="true" />}<span>{(name || 'Solaris').toUpperCase()}</span></div>
      <span className="zj-abzeichen" data-art={connected ? undefined : 'aus'} title="Wo arbeitet die KI?">
        {!connected ? 'GETRENNT' : lokal ? 'LOKAL' : 'CLOUD'}</span>
      <span className="zj-zustand" aria-live="polite">{zustand} · {modelText}</span>
      {diktat && <span className="zj-hinweis" data-fehler={diktat.error || undefined} title={diktat.text || undefined}>
        {{ aufnahme: '🎙 Diktat – sprich jetzt …', erkennen: '✎ Diktat wird erkannt …', fertig: diktat.error ? '⚠ ' + diktat.text : '✓ ' + diktat.text,
          leer: diktat.text || 'Diktat: nichts aufgenommen', fehler: '⚠ ' + diktat.text }[diktat.phase] ?? ''}</span>}
      {notice && <span className="zj-hinweis" data-fehler={notice.error || undefined} role="status">{notice.text}</span>}
      <div className="zj-luecke" />
      <div className="zj-kopf-knoepfe">
        {kopfZusatz}
        <button type="button" className="zj-farbpunkt" onClick={onFarbe} title="Grundfarbe und Aussehen ändern" aria-label="Grundfarbe ändern" />
        <button type="button" className="zj-knopf zj-leer zj-klein" onClick={onSuche} title="Alles durchsuchen (Strg+K)"><Symbol name="suche" />Suchen</button>
        <button type="button" className="zj-knopf zj-gefahr zj-klein" onClick={onNotHalt} disabled={!connected} aria-pressed={notHalt}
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
      {SCHIENE.map(([symbol, titel, ziel]) => <button key={titel} type="button" title={titel}
        aria-pressed={symbol === 'dreid' ? Boolean(dreiD) : undefined}
        onClick={() => onNavigate(symbol === 'dreid' && dreiD ? { tab: 'hud' } : ziel)}>
        <Symbol name={symbol} /><span>{titel}</span></button>)}
      <button type="button" className="zj-unten" onClick={() => onNavigate({ tab: 'settings', section: 'model' })} title="Einstellungen">
        <Symbol name="einstellungen" /><span>Einstellungen</span></button>
    </nav>


    <main ref={buehne} className="zj-buehne" data-auge={!dreiD && auge ? '' : undefined} data-dreid={dreiD ? '' : undefined} aria-label={dreiD ? '3D-Ansicht' : 'Solaris-Auge'}>
      {dreiD && <div className="flight-deck zj-auge zj-dreid"><div className="workspace-main v1-grid">
        <section className="v1-center"><div className="dashboard v1-stage">{dreiD}</div></section>
      </div></div>}
      {!dreiD && auge && <div className="flight-deck zj-auge"><div className="workspace-main v1-grid">
        <section className="v1-center" data-home=""><div id="panel-hud" className="dashboard v1-stage">{auge}</div></section>
      </div></div>}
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
    </section>

    <Eingabe name={name} connected={connected} canChat={canChat} busy={busy} approval={approval} draft={draft} setDraft={setDraft}
      submit={submit} voice={voice} sendVoice={sendVoice} mikrofon={mikrofon} />

    <footer className="zj-fuss">
      <span>{name || 'Solaris'} · {hoert ? 'hört zu' : 'bereit'}</span>
    </footer>
    <div className="zj-dialoge">{dialoge}</div>
  </div>
}
