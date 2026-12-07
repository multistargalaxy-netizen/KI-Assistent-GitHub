import React, { useEffect, useState } from 'react'

const STEPS = [['planning', 'Planen'], ['writing', 'Code schreiben'], ['testing', 'Prüfen'], ['approval', 'Deine Freigabe'], ['ready', 'Fertig']]
const ORDER = { planning: 0, writing: 1, testing: 2, repairing: 2, approval: 3, ready: 4 }
const STATUS = {
  planning: 'Der Baumeister plant …', writing: 'Code wird geschrieben …', testing: 'Code wird geprüft …', repairing: 'Fehler wird korrigiert …',
  approval: 'Warte auf deine Freigabe', ready: 'Fertig', failed: 'Fehlgeschlagen', cancelled: 'Abgebrochen', undone: 'Rückgängig gemacht',
}
const RUNNING = ['planning', 'writing', 'testing', 'repairing', 'approval']
const KINDS = [['auto', 'Automatisch erkennen'], ['ability', 'Neue Fähigkeit für den Assistenten'], ['website', 'Eigenes Projekt: Website'], ['python', 'Eigenes Projekt: Python-Programm']]

function Progress({ phase }) {
  const current = ORDER[phase] ?? -1
  const failed = ['failed', 'cancelled'].includes(phase)
  return <ol className="forge-steps" aria-label="Fortschritt">
    {STEPS.map(([id, label], index) => <li key={id} data-state={failed && index === Math.max(current, 0) ? 'failed'
      : index < current || phase === 'ready' ? 'done' : index === current ? 'active' : 'open'}>
      <i aria-hidden="true" />{label}</li>)}
  </ol>
}

export function BuilderCard({ name, state, connected, send, active, onUse }) {
  const [confirm, setConfirm] = useState(false)
  useEffect(() => {
    if (!confirm) return
    const timeout = setTimeout(() => setConfirm(false), 4000)
    return () => clearTimeout(timeout)
  }, [confirm])
  const info = state?.[name]
  const installing = state?.busy === name
  const waiting = state?.waiting === name && !info?.logged_in
  const title = name === 'claude' ? 'Claude Code' : 'Codex'
  return <div className="forge-builder" data-ready={info?.logged_in || undefined}>
    <strong>{title}</strong>
    <span>{!info ? 'Status wird geprüft …' : installing ? 'Wird installiert …' : waiting ? 'Warte auf deine Anmeldung im Browser …'
      : info.logged_in ? 'Angemeldet und fest eingetragen' : info.installed ? 'Installiert · noch nicht angemeldet' : 'Noch nicht eingerichtet'}</span>
    <div className="voice-buttons">
      {info && !info.logged_in && <button type="button" className="secondary" disabled={!connected || installing || waiting || state?.node === false}
        onClick={() => send('baumeister_setup', { name })}>{installing ? 'Installiere …' : waiting ? 'Warte …' : info.installed ? 'Anmelden' : `${title} einrichten`}</button>}
      {info?.logged_in && onUse && <button type="button" className="secondary" aria-pressed={active} onClick={onUse}>{active ? 'Aktiv' : 'Verwenden'}</button>}
      {info?.logged_in && <button type="button" className={'text-button' + (confirm ? ' danger' : '')} disabled={!connected}
        onClick={() => { if (confirm) { setConfirm(false); send('baumeister_logout', { name }) } else setConfirm(true) }}>
        {confirm ? 'Wirklich abmelden?' : 'Abmelden'}</button>}
    </div>
  </div>
}

const WISH_STATUS = { offen: 'Offen', in_arbeit: 'Wird vorbereitet …', vorbereitet: 'Vorbereitet – bereit zum Einbauen', eingebaut: 'Eingebaut', fehler: 'Vorbereitung fehlgeschlagen' }

