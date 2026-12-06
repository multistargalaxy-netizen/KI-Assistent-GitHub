import React, { useState } from 'react'
import PeopleSettings from './PeopleSettings.jsx'
import VoiceSample from './VoiceSample.jsx'
import LanguagePicker, { languageName } from './Sprachen.jsx'

export const voiceLabel = (settings, language) => {
  const id = settings?.voice_choice?.[language]
  return settings?.voices?.[language]?.find(item => item.id === id)?.label?.split(' – ')[0] ?? (language === 'de' ? 'Kerstin' : 'George')
}

export function VoiceChoices({ settings, send, languages = null }) {
  const list = languages ?? settings?.languages ?? ['de', 'en']
  return <>
    {list.map(language => <label key={language} className="voice-profile">
      <span>Stimme {languageName(settings, language)}</span>
      <select value={settings?.voice_choice?.[language] ?? ''} disabled={!settings || Boolean(settings?.voice_download)}
        onChange={event => send('voice_select', { language, voice: event.target.value })}>
        {!settings?.voice_choice?.[language] && <option value="">– bitte wählen –</option>}
        {(settings?.voices?.[language] ?? []).map(item => <option key={item.id} value={item.id}>
          {item.label}{item.installed ? '' : ' (wird beim Auswählen geladen)'}</option>)}
      </select>
      <button type="button" className="text-button" disabled={!settings || !settings?.voice_choice?.[language]}
        onClick={() => send('voice_select', { language, voice: settings?.voice_choice?.[language] })}>Anhören</button>
    </label>)}
    {settings?.voice_download && <p role="status">Stimme wird geladen … (einmalig, etwa 20–110 MB)</p>}
  </>
}

export function VoiceProfile({ settings, send, label = 'Stimme' }) {
  return <label className="voice-profile">
    <span>{label}</span>
    <select value={settings?.profile ?? 'de'} disabled={!settings}
      onChange={event => send('voice_profile', { profile: event.target.value })}>
      <option value="de">Deutsch ({voiceLabel(settings, 'de')})</option>
      <option value="uk">Englisch ({voiceLabel(settings, 'en')})</option>
      <option value="clone" disabled={!settings?.clone_ready && settings?.profile !== 'clone'}>Custom Voice Clone (XTTS-v2)</option>
    </select>
  </label>
}

