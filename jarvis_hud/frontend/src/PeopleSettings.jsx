import React, { useEffect, useRef, useState } from 'react'
import { AssistantLogo } from './NameLogos.jsx'

export function PersonFields({ name, origin, setName, setOrigin, anrede, setAnrede }) {
  return <>
    <label>Dein Name
      <input value={name} onChange={event => setName(event.target.value)} maxLength={50} autoComplete="off" />
    </label>
    {setAnrede && <label>Wie soll er dich ansprechen? <small>Zum Beispiel Alex, Chef oder Herr Meier – leer heißt ohne Anrede</small>
      <input value={anrede} onChange={event => setAnrede(event.target.value)} maxLength={50} autoComplete="off"
        placeholder={name || 'ohne Anrede'} />
    </label>}
    <label>Woher kommst du? <small>Optional</small>
      <input value={origin} onChange={event => setOrigin(event.target.value)} maxLength={80} autoComplete="off" />
    </label>
  </>
}

export const openNamePicker = () => window.dispatchEvent(new Event('assistant:name-picker'))

export function AssistantName({ identity }) {
  return <div className="forge-form assistant-name">
    <p className="assistant-name-current"><AssistantLogo id={identity?.logo} name={identity?.name} color={identity?.farbe} size={28} /> Name des Assistenten: <strong>{identity?.chosen ? identity.name : 'noch nicht gewählt'}</strong>
      <small> · gilt für alle Personen, steht überall in der App und ist sein Aufweckwort</small></p>
    <div className="voice-buttons">
      <button type="button" className="secondary" onClick={openNamePicker}>Namen auswählen …</button>
    </div>
  </div>
}

export default function PeopleSettings({ settings, send, person, setPerson, identity }) {
  const profile = settings?.people?.find(item => item.id === person)
  const [name, setName] = useState('')
  const [origin, setOrigin] = useState('')
  const [anrede, setAnrede] = useState('')
  const newName = useRef('')

  useEffect(() => {
    setName(profile?.name ?? '')
    setOrigin(profile?.origin ?? '')
    setAnrede(profile?.anrede ?? '')
  }, [person, profile?.name, profile?.origin, profile?.anrede])

  useEffect(() => {
    if (!newName.current) return
    const saved = settings?.people?.find(item => item.name === newName.current)
    if (saved && !settings.error) setPerson(saved.id)
    newName.current = ''
  }, [settings, setPerson])

  return <section className="panel" aria-labelledby="people-title">
    <div className="panel-caption"><h2 id="people-title">Name, Personen &amp; Anrede</h2></div>
    {identity && <AssistantName identity={identity} />}
    <form className="voice-settings-content forge-form" onSubmit={event => {
      event.preventDefault()
      if (send('voice_person', { action: 'save', person: person || null, name, origin, anrede }) && !person) {
        newName.current = name.trim().replace(/\s+/g, ' ')
      }
    }}>
      <label>Person für Bearbeitung und Stimmtraining
        <select value={person} disabled={!settings || settings.enrolling} onChange={event => setPerson(event.target.value)}>
          {(settings?.people ?? []).map(item => <option key={item.id} value={item.id}>
            {item.name || 'Hauptperson'}{item.enrolled ? ' · Stimme eingelernt' : ''}
          </option>)}
          <option value="">Weitere Person hinzufügen</option>
        </select>
      </label>
      <PersonFields name={name} origin={origin} setName={setName} setOrigin={setOrigin} anrede={anrede} setAnrede={setAnrede} />
      <div className="voice-buttons">
        <button type="submit" className="secondary" disabled={!settings || settings.enrolling || (!person && !name.trim())}>Profil speichern</button>
        {profile && person !== 'owner' && <button type="button" className="text-button" disabled={settings.enrolling} onClick={() => {
          if (send('voice_person', { action: 'remove', person })) setPerson('owner')
        }}>Profil löschen</button>}
      </div>
      <p>Wähle die Person und nimm im Bereich Stimmtraining ihre drei Sätze auf. Er erkennt dann an der Stimme, wer spricht, und nutzt dessen Anrede.
        Beim Tippen wählt man sich oben in der Leiste aus. Was einer ihm beibringt, können alle nutzen.</p>
    </form>
  </section>
}