function Wishlist({ lernen, studio, send, connected, builderReady }) {
  const [text, setText] = useState('')
  const settings = studio?.settings ?? {}
  const update = change => studio && send('studio_settings', { settings: { ...settings, ...change } })
  const wishes = lernen?.wuensche ?? []
  return <section className="panel forge-wide" aria-labelledby="forge-wish-title">
    <div className="panel-caption"><h2 id="forge-wish-title">Wunschliste</h2><span className="bracket">{wishes.filter(item => item.status !== 'eingebaut').length}</span></div>
    <div className="forge-form">
      <p className="forge-help">Was der Assistent noch nicht kann, landet hier – automatisch, wenn er etwas nicht konnte und du nicht sofort „ja“ zum Einbauen gesagt hast,
        oder per „Setz das auf die Wunschliste: …“. Im Ruhemodus kann er Wünsche mit dem Baumeister <strong>vorbereiten</strong>; eingebaut wird erst nach deinem Klick.</p>
      <div className="forge-row">
        <button type="button" className="secondary" role="switch" aria-checked={Boolean(settings.vorbauen)} disabled={!connected}
          onClick={() => update({ vorbauen: !settings.vorbauen })}>
          <span className={'led ' + (settings.vorbauen ? 'online' : '')} aria-hidden="true" />Im Ruhemodus vorbereiten</button>
        <label className="forge-kind">Höchstens pro Tag
          <select value={String(settings.vorbauen_limit ?? 2)} onChange={event => update({ vorbauen_limit: Number(event.target.value) })}>
            {[1, 2, 3, 4, 5].map(value => <option key={value} value={String(value)}>{value}</option>)}
          </select>
        </label>
      </div>
      {settings.vorbauen && !builderReady && <p className="forge-help forge-warn">Zum Vorbereiten Claude Code oder Codex als Baumeister einrichten und auswählen.</p>}
      <form className="forge-row" onSubmit={event => { event.preventDefault(); if (text.trim().length >= 6) { send('wunsch_add', { text: text.trim() }); setText('') } }}>
        <input className="forge-input" value={text} onChange={event => setText(event.target.value)} placeholder="Neuer Wunsch, z. B. „Wetter für morgen ansagen“" maxLength={600} />
        <button type="submit" className="secondary" disabled={!connected || text.trim().length < 6}>Hinzufügen</button>
      </form>
      {!wishes.length && <p className="forge-help">Die Wunschliste ist leer.</p>}
      <ul className="forge-skills">
        {wishes.map(item => <li key={item.id} data-status={item.status}>
          <div className="forge-skill-main"><strong>{item.text}</strong>
            <span>{WISH_STATUS[item.status] ?? item.status}{item.quelle === 'angeboten' ? ' · automatisch notiert' : ''}
              {item.dateien?.length ? ' · ' + item.dateien.join(', ') : ''}</span>
            {item.zusammenfassung && <span className="forge-summary">{item.zusammenfassung}</span>}
            {item.status === 'fehler' && item.hinweis && <span className="forge-summary error">{item.hinweis}</span>}
          </div>
          <div className="forge-skill-tools">
            {['offen', 'fehler'].includes(item.status) && <button type="button" className="secondary" disabled={!connected || !builderReady}
              title={builderReady ? 'Jetzt mit dem Baumeister vorbereiten (zählt gegen dein Abo-Limit)' : 'Erst Claude Code oder Codex einrichten'}
              onClick={() => send('wunsch_prepare', { id: item.id })}>Jetzt vorbereiten</button>}
            {item.status === 'vorbereitet' && <button type="button" className="secondary forge-go" disabled={!connected}
              onClick={() => send('wunsch_install', { id: item.id })}>Einbauen</button>}
            {item.status !== 'in_arbeit' && <button type="button" className="text-button" disabled={!connected}
              onClick={() => send('wunsch_drop', { id: item.id })}>{item.status === 'eingebaut' ? 'Ausblenden' : 'Verwerfen'}</button>}
          </div>
        </li>)}
      </ul>
    </div>
  </section>
}