export default function VoiceSettings({ settings, voice, send, sample = null, onboarding = false, identity = null }) {
  const [person, setPerson] = useState('owner')
  const profile = settings?.people?.find(item => item.id === person)
  const ready = Boolean(settings)
  const progress = settings?.progress ?? 0
  const sentences = settings?.sentences ?? []
  // Zuhören stört nicht mehr: es wird für die Aufnahme kurz pausiert und danach wieder eingeschaltet.
  const busyVoice = ['speaking', 'thinking', 'processing'].includes(voice.phase)
  const canRecord = ready && !busyVoice && !settings.locked && !settings.recording && Boolean(profile)
  return <div className="voice-settings-grid">
    {!onboarding && <PeopleSettings settings={settings} send={send} person={person} setPerson={setPerson} identity={identity} />}
    <section className="panel" aria-labelledby="voice-lock-title">
      <div className="panel-caption"><h2 id="voice-lock-title">Voice-Lock</h2><span className="bracket">
        {settings?.locked ? 'AKTIV' : 'AUS'}
      </span></div>
      <div className="voice-settings-content">
        <p>Bei aktivem Voice-Lock werden nur Sprachbefehle der Hauptperson angenommen. Wenn mehrere eingelernte Personen sprechen sollen, lass Voice-Lock ausgeschaltet.</p>
        <button type="button" className="secondary voice-toggle" role="switch" aria-checked={settings?.locked ?? false}
          disabled={!ready || settings.enrolling || (!settings.enrolled && !settings.locked)}
          onClick={() => send('voice_lock', { active: !settings.locked })}>
          <span className={'led ' + (settings?.locked ? 'online' : '')} aria-hidden="true" />Voice-Lock
        </button>
        {!settings?.enrolled && !settings?.locked && <p>Voice-Lock lässt sich einschalten, sobald eine Stimm-Signatur eingelernt ist (Bereich „Stimmtraining“).</p>}
        {settings?.locked && <p>Deaktiviere Voice-Lock, um eine Stimm-Signatur neu einzulernen.</p>}
      </div>
    </section>
    <section className="panel" aria-labelledby="voice-training-title">
      <div className="panel-caption"><h2 id="voice-training-title">Stimmtraining</h2><span className="bracket">
        {profile?.enrolled ? 'EINGELERNT' : `${progress} / ${sentences.length || 3}`}
      </span></div>
      <div className="voice-settings-content">
        <p>Damit der Assistent Personen an der Stimme erkennt, liest jede Person drei kurze Sätze vor.
          Person oben unter „Name, Personen &amp; Anrede“ auswählen, dann Satz für Satz aufnehmen. Das Zuhören wird dafür kurz pausiert.</p>
        <p>Person: <strong>{profile?.name || 'Hauptperson'}</strong></p>
        <strong role="status">{profile?.enrolled ? (profile.name || 'Hauptperson') + ' · Stimm-Signatur gespeichert' : ready ? 'Noch keine Stimm-Signatur für diese Person' : 'Backend getrennt'}</strong>
        {ready && <ol className="voice-sentences">
          {sentences.map((sentence, index) => <li key={sentence} aria-current={index === progress ? 'step' : undefined}>
            <span className={index < progress ? 'complete' : ''}>{sentence}</span>
          </li>)}
        </ol>}
        <div className="voice-buttons">
          <button type="button" className="secondary" disabled={!canRecord} onClick={() => send('voice_enroll', { person })}>
            {settings?.recording ? 'Aufnahme läuft …' : progress ? `Satz ${progress + 1} aufnehmen` : 'Satz 1 aufnehmen'}
          </button>
          {settings?.enrolling && <button type="button" className="text-button" onClick={() => send('voice_enroll_cancel', {})}>Abbrechen</button>}
        </div>
        {busyVoice && !settings?.recording && <p>Einen Moment – der Assistent spricht oder denkt gerade.</p>}
        {settings?.error && <p className="voice-settings-error" role="alert">{settings.error}</p>}
      </div>
    </section>
    <section className="panel" aria-labelledby="active-conversation-title">
      <div className="panel-caption"><h2 id="active-conversation-title">Active Conversation</h2></div>
      <div className="voice-settings-content">
        <p>Nach einer Sprachantwort bleibt das Mikrofon zwölf Sekunden für eine Folgefrage offen. „Danke“ oder „Stopp“ beendet das Gespräch.</p>
        <button type="button" className="secondary voice-toggle" role="switch" aria-checked={settings?.follow ?? false}
          disabled={!ready} onClick={() => send('voice_follow', { active: !settings.follow })}>
          <span className={'led ' + (settings?.follow ? 'online' : '')} aria-hidden="true" />Folgegespräche
        </button>
        <dl className="voice-profile-detail">
          <div><dt>Wake-Words</dt><dd>Hey Jarvis · Jarvis · Computer</dd></div>
          <div><dt>XTTS-Sprachprobe</dt><dd>{settings?.clone_sample ? 'Gefunden' : 'Fehlt'} <code>{'voice_sample/jarvis.wav'}</code></dd></div>
        </dl>
      </div>
    </section>
    {!onboarding && <section className="panel" aria-label="Sprachen">
      <div className="panel-caption"><h2>Sprachen</h2><span className="bracket">{(settings?.languages ?? ['de', 'en']).join(' · ').toUpperCase()}</span></div>
      <div className="voice-settings-content"><LanguagePicker settings={settings} send={send} /></div>
    </section>}
    {!onboarding && <section className="panel" aria-label="Stimmen">
      <div className="panel-caption"><h2>Stimmen</h2><span className="bracket">{settings?.profile === 'clone' ? 'EIGENE STIMME'
        : voiceLabel(settings, settings?.profile === 'uk' ? 'en' : 'de').toUpperCase()}</span></div>
      <div className="voice-settings-content">
        <VoiceProfile settings={settings} send={send} label="Aktive Stimme" />
        <VoiceChoices settings={settings} send={send} />
        <p>Deutsch und weitere Sprachen sprechen mit Piper, Englisch mit Kokoro – das läuft schnell auf dem Prozessor. Die eigene Stimme (unten) klingt wie Sie, braucht aber die Grafikkarte.</p>
        <VoiceSample settings={settings} live={sample} send={send} />
      </div>
    </section>}
  </div>
}