function Lernbuch({ lernen, studio, send, connected }) {
  const [phrase, setPhrase] = useState('')
  const [meaning, setMeaning] = useState('')
  const settings = studio?.settings ?? {}
  const entries = lernen?.eintraege ?? []
  const SOURCE = { nutzer: 'von dir beigebracht', korrektur: 'aus einer Korrektur', nachfrage: 'aus einer Nachfrage' }
  return <section className="panel forge-wide" aria-labelledby="forge-learn-title">
    <div className="panel-caption"><h2 id="forge-learn-title">Lernbuch</h2><span className="bracket">{entries.length}</span></div>
    <div className="forge-form">
      <p className="forge-help">Hier merkt sich der Assistent deine eigenen Ausdrücke. Bring ihm etwas bei mit „Wenn ich sage <em>Mach’s gemütlich</em>, meine ich <em>Licht dimmen und
        ruhige Musik</em>“ – oder korrigiere ihn mit „Nein, ich meinte …“. Begriffe aus dem Lernbuch hört er auch in der Spracherkennung besser.</p>
      <button type="button" className="secondary" role="switch" aria-checked={settings.lernbuch ?? true} disabled={!connected}
        onClick={() => studio && send('studio_settings', { settings: { ...settings, lernbuch: !(settings.lernbuch ?? true) } })}>
        <span className={'led ' + ((settings.lernbuch ?? true) ? 'online' : '')} aria-hidden="true" />Aus Korrekturen und Nachfragen lernen</button>
      <form className="forge-row" onSubmit={event => {
        event.preventDefault()
        if (phrase.trim() && meaning.trim()) { send('lernen_learn', { phrase: phrase.trim(), meaning: meaning.trim() }); setPhrase(''); setMeaning('') }
      }}>
        <input className="forge-input" value={phrase} onChange={event => setPhrase(event.target.value)} placeholder="Wenn ich sage …" maxLength={200} />
        <input className="forge-input" value={meaning} onChange={event => setMeaning(event.target.value)} placeholder="… meine ich" maxLength={600} />
        <button type="submit" className="secondary" disabled={!connected || !phrase.trim() || !meaning.trim()}>Merken</button>
      </form>
      {!entries.length && <p className="forge-help">Noch nichts gelernt.</p>}
      <ul className="forge-skills">
        {entries.map(entry => <li key={entry.id}>
          <div className="forge-skill-main"><strong>„{entry.phrase}“ → {entry.bedeutung}</strong>
            <span>{SOURCE[entry.quelle] ?? entry.quelle}{entry.genutzt ? ` · ${entry.genutzt}× genutzt` : ''}</span></div>
          <div className="forge-skill-tools"><button type="button" className="text-button" disabled={!connected}
            onClick={() => send('lernen_forget', { id: entry.id })}>Vergessen</button></div>
        </li>)}
      </ul>
    </div>
  </section>
}

const FEHLER_STATUS = { offen: 'offen', in_arbeit: 'wird repariert …', behoben: 'behoben', fehlgeschlagen: 'nicht repariert' }

function Fehlerliste({ fehler, studio, send, connected }) {
  const settings = studio?.settings ?? {}
  const update = change => studio && send('studio_settings', { settings: { ...settings, ...change } })
  const items = fehler?.items ?? []
  const limit = settings.fehler_schwelle ?? fehler?.schwelle ?? 10
  const auto = settings.fehler_auto ?? true
  const open = fehler?.offen ?? 0
  const repairable = items.some(item => ['offen', 'fehlgeschlagen'].includes(item.status))
  return <section className="panel forge-wide" aria-labelledby="forge-errors-title">
    <div className="panel-caption"><h2 id="forge-errors-title">Fehler &amp; Reparaturen</h2>
      <span className="bracket">{open} / {limit}</span></div>
    <div className="forge-form">
      <p className="forge-help">Solaris II sammelt Fehler: abgestürzte eigene Befehle und Programmfehler. Ab {limit} Fehlern meldet er sich („Ich habe mehrere Fehler
        in meinem System gefunden …“) und korrigiert sie gesammelt mit dem Baumeister. Jede Reparatur wird vorher mit den Sätzen getestet, bei denen der
        Fehler auftrat, und mit Sicherung eingebaut. Sofort: „Repariere dich“. Nachfragen: „Welche Fehler hast du?“</p>
      <div className="forge-progress" aria-hidden="true"><span style={{ width: Math.min(100, open / Math.max(1, limit) * 100) + '%' }} /></div>
      <div className="forge-row">
        <button type="button" className="secondary" role="switch" aria-checked={auto} disabled={!connected}
          onClick={() => update({ fehler_auto: !auto })}>
          <span className={'led ' + (auto ? 'online' : '')} aria-hidden="true" />Selbst reparieren</button>
        <label className="forge-kind">Ab wie vielen Fehlern
          <select value={String(limit)} onChange={event => update({ fehler_schwelle: Number(event.target.value) })}>
            {[1, 3, 5, 10, 15, 20, 30].map(value => <option key={value} value={String(value)}>{value}</option>)}
          </select>
        </label>
        <button type="button" className="secondary forge-go" disabled={!connected || !repairable || fehler?.repairing}
          onClick={() => send('fehler_repair', {})}>{fehler?.repairing ? 'Repariert …' : 'Jetzt reparieren'}</button>
        {items.some(item => item.status === 'behoben') && <button type="button" className="text-button" disabled={!connected}
          onClick={() => send('fehler_clear', {})}>Behobene ausblenden</button>}
      </div>
      {!items.length && <p className="forge-help">Keine Fehler gesammelt. Alles läuft.</p>}
      <ul className="forge-skills">
        {items.map(item => <li key={item.id} data-status={item.status === 'behoben' ? 'eingebaut' : item.status === 'fehlgeschlagen' ? 'fehler' : item.status}>
          <div className="forge-skill-main">
            <strong>{item.art === 'befehl' ? 'Befehl „' + item.datei.split('/').pop().replace(/\.py$/, '') + '“' : item.datei.split('/').pop()}
              {' · '}{item.typ}{item.zeile ? ' (Zeile ' + item.zeile + ')' : ''}</strong>
            <span>{FEHLER_STATUS[item.status] ?? item.status} · {item.anzahl}× aufgetreten
              {item.saetze?.length ? ' · bei „' + item.saetze[item.saetze.length - 1] + '“' : ''}</span>
            {item.meldung && <span className="forge-summary">{item.meldung}</span>}
            {item.hinweis && <span className={'forge-summary' + (item.status === 'behoben' ? '' : ' error')}>{item.hinweis}</span>}
          </div>
          <div className="forge-skill-tools">
            {item.status !== 'in_arbeit' && <button type="button" className="text-button" disabled={!connected}
              onClick={() => send('fehler_remove', { id: item.id })}>Ignorieren</button>}
          </div>
        </li>)}
      </ul>
    </div>
  </section>
}

export default function ForgePanel({ forge, evolve, notice, desktop, connected, send, route, befehle, befehlResult, studio, baumeister, lernen, fehler }) {
  const [description, setDescription] = useState('')
  const [kind, setKind] = useState('auto')
  const [file, setFile] = useState('')
  const [showPreview, setShowPreview] = useState(true)
  const [confirm, setConfirm] = useState(null)
  const [testText, setTestText] = useState({})
  const files = Object.keys(forge.code ?? {})
  const selected = files.includes(file) ? file : files[0]
  const busy = RUNNING.includes(forge.phase) || RUNNING.includes(evolve.phase)
  const ability = route?.target === 'ability'
  const job = ability ? evolve : forge
  const steps = job.steps ?? []

  useEffect(() => { if (connected) { send('befehle_list', {}); send('baumeister_get', {}); send('lernen_get', {}); send('fehler_get', {}) } }, [connected, send])
  const builder = studio?.settings?.baumeister ?? 'lokal'
  const setBuilder = value => studio && send('studio_settings', { settings: { ...studio.settings, baumeister: value } })
  const builderReady = name => name === 'lokal' || Boolean(baumeister?.[name]?.logged_in)
  useEffect(() => {
    if (!confirm) return
    const timeout = setTimeout(() => setConfirm(null), 4000)
    return () => clearTimeout(timeout)
  }, [confirm])

  function submit(event) {
    event.preventDefault()
    const text = description.trim()
    if (text.length < 8) return
    setShowPreview(true)
    if (kind === 'auto') send('build_request', { description: text, builder })
    else if (kind === 'ability') send('evolve_request', { description: text, builder })
    else send('forge_build', { description: text, kind })
  }

  return <div className="forge-layout forge-v2">
    <section className="panel forge-wide" aria-labelledby="forge-build-title">
      <div className="panel-caption"><h2 id="forge-build-title">Was soll der Assistent bauen?</h2><span className="bracket">OLLAMA CODER</span></div>
      <form className="forge-form" onSubmit={submit}>
        <label className="sr-only" htmlFor="forge-description">Beschreibung</label>
        <textarea id="forge-description" minLength={8} maxLength={4000} value={description} required
          onChange={event => setDescription(event.target.value)}
          placeholder="Zum Beispiel: „Bau dir einen Würfel-Befehl ein“ oder „Eine Website für meine Trainingspläne“" />
        <div className="forge-row">
          <label className="forge-kind">Art
            <select value={kind} onChange={event => setKind(event.target.value)}>
              {KINDS.filter(([id]) => desktop || id !== 'ability').map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select>
          </label>
          {desktop && <label className="forge-kind">Baumeister
            <select value={builder} onChange={event => setBuilder(event.target.value)}>
              <option value="lokal">Lokal (qwen, kostenlos)</option>
              <option value="claude">Claude Code{builderReady('claude') ? '' : ' (einrichten)'}</option>
              <option value="codex">Codex{builderReady('codex') ? '' : ' (einrichten)'}</option>
            </select>
          </label>}
          <button type="submit" className="secondary forge-go" disabled={!connected || busy || description.trim().length < 8}>Bauen</button>
        </div>
        {desktop && !builderReady(builder) && <p className="forge-help forge-warn">{builder === 'claude' ? 'Claude Code' : 'Codex'} ist noch nicht eingerichtet – unten unter „Baumeister“ installieren und anmelden.</p>}
        <p className="forge-help">Der Baumeister gilt für neue Fähigkeiten des Assistenten. Eigene Projekte baut weiterhin das lokale Modell. Du kannst es auch einfach sagen: „Bau dir … ein“ für eine neue Fähigkeit oder „Bau mir eine Website …“ für ein eigenes Projekt.</p>
      </form>
    </section>

    {(route || forge.phase || evolve.phase) && <section className="panel forge-wide" aria-live="polite">
      <div className="panel-caption"><h2>{ability ? 'Neue Fähigkeit für den Assistenten' : 'Eigenes Projekt' + (route?.kind ? ' · ' + (route.kind === 'website' ? 'Website' : 'Python-Programm') : '')}</h2>
        <span className="bracket">{STATUS[job.phase] ?? 'Wartet'}{job.attempt ? ' · Versuch ' + job.attempt : ''}</span></div>
      <div className="forge-form">
        <Progress phase={job.phase} />
        {!!steps.length && <ol className="forge-plan">{steps.map((step, index) => <li key={index}>{step}</li>)}</ol>}
        {forge.error && !ability && <pre role="alert">{forge.error}</pre>}
        {notice && <p className="forge-notice" role="status">{notice}</p>}
        {!ability && forge.phase === 'ready' && <div className="voice-buttons">
          <button type="button" className="secondary" onClick={() => forge.preview ? setShowPreview(true) :
            send('forge_action', { id: forge.id, action: 'start' })}>Starten</button>
          <button type="button" className="secondary" onClick={() => send('forge_action', { id: forge.id, action: 'export' })}>Auf Desktop speichern</button>
        </div>}
        {ability && evolve.phase === 'ready' && <p className="forge-help">Fertig. Probier die neue Fähigkeit gleich aus, unten unter „Meine Fähigkeiten“ oder einfach per Sprache.</p>}
      </div>
    </section>}

    {desktop && <section className="panel forge-wide" aria-labelledby="forge-skills-title">
      <div className="panel-caption"><h2 id="forge-skills-title">Meine Fähigkeiten</h2><span className="bracket">{befehle.length}</span></div>
      <div className="forge-form">
        {notice && !(route || forge.phase || evolve.phase) && <p className="forge-notice" role="status">{notice}</p>}
        {!befehle.length && <p className="forge-help">Noch keine selbst gebauten Befehle. Sag zum Beispiel: „Bau dir einen Würfel-Befehl ein.“</p>}
        <ul className="forge-skills">
          {befehle.map(item => <li key={item.name}>
            <div className="forge-skill-main"><strong>{item.beschreibung}</strong><span>Datei: {item.name}.py</span></div>
            <div className="forge-skill-tools">
              <input aria-label={`Testsatz für ${item.name}`} placeholder="Testsatz (optional)" value={testText[item.name] ?? ''}
                onChange={event => setTestText(previous => ({ ...previous, [item.name]: event.target.value }))} />
              <button type="button" className="secondary" disabled={!connected}
                onClick={() => send('befehl_test', { name: item.name, text: testText[item.name] || item.beschreibung })}>Testen</button>
              <button type="button" className={'secondary' + (confirm === item.name ? ' danger' : '')} disabled={!connected}
                onClick={() => {
                  if (confirm === item.name) { setConfirm(null); send('befehl_delete', { name: item.name }) }
                  else setConfirm(item.name)
                }}>{confirm === item.name ? 'Wirklich entfernen?' : 'Entfernen'}</button>
            </div>
            {befehlResult?.name === item.name && <p className={'forge-result' + (befehlResult.error ? ' error' : '')} role="status">{befehlResult.text}</p>}
          </li>)}
        </ul>
        <div className="voice-buttons">
          <button type="button" className="secondary" disabled={!evolve.undo || !connected || busy}
            onClick={() => send('evolve_undo', {})}>Letzte Änderung an Solaris II rückgängig machen</button>
        </div>
      </div>
    </section>}

    {desktop && <Wishlist lernen={lernen} studio={studio} send={send} connected={connected} builderReady={builderReady(builder) && builder !== 'lokal'} />}
    <Lernbuch lernen={lernen} studio={studio} send={send} connected={connected} />
    {desktop && <Fehlerliste fehler={fehler} studio={studio} send={send} connected={connected} />}

    {desktop && <section className="panel forge-wide" aria-labelledby="forge-builders-title">
      <div className="panel-caption"><h2 id="forge-builders-title">Baumeister</h2><span className="bracket">MIT DEINEM ABO</span></div>
      <div className="forge-form">
        <p className="forge-help">Die Anmeldung gilt nur für deinen Windows-Benutzer und wandert nicht mit, wenn Solaris II weitergegeben wird.
          Claude Code und Codex bauen mit deinem bestehenden Abo – deutlich stärker als das lokale Modell. Jeder Bauauftrag zählt
          gegen das Nutzungslimit deines Abos, kostet aber nichts extra. Installiert wird portabel in den Solaris-Ordner.</p>
        {!baumeister?.node && baumeister && <p className="forge-help forge-warn">Das mitgelieferte Node.js fehlt – Installation nicht möglich.</p>}
        <div className="forge-builders">
          {['claude', 'codex'].map(name => <BuilderCard key={name} name={name} state={baumeister} connected={connected} send={send}
            active={builder === name} onUse={() => setBuilder(name)} />)}
        </div>
      </div>
    </section>}

    {!!files.length && !ability && <section className="panel forge-wide">
      <div className="panel-caption"><h2>Projektcode</h2></div>
      <div className="forge-form">
        <label>Datei<select value={selected} onChange={event => setFile(event.target.value)}>
          {files.map(path => <option key={path}>{path}</option>)}
        </select></label>
        <pre tabIndex={0}><code>{forge.code[selected]}</code></pre>
      </div>
    </section>}
    {!ability && forge.preview && showPreview && /^[a-f0-9]{32}$/.test(forge.id) && <section className="panel forge-wide">
      <div className="panel-caption"><h2>Vorschau</h2><button className="text-button" onClick={() => setShowPreview(false)}>Schließen</button></div>
      <iframe title="Projektvorschau" sandbox="allow-scripts" src={'/forge/preview/' + forge.id} />
    </section>}
  </div>
}
