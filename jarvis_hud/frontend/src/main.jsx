import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import AutonomousTask from './AutonomousTask.jsx'
import { DeckIcon, VoiceScope } from './DeckGraphics.jsx'
import BrainControls from './BrainControls.jsx'
import { BlueprintPanel, BootSequence, ReactorPanel } from './components/hologram/HologramPanels.jsx'
import useHandTracking from './components/hologram/useHandTracking.js'
import useHudAudio from './components/hologram/useHudAudio.js'
import EverydayWidgets, { NoticeOverlay } from './EverydayWidgets.jsx'
import McpExtensions from './McpExtensions.jsx'
import MemoryPanel, { SourceList } from './MemoryPanel.jsx'
import OpticalSensor, { ScanImage } from './OpticalSensor.jsx'
import ForgePanel, { BuilderCard } from './ForgePanel.jsx'
import VoiceOnboarding, { Readout, ShutdownConfirm } from './VoiceOnboarding.jsx'
import WorkspacePanel from './WorkspacePanel.jsx'
import StudioPanel, { STUDIO_SECTIONS, StudioStatus, uploadFile } from './StudioPanel.jsx'
import { UpdateFenster, UpdatePanel } from './Werkzeuge.jsx'
import { useUiSprache } from './Werkzeuge.jsx'
import { installSelectSkin } from './selectSkin.js'
import Zentrale from './zentrale/Zentrale.jsx'
import Seite from './zentrale/Seite.jsx'
import AblaufStudio from './zentrale/AblaufStudio.jsx'
import Welt from './zentrale/Welt.jsx'

installSelectSkin()
import VoiceControls from './VoiceControls.jsx'
import AudioRoute, { AudioSettings } from './AudioRoute.jsx'
import './audio-route.css'
import VoiceSettings, { VoiceProfile } from './VoiceSettings.jsx'
import { openNamePicker } from './PeopleSettings.jsx'
import { AssistantLogo, LOGOS, LOGO_COLORS, generatedLogos } from './NameLogos.jsx'
import { applyTheme, backgroundUrl, thumbnailUrl, toHex, BACKGROUND_LIST } from './theme.js'
import jarvisMark from './jarvis-mark.png'
import './styles.css'
import './desktop-shell.css'
import './cockpit.css'
import './flight-deck.css'
import './visor-skin.css'
import './module-layout.css'
import './layout-shell.css'
import { SPEECH_COLORS, audioMode, restingVoiceColors } from './voiceSpectrum.js'
import AssistantAvatar, { avatarPreferences } from './AssistantAvatar.jsx'
import { AvatarDialog, AvatarSettings, avatarImage } from './AvatarSettings.jsx'
import './assistant-avatar.css'
import ReactorDesignPicker, { ReactorDesignChoices } from './components/hologram/ReactorDesignPicker.jsx'
import { REACTOR_ALARM_COLORS, REACTOR_STORAGE_KEY, reactorColors, reactorDesignId } from './components/hologram/reactorDesigns.js'

const STORAGE = 'jarvis-hud-history-v1'
const VOICE_IDLE = { phase: 'idle', always: false, muted: false, ptt: false, paused: false }
const DESKTOP = new URLSearchParams(location.search).get('desktop') === '1'
// Eigener Name des Assistenten: wird in der ganzen Oberfläche statt „JARVIS“ eingesetzt.
const NAME_PATTERN = /(?<![\w\\/])(?:J\.A\.R\.V\.I\.S\.?|JARVIS|Jarvis)(?![\w\\/]|\.(?:py|bat|exe|md)\b|\s+Notfall)/g
const NAME_ATTRIBUTES = ['title', 'placeholder', 'aria-label', 'alt']
const isDefaultName = name => !name || /^(?:jarvis|j\.a\.r\.v\.i\.s\.?)$/i.test(name)

function useBranding(name) {
  const applied = useRef(null)
  useEffect(() => {
    if (name === null) return  // erst arbeiten, wenn der echte Name vom Backend da ist
    // Anderer Name als bisher eingesetzt: Oberfläche neu laden, damit keine alten Namen stehen bleiben.
    if (applied.current !== null && applied.current !== name) {
      location.reload()
      return
    }
    applied.current = name
    if (isDefaultName(name)) {
      document.title = 'J.A.R.V.I.S.'
      return
    }
    document.title = name
    // Großschreibung nur, wo der ganze Text groß ist (Überschriften); im Satz der Name wie eingegeben.
    const swap = text => text.replace(NAME_PATTERN, () => text === text.toUpperCase() ? name.toUpperCase() : name)
      // „Sir“ gibt es nicht mehr – auch nicht in fest eingebauten Texten.
      .replace(/(^|[.!?„"]\s*)Sir,\s+(\p{L})/gu, (match, before, letter) => before + letter.toUpperCase())
      .replace(/,?\s+Sir\b(?=\s*[.!?,:]|$)/g, '')
    const keep = node => node?.closest?.('[data-keep-name], script, style, textarea, input')
    const fixText = node => {
      if (node.nodeValue && (NAME_PATTERN.test(node.nodeValue) || /\bSir\b/.test(node.nodeValue)) && !keep(node.parentElement)) {
        NAME_PATTERN.lastIndex = 0
        const next = swap(node.nodeValue)
        if (next !== node.nodeValue) node.nodeValue = next
      }
      NAME_PATTERN.lastIndex = 0
    }
    const fixElement = element => {
      if (keep(element) && element.tagName !== 'INPUT') return
      for (const attribute of NAME_ATTRIBUTES) {
        const value = element.getAttribute?.(attribute)
        if (value && (value.search(NAME_PATTERN) >= 0 || /\bSir\b/.test(value))) {
          const next = swap(value)
          if (next !== value) element.setAttribute(attribute, next)
        }
      }
    }
    const fixTree = root => {
      if (root.nodeType === Node.TEXT_NODE) return fixText(root)
      if (root.nodeType !== Node.ELEMENT_NODE) return
      fixElement(root)
      root.querySelectorAll('[title], [placeholder], [aria-label], [alt]').forEach(fixElement)
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
      while (walker.nextNode()) fixText(walker.currentNode)
    }
    fixTree(document.body)
    const observer = new MutationObserver(changes => {
      for (const change of changes) {
        if (change.type === 'characterData') fixText(change.target)
        else if (change.type === 'attributes') fixElement(change.target)
        else change.addedNodes.forEach(fixTree)
      }
    })
    observer.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: NAME_ATTRIBUTES })
    return () => observer.disconnect()
  }, [name])
}

// Designfarbe: gewählte Farbe, sonst die eigene Farbe des Logos; das Auge behält das Original-Blau.
function themeColorOf(logo, farbe) {
  if (farbe) return farbe
  if (typeof logo === 'string' && logo.startsWith('gen:')) return `hsl(${Number(logo.split(':')[2]) || 0} 85% 66%)`
  return logo && logo !== 'auge' ? LOGOS[logo]?.color ?? null : null
}

function identityFrom(event, previous = {}) {
  return {
    name: event.name || 'Assistent',
    person: event.person || previous.person || 'owner',
    chosen: event.chosen !== false,
    logo: event.logo || 'auge',
    farbe: event.farbe ?? null,
    akzentfarbe: toHex(event.akzentfarbe),
    hintergrund: event.hintergrund || 'stadt',
    ...avatarPreferences(event),
    avatar_bild: event.avatar_bild,
    suggestions: event.suggestions ?? previous.suggestions ?? [],
  }
}

function startupIdentity() {
  const serialized = document.getElementById('root')?.dataset.startupIdentity
  if (serialized) {
    try {
      return { ...identityFrom(JSON.parse(serialized)), hasAppearance: true, loaded: false }
    } catch { /* Die Ersteinrichtung erhält die Identität über den WebSocket. */ }
  }
  return { ...identityFrom({}), hasAppearance: false, loaded: false }
}

// Kleine Vorschau der App im gewählten Design: Hintergrund, Titelleiste mit Logo, Auge und eine Beispiel-Antwort.
function DesignPreview({ name, logo, background, person, identity, palette }) {
  const [, accent, highlight] = palette
  const avatar = avatarPreferences(identity)
  const image = backgroundUrl(background)
  const title = name ? name.toUpperCase().split('').join('.') + '.' : 'NAME'
  return <div className={'design-preview' + (image ? '' : ' city')} style={{ '--preview-accent': accent, ...(image ? { backgroundImage: image } : {}) }}
    aria-label="Vorschau des Designs">
    <div className="design-preview-bar"><AssistantLogo id={logo} name={name} color={accent} size={18} /><strong>{title}</strong><i /></div>
    <div className="design-preview-rail">{[0, 1, 2, 3, 4].map(index => <i key={index} className={index === 0 ? 'on' : ''} />)}</div>
    {avatar.avatar_groesse !== 'aus' && <div className="design-preview-eye" aria-hidden="true">
      <AssistantAvatar design={avatar.avatar} color={accent} highlight={highlight} motion={avatar.avatar_bewegung}
        image={avatarImage(identity)} placement="preview" />
    </div>}
    <div className="design-preview-chat">
      <small>{(name || 'Assistent').toUpperCase()}</small>
      <p>Zu Ihren Diensten{person ? ', ' + person : ''}. Was darf ich für Sie erledigen?</p>
    </div>
    <span className="design-preview-tag">Vorschau</span>
  </div>
}

function NamePicker({ identity, send, first, onClose, onPreview, reactorDesign, onSaveReactor, person }) {
  const dialog = useRef(null)
  const [pick, setPick] = useState(identity.chosen ? identity.name : '')
  const [own, setOwn] = useState('')
  const [appearanceStep, setAppearanceStep] = useState(false)
  const [pickedReactor, setPickedReactor] = useState(reactorDesign)
  const nameStep = useRef(null)
  const [ownLogo, setOwnLogo] = useState('')
  const [color, setColor] = useState(identity.chosen ? identity.farbe ?? null : null)
  const [background, setBackground] = useState(identity.chosen ? identity.hintergrund ?? 'stadt' : 'stadt')
  const [backgroundTouched, setBackgroundTouched] = useState(identity.chosen)
  // Designfarbe (wie unter Einstellungen › Oberfläche & Module) schon bei der Einrichtung wählbar.
  const [akzent, setAkzent] = useState(identity.akzentfarbe ?? null)
  const suggestion = (identity.suggestions ?? []).find(item => item.name === pick)
  // Beim Anklicken eines Namens den passenden Hintergrund vorschlagen (solange nicht selbst gewählt).
  useEffect(() => {
    if (!backgroundTouched && !own.trim() && suggestion?.hintergrund) setBackground(suggestion.hintergrund)
  }, [pick])
  const previewLogo = own.trim() ? ownLogo : suggestion?.logo ?? identity.logo
  // Eigener Name: die Farbe beim Tippen festhalten, damit sie nicht mit jedem Buchstaben wechselt.
  // Sie gilt, bis man selbst eine Farbe wählt.
  const ownColor = useRef(null)
  if (!own.trim()) ownColor.current = null
  else if (ownColor.current === null) ownColor.current = themeColorOf(suggestion?.logo ?? identity.logo, identity.chosen ? identity.farbe : null) || '#39c6f0'
  const shownColor = color ?? (own.trim() ? ownColor.current : null)
  const identityColor = toHex(themeColorOf(previewLogo, shownColor))
  const palette = reactorColors(pickedReactor, identityColor, akzent)
  useEffect(() => {
    if (pick || own.trim()) onPreview({ reactor: pickedReactor, color: identityColor, background })
    else onPreview(null)
  }, [pickedReactor, identityColor, background, pick, own, onPreview])
  useEffect(() => () => onPreview(null), [onPreview])
  // Neuer eigener Name: automatisch den ersten selbst entworfenen Vorschlag vorwählen.
  useEffect(() => {
    if (own.trim() && (!ownLogo || ownLogo.startsWith('gen:'))) setOwnLogo(generatedLogos(own.trim())[0].id)
  }, [own])
  const value = own.trim() || pick
  useEffect(() => {
    const element = dialog.current
    if (element && !element.open) element.showModal()
    return () => element?.open && element.close()
  }, [])
  function saveIdentity(avatar) {
    const logo = own.trim() ? ownLogo : suggestion?.logo
    const sent = send('identity_set', { name: value, logo, farbe: own.trim() ? shownColor : color, hintergrund: background, akzentfarbe: akzent, ...avatar })
    if (sent) {
      if (first) onSaveReactor(pickedReactor)
      onClose()
    }
    return sent
  }
  return <dialog ref={dialog} className="panel name-picker" aria-labelledby="name-picker-title" data-keep-name=""
    onCancel={event => { event.preventDefault(); if (!first) onClose() }}>
    <div className="panel-caption"><h2 id="name-picker-title">{appearanceStep ? 'Aussehen' : first ? 'Wie soll Ihr Assistent heißen?' : 'Name des Assistenten'}</h2>
      <span className="bracket">für alle Personen</span></div>
    <div hidden={appearanceStep}>
    <div className="forge-form">
      <DesignPreview name={value} logo={previewLogo || 'auge'} background={background} person={person}
        identity={identity} palette={palette} />
      <p className="forge-help">Wählen Sie einen Namen oder geben Sie einen eigenen ein. Er steht danach überall in der App, und auf diesen Namen
        hört er beim Sprechen. Mit „Anhören“ stellt er sich vor. Ändern geht jederzeit unter Einstellungen.</p>
      <div className="name-cards">
        {(identity.suggestions ?? []).map(item => <div key={item.name} className={'name-card' + (!own.trim() && pick === item.name ? ' active' : '')}>
          <button type="button" className="name-card-main" aria-pressed={!own.trim() && pick === item.name}
            onClick={() => { setPick(item.name); setOwn('') }}>
            <AssistantLogo id={item.logo} size={52} color={color} />
            <strong>{item.name}</strong><span>{item.text}</span>
          </button>
          <button type="button" className="text-button" onClick={() => send('identity_preview', { name: item.name })}>Anhören</button>
        </div>)}
      </div>
      <label>Oder ein eigener Name <small>2 bis 24 Buchstaben, am besten 2–3 Silben und kein Alltagswort</small>
        <input value={own} onChange={event => setOwn(event.target.value)} maxLength={24} autoComplete="off" placeholder="Eigener Name" />
      </label>
      {own.trim() && <div className="name-logo-row" role="radiogroup" aria-label="Logo für den eigenen Namen">
        <span>Für „{own.trim()}“ entworfen:</span>
        {generatedLogos(own.trim()).map(item => <button key={item.id} type="button" role="radio" aria-checked={ownLogo === item.id}
          className={'name-logo-choice' + (ownLogo === item.id ? ' active' : '')} title={item.label} onClick={() => setOwnLogo(item.id)}>
          <AssistantLogo id={item.id} name={own.trim()} size={46} color={shownColor} />
        </button>)}
        <span className="name-logo-or">oder</span>
        {Object.entries(LOGOS).map(([id, item]) => <button key={id} type="button" role="radio" aria-checked={ownLogo === id}
          className={'name-logo-choice' + (ownLogo === id ? ' active' : '')} title={item.label} onClick={() => setOwnLogo(id)}>
          <AssistantLogo id={id} size={34} color={color} />
        </button>)}
      </div>}
      <div className="name-logo-row" role="radiogroup" aria-label="Farbe für Logo und Design">
        <span>Farbe (Logo und Design):</span>
        {LOGO_COLORS.map(item => <button key={item.label} type="button" role="radio" aria-checked={color === item.id} title={item.label}
          className={'name-color' + (color === item.id ? ' active' : '')} onClick={() => setColor(item.id)}
          style={{ background: item.id || 'conic-gradient(#d9934a, #3fd6c4, #8fd6ff, #f4b63f, #b8a1ff, #d9934a)' }}>
          <span className="sr-only">{item.label}</span>
        </button>)}
        <small>{LOGO_COLORS.find(item => item.id === color)?.label}</small>
      </div>
      <div className="name-backgrounds" role="radiogroup" aria-label="Hintergrund">
        <span>Hintergrund:</span>
        <div className="name-background-list">
          {BACKGROUND_LIST.map(item => <button key={item.id} type="button" role="radio" aria-checked={background === item.id}
            className={'name-background' + (background === item.id ? ' active' : '') + (item.id === 'stadt' ? ' city' : '')}
            style={thumbnailUrl(item.id) ? { backgroundImage: thumbnailUrl(item.id) } : undefined}
            onClick={() => { setBackground(item.id); setBackgroundTouched(true) }}>
            <span>{item.label}</span>
          </button>)}
        </div>
      </div>
      <div className="voice-buttons">
        <button ref={nameStep} type="button" className="secondary forge-go" disabled={!value}
          onClick={() => first ? setAppearanceStep(true) : saveIdentity()}>
          {first ? 'Weiter zum Aussehen' : value ? '„' + value + '“ übernehmen' : 'Namen wählen'}
        </button>
        {own.trim().length > 1 && <button type="button" className="text-button" onClick={() => send('identity_preview', { name: own.trim() })}>Anhören</button>}
        {!first && <button type="button" className="text-button" onClick={onClose}>Abbrechen</button>}
      </div>
    </div>
    </div>
    {first && <AvatarSettings active={appearanceStep} identity={identity} palette={palette}
      hologramChoices={<>
        <ReactorDesignChoices value={pickedReactor} onChange={setPickedReactor} color={identityColor} customColor={akzent} />
        <AppearanceColor selected={akzent} color={toHex(akzent) || identityColor} onSelect={setAkzent} />
      </>}
      onSave={saveIdentity} backLabel="Zurück" onBack={() => {
        setAppearanceStep(false)
        requestAnimationFrame(() => nameStep.current?.focus())
      }} />}
  </dialog>
}

// Hat die Farbe genug Sättigung, um als Grundfarbe zu wirken? (Silber/Weiß aus manchen Logos ergibt sonst eine graue Oberfläche)
function farbig(farbe) {
  const hex = /^#([0-9a-f]{6})$/i.exec(String(farbe || '').trim())?.[1]
  if (!hex) return false
  const [r, g, b] = [0, 2, 4].map(i => parseInt(hex.slice(i, i + 2), 16) / 255)
  const max = Math.max(r, g, b), min = Math.min(r, g, b)
  const l = (max + min) / 2
  const sat = max === min ? 0 : (max - min) / (1 - Math.abs(2 * l - 1))
  return sat >= .3 && l > .15 && l < .9
}

// Hintergrundbild wählen: kleine Vorschaukacheln, Klick übernimmt sofort.
function AppearanceBackground({ selected, disabled, onSelect }) {
  return <div className="appearance-backgrounds" role="radiogroup" aria-label="Hintergrundbild">
    <span>Hintergrund</span>
    <div className="appearance-background-list">
      {BACKGROUND_LIST.map(item => {
        const thumb = thumbnailUrl(item.id)
        const label = item.id === 'stadt' ? 'Ohne Bild' : item.label
        return <button key={item.id} type="button" role="radio" aria-checked={selected === item.id} disabled={disabled} title={label}
          className={thumb ? '' : 'ohne-bild'} style={thumb ? { '--hg-bild': thumb } : undefined} onClick={() => onSelect(item.id)}>
          <span>{label}</span></button>
      })}
    </div>
  </div>
}

function AppearanceColor({ selected, color, disabled, onSelect }) {
  const [picked, setPicked] = useState(color)
  return <fieldset className="appearance-colors" disabled={disabled}>
    <legend>Designfarbe</legend>
    <div className="appearance-color-controls">
      <button type="button" className="secondary" aria-pressed={!selected} onClick={() => onSelect(null)}>Automatisch</button>
      {LOGO_COLORS.filter(option => option.id).map(option => <button key={option.id} type="button"
        className="secondary appearance-color-swatch" aria-label={option.label} title={option.label}
        aria-pressed={selected === option.id} style={{ '--swatch': option.id }}
        onClick={() => onSelect(option.id)}>
        <span aria-hidden="true" />
      </button>)}
      <label>Eigene Farbe
        <input type="color" value={picked} onChange={event => setPicked(event.target.value)} />
      </label>
      <button type="button" className="secondary" disabled={picked === selected}
        onClick={() => onSelect(picked)}>Farbe übernehmen</button>
    </div>
  </fieldset>
}

function PersonPicker({ people, person, onPick }) {
  if (!people || people.length < 2) return null
  return <label className="screen-pick compact person-pick" title="Wer gerade tippt – beim Sprechen erkennt er die Person an der Stimme">
    <span aria-hidden="true">👤</span>
    <select value={person} onChange={event => onPick(event.target.value)} aria-label="Wer spricht gerade">
      {people.map(item => <option key={item.id} value={item.id}>{item.name || 'Hauptperson'}</option>)}
    </select>
  </label>
}
const windowAction = action => window.pywebview?.api?.window_action(action)
// Fenster nativ verschieben: erst ab kleiner Mausbewegung, damit Klick und Doppelklick normal bleiben.
const startWindowDrag = event => {
  if (!DESKTOP || event.button !== 0 || event.target.closest('button, a, input, select, textarea, summary, label')) return
  const x = event.screenX, y = event.screenY
  const move = e => {
    if (Math.abs(e.screenX - x) + Math.abs(e.screenY - y) < 4) return
    stop(); window.pywebview?.api?.start_drag('caption')
  }
  const stop = () => { window.removeEventListener('mousemove', move); window.removeEventListener('mouseup', stop) }
  window.addEventListener('mousemove', move); window.addEventListener('mouseup', stop)
}
const RESIZE_EDGES = ['top', 'bottom', 'left', 'right', 'topleft', 'topright', 'bottomleft', 'bottomright']
const ResizeEdges = () => DESKTOP ? <div className="resize-edges" aria-hidden="true">
  {RESIZE_EDGES.map(edge => <div key={edge} data-edge={edge}
    onMouseDown={e => { if (e.button === 0) { e.preventDefault(); window.pywebview?.api?.start_drag(edge) } }} />)}
</div> : null
const LABELS = { running: 'Läuft', done: 'Erledigt', denied: 'Abgelehnt', failed: 'Fehler', interrupted: 'Unterbrochen' }
const DEEP_ROLES = ['Architekt', 'Executor', 'Reviewer']
const TABS = ['hud', 'studio', 'work', 'wissen', 'memory', 'werkzeuge', 'vision', 'lab', 'blueprint', 'automatik', 'ablaeufe', 'welt', 'routines', 'verbindungen', 'mcp', 'syscore', 'forge', 'voice', 'settings']
const NAVIGATION = {
  hud: ['Start', 'core'], studio: ['Gespräch', 'studio'], lab: ['Kreativ', 'lab'], syscore: ['System', 'syscore'], blueprint: ['3D-Ansicht', 'viewer'], memory: ['Erinnerungen', 'vault'],
  routines: ['Alltag (Notizen & Timer)', 'routines'], mcp: ['Erweiterungen', 'mcp'],
  voice: ['Sicherheit & Stimmerkennung', 'voice'], forge: ['Selbst-Upgrade', 'forge'],
  vision: ['Bildschirm-Analyse', 'viewer'], work: ['Arbeitsplatz', 'work'], settings: ['Einstellungen', 'settings'],
  wissen: ['Wissen', 'wissen'], werkzeuge: ['Werkzeuge', 'werkzeuge'], automatik: ['Zuhause & Automatik', 'automatik'], verbindungen: ['Verbindungen', 'verbindungen'],
}

// Menü: acht Bereiche links, darin die Unterpunkte oben. Jeder Unterpunkt ist [Reiter, Abschnitt, Name].
const AREAS = [
  ['start', 'Start', 'core', [['hud', null, 'Übersicht']]],
  ['gespraech', 'Gespräch', 'studio', [['studio', 'modes', 'Modus'], ['studio', 'presets', 'Persönlichkeiten'], ['studio', 'tune', 'Feinabstimmung'],
    ['studio', 'chats', 'Gespräche'], ['studio', 'ordner', 'Ordner'], ['studio', 'files', 'Dateien'],
    ['work', 'notes', 'Notizbuch'], ['work', 'templates', 'Prompt-Vorlagen'], ['work', 'history', 'Chatverlauf']]],
  ['wissen', 'Wissen', 'wissen', [['wissen', 'knowledge', 'Wissensarchiv'], ['memory', null, 'Erinnerungen'],
    ['wissen', 'bedeutung', 'Bedeutungssuche'], ['wissen', 'translate', 'Übersetzen'], ['welt', null, 'Welt & Navi']]],
  ['werkzeuge', 'Werkzeuge', 'werkzeuge', [['werkzeuge', 'dateien', 'Dateien'], ['werkzeuge', 'editor', 'Editor'], ['werkzeuge', 'terminal', 'Terminal'],
    ['werkzeuge', 'browser', 'Browser'], ['werkzeuge', 'kalender', 'Kalender'], ['werkzeuge', 'player', 'Player'], ['werkzeuge', 'transkript', 'Abschrift'],
    ['werkzeuge', 'canvas', 'HTML-Vorschau'], ['werkzeuge', 'camera', 'Kamera'], ['vision', null, 'Bildschirm-Analyse'], ['werkzeuge', 'tools', 'Werkzeugliste']]],
  ['kreativ', 'Kreativ', 'lab', [['lab', 'images', 'Bilder'], ['lab', 'draw', 'Zeichnen'], ['blueprint', null, '3D-Ansicht']]],
  ['zuhause', 'Zuhause & Automatik', 'automatik', [['automatik', 'smarthome', 'Smart Home'], ['routines', null, 'Alltag (Notizen & Timer)'],
    ['automatik', 'schedule', 'Zeitplan'], ['automatik', 'shortcuts', 'Routinen'], ['automatik', 'agenten', 'Agenten'], ['automatik', 'mission', 'Missionen'], ['ablaeufe', null, 'Studio (Abläufe)']]],
  ['verbindungen', 'Verbindungen', 'verbindungen', [['verbindungen', 'uebersicht', 'Was ist aktiv?'], ['verbindungen', 'dienste', 'Online-Dienste'], ['verbindungen', 'apis', 'API-Befehle'],
    ['verbindungen', 'access', 'Zugänge'], ['mcp', null, 'Erweiterungen']]],
  ['system', 'System', 'syscore', [['settings', 'model', 'KI-Anbieter'], ['syscore', 'model', 'Lokale Modelle'], ['settings', 'audio', 'Stimme & Audio'],
    ['voice', null, 'Sicherheit & Stimmerkennung'], ['settings', 'appearance', 'Aussehen'], ['syscore', 'sprache', 'Sprache'], ['syscore', 'profile', 'Profile'],
    ['syscore', 'sicherung', 'Sicherung'], ['syscore', 'papierkorb', 'Papierkorb'], ['syscore', 'sprachbefehle', 'Sprachbefehle'], ['syscore', 'startdiagnose', 'Startdiagnose'], ['syscore', 'sicherheit', 'Sicherheit'], ['settings', 'update', 'Update'], ['forge', null, 'Selbst-Upgrade']]],
]
const MENU_ENTRIES = AREAS.flatMap(([area, areaLabel, icon, items]) => items.map(([tab, section, label]) =>
  ({ key: tab + ':' + (section ?? ''), area, areaLabel, icon, tab, section, label })))
const AREA_ORDER = AREAS.map(([id]) => id)
const FOLD_AREAS = AREA_ORDER.filter(id => id !== 'start')
const entryOf = key => MENU_ENTRIES.find(entry => entry.key === key)
const FAVORITES_KEY = 'solaris-favoriten'
function loadFavorites() {
  try {
    const saved = JSON.parse(localStorage.getItem(FAVORITES_KEY))
    if (Array.isArray(saved)) return saved.filter(entryOf)
  } catch {}
  return ['automatik:smarthome']
}
// Alte Namen bleiben in der Suche auffindbar
const OLD_NAMES = { 'vision:': 'optical sensor', 'memory:': 'memory vault gedächtnis', 'mcp:': 'mcp extensions', 'voice:': 'security voice voice-lock stimmprobe',
  'forge:': 'jarvis forge wunschliste baumeister', 'syscore:model': 'neuralkern ollama modelle', 'werkzeuge:tools': 'systeme plugins', 'blueprint:': 'blueprint viewer',
  'studio:modes': 'einsatzmodus', 'studio:files': 'datenkapseln', 'studio:chats': 'logbuch', 'lab:images': 'bildschmiede', 'lab:draw': 'holo-skizze',
  'wissen:translate': 'sprachmatrix', 'werkzeuge:camera': 'kamera-auge', 'automatik:schedule': 'zeitplaner', 'werkzeuge:transkript': 'transkribierer',
  'werkzeuge:canvas': 'html canvas', 'settings:model': 'ki-modell gehirn', 'settings:appearance': 'oberfläche module' }
const SEARCH_WORDS = {
  hud: 'start auge dashboard konsole übersicht', welt: 'karte navi navigation route weg strecke km fahrzeit erdbeben flugzeuge nachrichten', ablaeufe: 'studio workflow ablauf abläufe baukasten automatisierung zeitplan', studio: 'modus pygpt chat', work: 'notizen vorlagen arbeitsplatz',
  memory: 'gedächtnis vault dokumente erinnerung fakten', lab: 'kreativ bilder zeichnen übersetzen', blueprint: '3d modell viewer stl',
  forge: 'upgrade selbst bauen fähigkeit evolution lernbuch wunschliste lernen vorbauen baumeister claude codex fehler reparatur reparieren selbstheilung', routines: 'alltag termine musik medien wecker timer lautstärke',
  vision: 'kamera bildschirm fenster sensor', mcp: 'erweiterungen plugins server', syscore: 'system neuralkern modell',
  wissen: 'wissen archiv dokumente übersetzen', werkzeuge: 'werkzeuge tools plugins', automatik: 'automatik mission zeitplan kurzbefehle smart home licht lampen', verbindungen: 'verbindungen zugänge schlüssel konten dienste',
  voice: 'stimme sicherheit voice-lock stimmprobe sprecher name anrede assistent umbenennen personen diktieren diktat diktiertaste schreiben sprechen tippen', settings: 'einstellungen optionen bildschirm monitor fernseher größe auflösung',
  'studio:modes': 'modus agent recherche vision experten', 'studio:mission': 'plan schritte agent', 'studio:shortcuts': 'stichwort makro routine routinen kurzbefehl kurzbefehle modus modi feierabend ablauf',
  'studio:presets': 'persona assistent charakter', 'studio:chats': 'logbuch verlauf unterhaltungen export pdf word löschen umbenennen',
  'studio:files': 'datei upload anhang hochladen audio video', 'studio:knowledge': 'wissen dokumente suche index',
  'studio:images': 'bild generieren erzeugen', 'studio:schedule': 'zeitplan aufgabe später wiederholen', 'studio:translate': 'übersetzen sprache englisch',
  'studio:camera': 'kamera webcam foto', 'studio:draw': 'zeichnen skizze malen', 'studio:tools': 'plugins werkzeuge freigabe',
  'studio:model': 'modell ollama openai claude verbrauch', 'studio:tune': 'persönlichkeit humor frech flirt schrift temperatur',
  'studio:access': 'zugänge schlüssel api key passwort', 'settings:model': 'modell gehirn ollama gemini groq', 'settings:audio': 'stimme lautsprecher mikrofon ton',
  'studio:dateien': 'dateien ordner explorer datei manager', 'studio:editor': 'editor text bearbeiten notepad', 'studio:terminal': 'terminal konsole powershell python code ausführen sandkasten',
  'studio:browser': 'browser internet webseite surfen', 'studio:canvas': 'canvas html webseite bauen', 'studio:player': 'player musik video abspielen bilder',
  'studio:transkript': 'transkribieren abschreiben audio video text', 'studio:kalender': 'kalender termine notizen tag', 'studio:agenten': 'agenten baukasten agent workflow',
  'studio:apis': 'api befehle schnittstelle webhook', 'studio:dienste': 'google gmail drive youtube x twitter facebook bitbucket tuya video sftp dienste konten',
  'studio:bedeutung': 'bedeutung semantisch suche embeddings', 'studio:profile': 'profile profil umschalten', 'studio:ordner': 'ordner gespräche sortieren',
  'studio:sicherung': 'sicherung backup wiederherstellen export', 'studio:sprache': 'sprache oberfläche english übersetzung menü', 'settings:update': 'update updates aktualisieren aktualisierung version neue version github herunterladen rückgängig', 'studio:uebersicht': 'übersicht status was ist aktiv aktiv eingerichtet verbunden ampel alles testen läuft funktioniert', 'studio:smarthome': 'smart home smarthome licht lampe lampen leuchte steckdose schalter hue philips ikea dirigera tradfri shelly tasmota wiz kasa tapo tp-link fritz dect govee tuya smart life home assistant szene szenen raum räume dimmen farbe helligkeit', 'studio:papierkorb': 'papierkorb gelöscht wiederherstellen rückgängig zurückholen', 'studio:sicherheit': 'sicherheit risikostufen risiko freigabe freigaben protokoll verboten erlauben rechte darf', 'studio:startdiagnose': 'startdiagnose diagnose start reparatur repariert fehler prüfen hinweise rückgängig undo', 'studio:sprachbefehle': 'sprachbefehle befehle hilfe was kann ich sagen sprechen stimme kommandos liste beispiele pc steuern',
  'settings:appearance': 'farbe farbauswahl akzentfarbe hologramm kern reaktor avatar gesicht aussehen auge design größe skalierung oberfläche hand tracking lernen bildschirm monitor fernseher auflösung zoom', 'work:notes': 'notiz', 'work:templates': 'prompt vorlage', 'work:history': 'verlauf',
}
const STUDIO_GROUPS = {
  studio: ['modes', 'presets', 'tune', 'chats', 'ordner', 'files'],
  wissen: ['knowledge', 'bedeutung', 'translate'],
  werkzeuge: ['dateien', 'editor', 'terminal', 'browser', 'kalender', 'player', 'transkript', 'canvas', 'camera', 'tools'],
  lab: ['images', 'draw'],
  automatik: ['smarthome', 'schedule', 'shortcuts', 'agenten', 'mission'],
  verbindungen: ['uebersicht', 'dienste', 'apis', 'access'],
  syscore: ['model', 'sprache', 'profile', 'sicherung', 'papierkorb', 'sprachbefehle', 'startdiagnose', 'sicherheit'],
}
const studioTab = section => Object.keys(STUDIO_GROUPS).find(key => STUDIO_GROUPS[key].includes(section)) ?? 'studio'
const groupSections = tab => Object.fromEntries((STUDIO_GROUPS[tab] ?? []).map(id => [id, STUDIO_SECTIONS[id]]))
const SETTINGS_SECTIONS = { model: 'KI-Modell', audio: 'Stimme & Audio', appearance: 'Oberfläche & Module', update: 'Update' }
const WORK_SECTIONS = { notes: 'Notizbuch', templates: 'Prompt-Vorlagen', history: 'Chatverlauf' }
const SEARCH_ENTRIES = MENU_ENTRIES.filter(entry => entry.tab !== 'hud').map((entry, index) => {
  const words = entry.section
    ? SEARCH_WORDS[(STUDIO_GROUPS[entry.tab] ? 'studio' : entry.tab) + ':' + entry.section]
    : SEARCH_WORDS[entry.tab]
  return { ...entry, key: index, path: entry.areaLabel, words: [words, OLD_NAMES[entry.key], STUDIO_SECTIONS[entry.section]].filter(Boolean).join(' '),
    text: [entry.label, entry.areaLabel, words ?? '', OLD_NAMES[entry.key] ?? ''].join(' ').toLowerCase() }
})

function ScreenPicker({ screens, onMove, compact = false }) {
  if (!screens.length) return null
  const current = screens.find(item => item.current)
  return <label className={compact ? 'screen-pick compact' : 'screen-pick'} title="Auf welchem Bildschirm JARVIS angezeigt wird">
    <span>Bildschirm</span>
    <select value={current?.id ?? ''} onChange={event => onMove(event.target.value)}>
      {!current && <option value="">–</option>}
      {screens.map(item => <option key={item.id} value={item.id}>{item.number}: {item.label}{item.tv ? ' · TV' : ''}</option>)}
    </select>
  </label>
}

// Suchtext vereinfachen: klein, Umlaute wie ae/oe/ue, nur Buchstaben und Ziffern
const plainText = text => String(text).toLowerCase().replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss')
  .normalize('NFKD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, ' ').trim()
const SEARCH_INDEX = SEARCH_ENTRIES.map(entry => ({ ...entry, plain: plainText(entry.text), tokens: plainText(entry.text).split(' ') }))
// Fast-Treffer: ein Buchstabe falsch, vertauscht, zu viel oder zu wenig
function nearly(word, token) {
  if (token.startsWith(word) || (word.length >= 4 && token.includes(word))) return true
  if (word.length < 4 || Math.abs(word.length - token.length) > 1) return false
  let a = 0, b = 0, edits = 0
  while (a < word.length && b < token.length) {
    if (word[a] === token[b]) { a++; b++; continue }
    if (++edits > 1) return false
    if (word[a + 1] === token[b] && word[a] === token[b + 1]) { a += 2; b += 2; continue }
    if (word.length > token.length) a++
    else if (word.length < token.length) b++
    else { a++; b++ }
  }
  return edits + (word.length - a) + (token.length - b) <= 1
}
function searchHits(query) {
  const words = plainText(query).split(' ').filter(Boolean)
  if (!words.length) return SEARCH_INDEX
  const exact = SEARCH_INDEX.filter(entry => words.every(word => entry.plain.includes(word)))
  if (exact.length) return exact.sort((x, y) => (plainText(y.label).startsWith(words[0]) ? 1 : 0) - (plainText(x.label).startsWith(words[0]) ? 1 : 0))
  const score = entry => words.filter(word => entry.tokens.some(token => nearly(word, token))).length
  return SEARCH_INDEX.map(entry => [entry, score(entry)]).filter(([, value]) => value > 0)
    .sort((x, y) => y[1] - x[1]).map(([entry]) => entry)
}

function CommandSearch({ open, onClose, onPick, onAsk, onWish, name = 'Solaris' }) {
  const [query, setQuery] = useState('')
  const [index, setIndex] = useState(0)
  const field = useRef(null)
  const list = useRef(null)
  useEffect(() => {
    if (!open) return
    setQuery('')
    setIndex(0)
    requestAnimationFrame(() => field.current?.focus())
  }, [open])
  useEffect(() => { list.current?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' }) }, [index])
  if (!open) return null
  const hits = searchHits(query)
  const pick = entry => {
    if (!entry) return
    onPick(entry)
    onClose()
  }
  const text = query.trim()
  return <div className="v1-search-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) onClose() }}>
    <div className="v1-search panel" role="dialog" aria-modal="true" aria-label="Bereich suchen">
      <input ref={field} value={query} aria-label="Bereich suchen" placeholder="Wohin? Zum Beispiel Lampen, Export, Kamera, Stimme …"
        role="combobox" aria-expanded="true" aria-controls="v1-search-list" aria-activedescendant={hits[index] ? 'v1-hit-' + hits[index].key : undefined}
        onChange={event => { setQuery(event.target.value); setIndex(0) }}
        onKeyDown={event => {
          if (event.key === 'Escape') { event.preventDefault(); onClose() }
          else if (event.key === 'ArrowDown') { event.preventDefault(); setIndex(value => Math.min(value + 1, Math.max(hits.length - 1, 0))) }
          else if (event.key === 'ArrowUp') { event.preventDefault(); setIndex(value => Math.max(value - 1, 0)) }
          else if (event.key === 'Enter') { event.preventDefault(); hits[index] ? pick(hits[index]) : text && (onAsk(text), onClose()) }
        }} />
      <p className="v1-search-count">{text ? `${hits.length} Treffer` : `Alle ${hits.length} Bereiche – tippen zum Eingrenzen`}</p>
      <ul id="v1-search-list" ref={list} role="listbox" aria-label="Treffer">
        {hits.map((entry, position) => <li key={entry.key} id={'v1-hit-' + entry.key} role="option" aria-selected={position === index}
          onMouseEnter={() => setIndex(position)} onMouseDown={event => { event.preventDefault(); pick(entry) }}>
          <strong>{entry.label}</strong><span>{entry.path}</span></li>)}
        {!hits.length && <li className="v1-search-empty">Kein Bereich passt zu „{text}“.</li>}
      </ul>
      {text && <div className="v1-search-more">
        <button type="button" className="secondary" onClick={() => { onAsk(text); onClose() }}>{name} fragen: „{text}“</button>
        <button type="button" className="text-button" title="Kommt auf die Wunschliste in der Forge. Solaris baut und testet es dort – eingebaut wird erst nach deiner Freigabe."
          onClick={() => { onWish(text); onClose() }}>Fehlt? {name} soll es bauen</button>
      </div>}
      <p className="v1-search-hint"><kbd>↑</kbd><kbd>↓</kbd> wählen · <kbd>Enter</kbd> öffnen · <kbd>Esc</kbd> schließen · oder einfach sagen: „Öffne Smart Home“</p>
    </div>
  </div>
}

const SUGGESTIONS = [
  ['System prüfen', 'Bitte gib mir eine kurze Übersicht der aktuellen Systemauslastung.'],
  ['Fenster anzeigen', 'Liste die aktuell geöffneten Fenster mit ihren Handles auf.'],
  ['Screenshot', 'Zeige einen Screenshot des Hauptbildschirms im HUD.'],
]

function operationModule(label = '') {
  if (/^(analyze_screen|find_and_click|watch_window|inspect_app)\b/i.test(label)) return 'vision'
  if (/^(memory_|memento|vault)/i.test(label)) return 'memory'
  if (/^(web_research|browser_autopilot)\b/i.test(label)) return 'web'
  return null
}

function loadHistory() {
  try {
    localStorage.removeItem(STORAGE)
    return {
      // Chat startet leer; die laufende Unterhaltung lädt Solaris selbst nach (nur solange es nicht neu gestartet wurde).
      messages: [],
      tools: [],
    }
  } catch {
    return { messages: [], tools: [] }
  }
}

function AnimatedValue({ value, digits = 0 }) {
  const [shown, setShown] = useState(value)
  const current = useRef(value)
  useEffect(() => {
    const from = current.current
    if (!Number.isFinite(from) || !Number.isFinite(value) || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      current.current = value
      setShown(value)
      return
    }
    if (from === value) return
    let frame
    const start = performance.now()
    function update(now) {
      const progress = Math.min(1, (now - start) / 420)
      current.current = from + (value - from) * (1 - (1 - progress) ** 3)
      setShown(current.current)
      if (progress < 1) frame = requestAnimationFrame(update)
    }
    frame = requestAnimationFrame(update)
    return () => cancelAnimationFrame(frame)
  }, [value])
  return Number.isFinite(shown) ? shown.toFixed(digits).replace('.', ',') : '—'
}

function LocalClock() {
  const [stamp, setStamp] = useState(() => new Date())
  useEffect(() => {
    const interval = setInterval(() => setStamp(new Date()), 1000)
    return () => clearInterval(interval)
  }, [])
  return <div className="cockpit-clock">
    <time dateTime={stamp.toISOString()}>{stamp.toLocaleTimeString('de-DE', { hour12: false })}</time>
    <span>{stamp.toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit', month: 'short' })}</span>
  </div>
}

// Erklärungen (title) als eigene Hinweise IN Solaris anzeigen – die Windows-Tooltips landen sonst außerhalb des Fensters
function useInAppTooltips() {
  useEffect(() => {
    const tip = document.createElement('div')
    tip.className = 'solaris-tip'
    tip.id = 'solaris-tip'
    tip.setAttribute('role', 'tooltip')
    document.body.appendChild(tip)
    let current = null, timer = null
    const restore = () => {
      if (!current) return
      if (!current.hasAttribute('title') && current.dataset.solarisTitle) current.setAttribute('title', current.dataset.solarisTitle)
      delete current.dataset.solarisTitle
      if (current.getAttribute('aria-describedby') === 'solaris-tip') current.removeAttribute('aria-describedby')
      current = null
    }
    const hide = () => { clearTimeout(timer); tip.classList.remove('on'); restore() }
    const place = el => {
      const host = el.closest('dialog[open]') || document.body
      if (tip.parentNode !== host) host.appendChild(tip)
      const rect = el.getBoundingClientRect()
      const width = tip.offsetWidth, height = tip.offsetHeight
      const left = Math.max(6, Math.min(rect.left + rect.width / 2 - width / 2, innerWidth - width - 6))
      let top = rect.bottom + 8
      if (top + height > innerHeight - 6) top = Math.max(6, rect.top - height - 8)
      tip.style.left = left + 'px'
      tip.style.top = top + 'px'
    }
    const over = event => {
      const el = event.target?.closest?.('[title]')
      if (!el || el === current) return
      const text = el.getAttribute('title')
      hide()
      if (!text || el.tagName === 'IFRAME') return
      current = el
      el.dataset.solarisTitle = text
      el.removeAttribute('title')
      if (!el.hasAttribute('aria-describedby')) el.setAttribute('aria-describedby', 'solaris-tip')
      timer = setTimeout(() => {
        if (current !== el) return
        tip.textContent = text
        tip.style.left = '-9999px'
        tip.classList.add('on')
        place(el)
      }, 380)
    }
    const out = event => { if (current && !current.contains(event.relatedTarget)) hide() }
    addEventListener('mouseover', over, true)
    addEventListener('mouseout', out, true)
    addEventListener('mousedown', hide, true)
    addEventListener('keydown', hide, true)
    addEventListener('scroll', hide, true)
    addEventListener('blur', hide)
    return () => {
      hide()
      removeEventListener('mouseover', over, true)
      removeEventListener('mouseout', out, true)
      removeEventListener('mousedown', hide, true)
      removeEventListener('keydown', hide, true)
      removeEventListener('scroll', hide, true)
      removeEventListener('blur', hide)
      tip.remove()
    }
  }, [])
}

// Telemetrie-Ausschlag: immer Gelb → Orange → Rot nach Wert, unabhängig von der Designfarbe
const heatColor = value => 'hsl(' + Math.round(54 - 54 * Math.max(0, Math.min(100, value || 0)) / 100) + ' 100% 52%)'
function Meter({ label, percent, detail, samples = [], gold }) {
  const valid = Number.isFinite(percent)
  const reading = Math.max(0, Math.min(100, valid ? percent : 0))
  return (
    <div className={'meter heat-meter' + (gold ? ' gold' : '')} style={{ '--reading': reading + '%', '--heat': heatColor(reading) }}>
      <div className="meter-top"><span>{label}</span><strong>{valid ? <><AnimatedValue value={percent} /> %</> : '—'}</strong></div>
      <div className="track" role={valid ? 'meter' : undefined} aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={valid ? percent : undefined}>
        <div className="heat-fill" style={{ width: reading + '%', backgroundSize: (reading > 0 ? 10000 / reading : 100) + '% 100%' }} />
      </div>
      <div className="meter-trend" aria-hidden="true">
        {samples.map((sample, index) => <i key={index} style={{ '--sample': Math.max(5, Math.min(100, sample)) + '%', '--sample-heat': heatColor(sample) }} />)}
      </div>
      <div className="meter-note">{detail}</div>
    </div>
  )
}

function Approval({ request, decide, autonomousControl, voicePhase }) {
  const ref = useRef(null)
  const [remaining, setRemaining] = useState(request.seconds)
  useEffect(() => {
    ref.current.showModal()
    const deadline = Date.now() + request.seconds * 1000
    const timer = setInterval(() => setRemaining(Math.max(0, Math.ceil((deadline - Date.now()) / 1000))), 250)
    return () => clearInterval(timer)
  }, [request])
  return (
    <dialog ref={ref} className="approval-dialog" aria-labelledby="approval-title" onCancel={event => { event.preventDefault(); decide(false) }}>
      <div className="dialog-label"><span>{request.label.startsWith('mail_assistant') ? 'E-MAIL-VERSAND' :
        request.label.startsWith('create_new_skill') ? 'SKILL AKTIVIEREN' :
        request.label.startsWith('mcp_') ? 'MCP-AKTION' :
        request.label.startsWith('Telegram') ? 'TELEGRAM' :
        request.label.startsWith('home_assistant') ? 'SMART HOME' :
        autonomousControl ? 'AUTONOMOUS TASK' : 'AKTIONSFREIGABE'}</span><span>{remaining} s</span></div>
      <h2 id="approval-title">Freigabe erforderlich</h2>
      <p>{request.label}</p>
      {voicePhase === 'speaking' && <p className="approval-voice" role="status">JARVIS liest die Freigabe vor …</p>}
      {voicePhase === 'listening' && <p className="approval-voice" role="status">Mikrofon offen – sagen Sie „Ja“ oder „Nein“.</p>}
      {request.preview && <ScanImage scan={request.preview} approval />}
      <dl className="arguments">
        {Object.entries(request.arguments).map(([key, value]) => (
          <div key={key}><dt>{key}</dt><dd>{key === 'Python-Code' ? <pre>{value}</pre> : JSON.stringify(value)}</dd></div>
        ))}
      </dl>
      <div className="dialog-buttons">
        {autonomousControl && <button type="button" className="secondary" onClick={() => autonomousControl('pause')}>Pause</button>}
        {autonomousControl && <button type="button" className="secondary" onClick={() => autonomousControl('cancel')}>Abbrechen</button>}
        <button type="button" className="secondary" autoFocus onClick={() => decide(false)}>Ablehnen</button>
        <button type="button" className="confirm" disabled={!remaining} onClick={() => decide(true)}>Einmal freigeben</button>
      </div>
    </dialog>
  )
}

function DeepTaskProgress({ progress }) {
  if (!progress) return null
  const { state, step, detail } = progress
  return (
    <section className="deep-task-progress" aria-label="Deep Task">
      <div className="deep-task-summary" role="status">
        <strong>Deep Task</strong>
        <span>{detail || (state === 'running' ? DEEP_ROLES[step] + ' arbeitet' : LABELS[state])}</span>
      </div>
      <ol>
        {DEEP_ROLES.map((role, index) => {
          const phase = index < step || state === 'done' ? 'done' : index === step ? state : 'waiting'
          return <li key={role} data-phase={phase} aria-current={phase === 'running' ? 'step' : undefined}>
            {role}<span>{LABELS[phase] ?? 'Wartet'}</span>
          </li>
        })}
      </ol>
    </section>
  )
}

function App() {
  const [initial] = useState(loadHistory)
  const [messages, setMessages] = useState(initial.messages)
  const [reply, setReply] = useState('')
  const [tools, setTools] = useState(initial.tools)
  const [connected, setConnected] = useState(false)
  const [model, setModel] = useState('checking')
  const [localModels, setLocalModels] = useState(null)
  const [brain, setBrain] = useState(null)
  const [metrics, setMetrics] = useState({})
  const [trends, setTrends] = useState({})
  const [gpuIndex, setGpuIndex] = useState(0)
  const [busy, setBusy] = useState(false)
  const [approval, setApproval] = useState(null)
  const [deepTask, setDeepTask] = useState(null)
  const [autonomous, setAutonomous] = useState(null)
  const [screenshot, setScreenshot] = useState(null)
  const [draft, setDraft] = useState('')
  const [voice, setVoice] = useState(VOICE_IDLE)
  const [speaker, setSpeaker] = useState(undefined)
  const [audioRoute, setAudioRoute] = useState(null)
  const [voiceSettings, setVoiceSettings] = useState(null)
  const [diagnostics, setDiagnostics] = useState(null)
  const [notHalt, setNotHalt] = useState(false)
  const [diktat, setDiktat] = useState(null)
  const diktatTimer = useRef(null)
  useEffect(() => () => clearTimeout(diktatTimer.current), [])
  const [calibration, setCalibration] = useState(null)
  const [voiceSample, setVoiceSample] = useState(null)
  const [approvalVoice, setApprovalVoice] = useState('idle')
  const [curiosity, setCuriosity] = useState(null)
  const [uiScale, setUiScale] = useState(null)
  const [voiceError, setVoiceError] = useState('')
  const [reopenSetup, setReopenSetup] = useState(false)
  const [shutdown, setShutdown] = useState(null)
  const confirmedShutdown = shutdown?.phase === 'closing'
  const [forge, setForge] = useState({})
  const [evolve, setEvolve] = useState({})
  const [forgeNotice, setForgeNotice] = useState('')
  const [forgeRoute, setForgeRoute] = useState(null)
  const [befehle, setBefehle] = useState([])
  const [befehlResult, setBefehlResult] = useState(null)
  const [baumeister, setBaumeister] = useState(null)
  const [builderLater, setBuilderLater] = useState(false)
  const [aboAnswering, setAboAnswering] = useState(null)
  const [lernen, setLernen] = useState({ eintraege: [], wuensche: [] })
  const [fehler, setFehler] = useState({ items: [], offen: 0, schwelle: 10 })
  const [sleepMode, setSleepMode] = useState(false)
  const [identity, setIdentity] = useState(startupIdentity)
  const [namePicker, setNamePicker] = useState(false)
  const [avatarDialog, setAvatarDialog] = useState(false)
  const [reactorPicker, setReactorPicker] = useState(false)
  const [bootDisplay, setBootDisplay] = useState(null)
  const [bootPainted, setBootPainted] = useState(false)
  const [reactorExpanded, setReactorExpanded] = useState(false)
  const [designPreview, setDesignPreview] = useState(null)
  const [reactorDesign, setReactorDesign] = useState(() => {
    try { return reactorDesignId(localStorage.getItem(REACTOR_STORAGE_KEY)) } catch { return 'klassisch' }
  })
  function saveReactorDesign(design) {
    setReactorDesign(design)
    setReactorPicker(false)
    try { localStorage.setItem(REACTOR_STORAGE_KEY, design) } catch { /* Speicher nicht verfügbar */ }
  }
  const configuredColor = toHex(themeColorOf(identity.logo, identity.farbe))
  const activeReactorDesign = designPreview?.reactor ?? reactorDesign
  const activeColor = designPreview ? designPreview.color : configuredColor
  const activeBackground = designPreview?.background ?? identity.hintergrund ?? 'stadt'
  const palette = reactorColors(activeReactorDesign, activeColor, identity.akzentfarbe)
  const accent = palette[1]
  useBranding(identity.loaded ? identity.name : null)
  const showAppearance = identity.hasAppearance
  useLayoutEffect(() => {
    if (showAppearance) applyTheme({ color: accent, background: activeBackground })
  }, [showAppearance, accent, activeBackground])
  useEffect(() => {
    const open = () => setNamePicker(true)
    window.addEventListener('assistant:name-picker', open)
    return () => window.removeEventListener('assistant:name-picker', open)
  }, [])
  const moveScreenRef = useRef(null)
  const [screens, setScreens] = useState([])
  const [autoZoom, setAutoZoom] = useState(null)
  const loadScreens = useCallback(async () => {
    try {
      const api = window.pywebview?.api
      if (!api?.displays) return
      const list = await api.displays()
      if (Array.isArray(list)) setScreens(list)
      if (api.autozoom) setAutoZoom(await api.autozoom(null))
    } catch { /* Desktop-Schnittstelle noch nicht bereit */ }
  }, [])
  const moveScreen = useCallback(async ident => {
    if (!ident) return
    try {
      const result = await window.pywebview?.api?.move_display?.(ident)
      if (result && !result.ok) setStudioNotice({ text: result.error || 'Bildschirmwechsel fehlgeschlagen.', error: true })
    } catch (problem) {
      setStudioNotice({ text: String(problem?.message || problem), error: true })
    }
    setTimeout(loadScreens, 900)
  }, [loadScreens])
  moveScreenRef.current = moveScreen
  useEffect(() => {
    if (!DESKTOP) return
    loadScreens()
    const timer = setInterval(loadScreens, 8000)
    window.addEventListener('pywebviewready', loadScreens)
    window.addEventListener('focus', loadScreens)
    return () => {
      clearInterval(timer)
      window.removeEventListener('pywebviewready', loadScreens)
      window.removeEventListener('focus', loadScreens)
    }
  }, [loadScreens])
  const pointer = useRef({ x: 0, y: 0 })
  const [wake, setWake] = useState(false)
  const [level, setLevel] = useState(0)
  const [bands, setBands] = useState([])
  const [visionStatus, setVisionStatus] = useState('checking')
  const [scan, setScan] = useState(null)
  const [watched, setWatched] = useState(null)
  const [windows, setWindows] = useState([])
  const [tab, setTab] = useState('hud')
  const [blueprint, setBlueprint] = useState(null)
  const [viewerCommand, setViewerCommand] = useState(null)
  const [loadAlert, setLoadAlert] = useState(null)
  const [errorAlert, setErrorAlert] = useState(false)
  const [irritation, setIrritation] = useState(0)
  const [facts, setFacts] = useState([])
  const [vault, setVault] = useState(null)
  const [memoryModel, setMemoryModel] = useState('checking')
  const [memoryError, setMemoryError] = useState('')
  const [memoryResult, setMemoryResult] = useState(null)
  const [agenda, setAgenda] = useState(undefined)
  const [player, setPlayer] = useState(null)
  const [volume, setVolume] = useState(null)
  const [assistantError, setAssistantError] = useState('')
  const [mcp, setMcp] = useState(null)
  const socket = useRef(null)
  const log = useRef(null)
  const input = useRef(null)
  const attachInput = useRef(null)
  const [attaching, setAttaching] = useState('')
  const [buildMode, setBuildMode] = useState(false)
  const rotation = useRef({ x: 0, y: 0 })
  const signals = useRef({})
  const workspace = useRef(null)
  const [settingsSection, setSettingsSection] = useState('model')
  const [workSection, setWorkSection] = useState('notes')
  const [library, setLibrary] = useState(null)
  const [studio, setStudio] = useState(null)
  const [wz, setWz] = useState({})
  // Neue Bereiche (Werkzeuge, Agenten, Dienste …): Daten je Bereich zusammenführen
  const mergeWz = useCallback(event => setWz(previous => {
    const { bereich, type, ...data } = event
    const old = previous[bereich] ?? {}
    if (bereich === 'terminal' && data.eintrag) data.verlauf = [...(old.verlauf ?? []), data.eintrag].slice(-60)
    return { ...previous, [bereich]: { ...old, ...data } }
  }), [])
  const [studioSection, setStudioSection] = useState('modes')
  const [studioNotice, setStudioNotice] = useState(null)
  const studioLoaded = useRef(false)
  const [studioDraft, setStudioDraft] = useState(null)
  const [studioQuery, setStudioQuery] = useState(null)
  const [fullLog, setFullLog] = useState(true)
  const [searchOpen, setSearchOpen] = useState(false)
  const railCompact = false  // schmale Leiste gibt es nicht mehr
  // Solaris 2: Menü ist eine einblendbare Leiste, das Auge bleibt der Mittelpunkt
  const [menuOpen, setMenuOpen] = useState(false)
  useEffect(() => {
    if (!menuOpen) return
    const close = event => { if (event.key === 'Escape') setMenuOpen(false) }
    addEventListener('keydown', close)
    return () => removeEventListener('keydown', close)
  }, [menuOpen])
  useInAppTooltips()
  useEffect(() => {
    try { localStorage.removeItem('jarvis-rail-compact') } catch { /* Speicher nicht verfügbar */ }
  }, [])
  const [closedAreas, setClosedAreas] = useState(() => {
    try { const saved = JSON.parse(localStorage.getItem('solaris-menue-zu')); return Array.isArray(saved) ? saved : [] } catch { return [] }
  })
  useEffect(() => {
    try { localStorage.setItem('solaris-menue-zu', JSON.stringify(closedAreas)) } catch { /* Speicher nicht verfügbar */ }
  }, [closedAreas])
  useEffect(() => {
    requestAnimationFrame(() => document.querySelector('.v1-rail .v1-sub[aria-current=page]')?.scrollIntoView({ block: 'nearest' }))
  }, [tab, studioSection, closedAreas])
  const allClosed = FOLD_AREAS.every(area => closedAreas.includes(area))
  const toggleArea = area => setClosedAreas(list => list.includes(area) ? list.filter(item => item !== area) : [...list, area])
  useEffect(() => {
    const open = event => {
      if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setSearchOpen(true)
      }
    }
    window.addEventListener('keydown', open)
    return () => window.removeEventListener('keydown', open)
  }, [])
  const [translation, setTranslation] = useState(null)
  const [mission, setMission] = useState(null)
  const [imageBusy, setImageBusy] = useState(false)
  const [camera, setCamera] = useState(null)
  const navigate = useRef(null)
  useEffect(() => {
    if (!studioNotice) return
    const timer = setTimeout(() => setStudioNotice(null), 6000)
    return () => clearTimeout(timer)
  }, [studioNotice])
  const [modulePulse, setModulePulse] = useState({})
  const [moduleWork, setModuleWork] = useState({})
  const { enabled: hudAudio, toggle: toggleHudAudio, sound } = useHudAudio()

  function addMessage(role, text, sources) {
    setMessages(previous => [...previous, { role, text, sources, id: crypto.randomUUID() }].slice(-80))
  }

  useEffect(() => {
    const shell = workspace.current
    if (!shell) return undefined  // Zentrale/Seite: die klassische Hülle ist gerade nicht da
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
    let activeCard, latest, frame
    function light() {
      frame = null
      const { clientX: x, clientY: y, target } = latest
      const card = target.closest?.('.panel, .hologram-panel, .workspace-menu')
      if (activeCard && activeCard !== card) activeCard.removeAttribute('data-point-light')
      activeCard = card
      if (activeCard) {
        const bounds = activeCard.getBoundingClientRect()
        activeCard.style.setProperty('--card-x', `${x - bounds.left}px`)
        activeCard.style.setProperty('--card-y', `${y - bounds.top}px`)
        activeCard.setAttribute('data-point-light', '')
      }
      pointer.current = { x: x / innerWidth * 2 - 1, y: 1 - y / innerHeight * 2 }
      shell.style.setProperty('--plane-x', `${(x / innerWidth - .5) * 5}px`)
      shell.style.setProperty('--plane-y', `${(y / innerHeight - .5) * 4}px`)
    }
    function move(event) {
      if (event.pointerType === 'touch' || reduced.matches) return
      latest = event
      if (frame == null) frame = requestAnimationFrame(light)
    }
    function reset() {
      cancelAnimationFrame(frame)
      frame = null
      activeCard?.removeAttribute('data-point-light')
      activeCard = null
      pointer.current = { x: 0, y: 0 }
      shell.style.removeProperty('--plane-x')
      shell.style.removeProperty('--plane-y')
    }
    shell.addEventListener('pointermove', move)
    shell.addEventListener('pointerleave', reset)
    reduced.addEventListener('change', reset)
    return () => {
      reset()
      shell.removeEventListener('pointermove', move)
      shell.removeEventListener('pointerleave', reset)
      reduced.removeEventListener('change', reset)
    }
  }, [tab === 'hud', studio?.settings?.oberflaeche])

  // Zentrale: Das Auge schaut zur Maus. Bezugspunkt ist die Mitte des Auges, nicht die des Fensters.
  useEffect(() => {
    let bild = null, letzte = null
    const folgen = () => {
      bild = null
      const buehne = document.querySelector('.zj .zj-auge #cockpit-reactor-stage')
      if (!buehne || !letzte) return
      const r = buehne.getBoundingClientRect()
      const halb = Math.max(120, Math.min(r.width, r.height) / 2)
      pointer.current = {
        x: Math.max(-1, Math.min(1, (letzte.clientX - (r.left + r.width / 2)) / halb)),
        y: Math.max(-1, Math.min(1, ((r.top + r.height / 2) - letzte.clientY) / halb)),
      }
    }
    const bewegt = event => {
      if (event.pointerType === 'touch') return
      letzte = event
      if (bild == null) bild = requestAnimationFrame(folgen)
    }
    const weg = () => { if (document.querySelector('.zj .zj-auge')) pointer.current = { x: 0, y: 0 } }
    addEventListener('pointermove', bewegt)
    document.documentElement.addEventListener('pointerleave', weg)
    return () => {
      cancelAnimationFrame(bild)
      removeEventListener('pointermove', bewegt)
      document.documentElement.removeEventListener('pointerleave', weg)
    }
  }, [])

  useEffect(() => {
    let stopped = false
    let retry
    let wakeTimer
    let scanTimer
    let loadTimer
    let errorTimer
    let banterTimer
    function clearBanter() {
      clearTimeout(banterTimer)
      setIrritation(0)
    }
    function indicateFault() {
      setErrorAlert(true)
      clearTimeout(errorTimer)
      errorTimer = setTimeout(() => setErrorAlert(false), 7200)
    }
    let loadArmed = true
    function pulse(module) {
      const time = performance.now()
      setModulePulse(previous => ({ ...previous, [module]: time }))
    }
    function connect() {
      const backend = import.meta.env.DEV ? '127.0.0.1:8765' : location.host
      const ws = new WebSocket('ws://' + backend + '/ws' + (DESKTOP ? '?desktop=1' : ''))
      socket.current = ws
      let opened = false
      ws.onopen = () => { opened = true; setConnected(true); ws.send(JSON.stringify({ type: 'wz_status' })) }
      ws.onclose = () => {
        if (stopped) return
        if (opened) indicateFault()
        setConnected(false)
        clearBanter()
        setModel('checking')
        setLocalModels(null)
        setBrain(null)
        setMetrics({})
        setTrends({})
        setBusy(false)
        setReply('')
        setApproval(null)
        setShutdown(null)
        setVoiceSettings(null)
        clearTimeout(diktatTimer.current)
        setDiktat(null)
        setDiagnostics(null)
        setScreenshot(null)
        clearTimeout(wakeTimer)
        clearTimeout(scanTimer)
        clearTimeout(loadTimer)
        setLoadAlert(null)
        setModulePulse({})
        setModuleWork({})
        loadArmed = true
        setVisionStatus('checking')
        setScan(null)
        setWatched(null)
        setWindows([])
        setFacts([])
        setVault(null)
        setMemoryModel('checking')
        setMemoryError('')
        setMemoryResult(null)
        setAgenda(undefined)
        setPlayer(null)
        setVolume(null)
        setAssistantError('')
        setMcp(null)
        setDeepTask(previous => previous?.state === 'running' ? { ...previous, state: 'interrupted' } : previous)
        setAutonomous(previous => !previous || ['done', 'failed', 'blocked', 'cancelled'].includes(previous.phase)
          ? previous : { ...previous, phase: 'interrupted',
            history: [...previous.history, { phase: 'interrupted', detail: 'Die HUD-Verbindung wurde getrennt.' }] })
        setVoice(VOICE_IDLE)
        setSpeaker(undefined)
        setAudioRoute(null)
        setVoiceSettings(null)
        clearTimeout(diktatTimer.current)
        setDiktat(null)
        setWake(false)
        setLevel(0)
        setBands([])
        setTools(previous => previous.map(tool => tool.status === 'running' ? { ...tool, status: 'interrupted' } : tool))
        retry = setTimeout(connect, 1500)
      }
      ws.onmessage = ({ data }) => {
        const event = JSON.parse(data)
        if (event.type === 'error' || event.type.endsWith('_error') ||
            (event.type === 'tool' && event.status === 'failed') ||
            (['forge_state', 'evolve_state', 'autonomous_task', 'deep_task'].includes(event.type) &&
              (event.phase === 'failed' || event.state === 'failed')) ||
            (event.type === 'voice_settings' && event.error)) indicateFault()
        switch (event.type) {
          case 'banter':
            if ([1, 2, 3].includes(event.intensity)) {
              clearTimeout(banterTimer)
              setIrritation(event.intensity)
              banterTimer = setTimeout(clearBanter, 12500)
            }
            break
          case 'model':
            setModel(event.status)
            setLocalModels(event.local_models ?? null)
            setVisionStatus(event.vision ?? 'checking')
            setMemoryModel(event.memory ?? 'checking')
            break
          case 'brain_state':
            setBrain(event)
            if (event.attempting) setReply('')
            break
          case 'memory_facts': setFacts(event.items); break
          case 'memory_status': setVault(event); break
          case 'memory_error': setMemoryError(event.text); break
          case 'memory_result': setMemoryResult(event); setMemoryError(''); pulse('memory'); break
          case 'module_activity':
            setModuleWork(previous => {
              if (event.active) return { ...previous, [event.id]: event.module }
              const next = { ...previous }
              delete next[event.id]
              return next
            })
            pulse(event.module)
            break
          case 'assistant_state': setAgenda(event); setAssistantError(''); break
          case 'assistant_media': setPlayer(event); break
          case 'assistant_volume': setVolume(event); break
          case 'assistant_error': setAssistantError(event.text); break
          case 'mcp_state': setMcp(event); break
          case 'deep_task': setDeepTask(event); break
          case 'autonomous_task':
            setAutonomous(previous => ({
              ...event,
              history: [...(previous?.id === event.id ? previous.history : []), { phase: event.phase, detail: event.detail }].slice(-30),
            }))
            break
          case 'telemetry': {
            setMetrics(event)
            const series = { cpu: event.cpu, ram: event.ram?.percent }
            for (const [index, adapter] of (event.gpus ?? []).entries()) {
              series['gpu' + index] = adapter.percent
              if (adapter.total_mib > 0) series['vram' + index] = adapter.used_mib / adapter.total_mib * 100
            }
            setTrends(previous => Object.fromEntries(Object.entries(series)
              .filter(([, value]) => Number.isFinite(value))
              .map(([key, value]) => [key, [...(previous[key] || []).slice(-23), value]])))
            const cpu = event.cpu ?? 0
            const gpuLoad = Math.max(0, ...(event.gpus ?? []).map(item => item.percent ?? 0))
            if (loadArmed && Math.max(cpu, gpuLoad) >= 92) {
              setLoadAlert(cpu >= gpuLoad ? 'Hohe CPU-Last' : 'Hohe GPU-Last')
              loadArmed = false
              clearTimeout(loadTimer)
              loadTimer = setTimeout(() => setLoadAlert(null), 5200)
            } else if (Math.max(cpu, gpuLoad) <= 82) loadArmed = true
            break
          }
          case 'busy': setBusy(event.active); setReply(''); break
          case 'voice_state':
            setVoice(event)
            if (!['recording', 'conversation', 'speaking'].includes(event.phase) || event.paused || (event.phase === 'speaking' && event.muted)) {
              setLevel(0)
              setBands([])
            }
            break
          case 'startup_diagnostics': setDiagnostics(event); break
          case 'nothalt': setNotHalt(Boolean(event.aktiv)); break
          case 'diktat':
            clearTimeout(diktatTimer.current)
            setDiktat({ phase: event.phase, text: event.text ?? '', error: Boolean(event.error) })
            if (['fertig', 'leer', 'fehler'].includes(event.phase))
              diktatTimer.current = setTimeout(() => setDiktat(null), event.error ? 7000 : 3500)
            break
          case 'audio_state': setAudioRoute(event); break
          case 'workspace_library': setLibrary(event); break
          case 'studio_state':
            setStudio(event)
            if (!studioLoaded.current) {
              studioLoaded.current = true
              if (event.conversation) socket.current?.send(JSON.stringify({ type: 'studio_open', conversation: event.conversation }))
            }
            break
          case 'studio_conversations': setStudio(previous => previous && { ...previous, conversation: event.conversation, conversations: event.conversations }); break
          case 'studio_messages':
            setReply('')
            setMessages((event.messages ?? []).map(item => ({ ...item, sources: [] })))
            break
          case 'studio_notice':
            setStudioNotice({ text: event.text, error: Boolean(event.error) })
            if (event.error) setTranslation(previous => previous?.phase === 'working' ? null : previous)
            break
          case 'studio_translation': setTranslation(event); break
          case 'studio_mission': setMission(event); break
          case 'wz': mergeWz(event); break
          case 'studio_camera_result': setCamera(event); break
          case 'studio_upload': dispatchEvent(new CustomEvent('jarvis-upload', { detail: event })); break
          case 'studio_image_busy': setImageBusy(Boolean(event.active)); break
          case 'studio_image':
          case 'studio_refresh_hint': socket.current?.send(JSON.stringify({ type: 'studio_refresh' })); break
          case 'ui_navigate': navigate.current?.(event); break
          case 'viewer_command': setViewerCommand({ action: event.action, key: Date.now() }); break
          case 'studio_export':
            navigator.clipboard?.writeText(event.text).then(
              () => setStudioNotice({ text: 'Unterhaltung als Text in die Zwischenablage kopiert.' }),
              () => setStudioNotice({ text: 'Kopieren in die Zwischenablage nicht möglich.', error: true }))
            break
          case 'voice_speaker': setSpeaker(event.name ?? null); break
          case 'voice_settings': setVoiceSettings(event); break
          case 'voice_setup_finished': setReopenSetup(false); break
          case 'voice_calibration': setCalibration(event); break
          case 'voice_sample': setVoiceSample(event); break
          case 'shutdown_state': setShutdown(event.phase === 'closed' ? null : event); break
          case 'desktop_shutdown_ready': windowAction('exit'); break
          case 'desktop_restart_ready': windowAction('restart'); break
          case 'desktop_show': windowAction('show'); break
          case 'forge_notice': setForgeNotice(event.text); break
          case 'forge_route':
            setForgeRoute({ target: event.target, kind: event.kind ?? null })
            setForgeNotice('')
            // Kein Wechsel in die Werkstatt – das passiert nur, wenn der Nutzer es sagt („Öffne die Werkstatt“).
            break
          case 'baumeister_state': setBaumeister(event); break
          case 'abo_answering': setAboAnswering(event.name || null); break
          case 'sleep_state': setSleepMode(Boolean(event.active)); break
          case 'identity_state':
            setIdentity(current => ({ ...identityFrom(event, current), hasAppearance: true, loaded: true }))
            break
          case 'fehler_state': setFehler({ items: event.items ?? [], offen: event.offen ?? 0, schwelle: event.schwelle ?? 10, auto: event.auto, repairing: Boolean(event.repairing) }); break
          case 'lernen_state': setLernen({ eintraege: event.eintraege ?? [], wuensche: event.wuensche ?? [], vorbau: event.vorbau }); break
          case 'desktop_display': moveScreenRef.current?.(event.id); break
          case 'befehle_state': setBefehle(Array.isArray(event.items) ? event.items : []); break
          case 'befehl_result': setBefehlResult({ name: event.name, text: event.text, error: Boolean(event.error), key: Date.now() }); break
          case 'forge_state':
            if (event.phase === 'planning') {
              setForgeNotice('')
              setForgeRoute(previous => previous?.target === 'project' ? previous : { target: 'project', kind: null })
              setStudioNotice({ text: 'JARVIS baut im Hintergrund. Fortschritt: „Öffne die Werkstatt“.' })
            }
            setForge(previous => previous.id === event.id ? { ...previous, ...event } : event)
            break
          case 'forge_code':
            setForge(previous => {
              if (previous.id !== event.id) return previous
              const code = previous.code ?? {}
              return { ...previous, code: { ...code, [event.path]: (code[event.path] ?? '').slice(0, event.offset) + event.text } }
            })
            break
          case 'evolve_state':
            if (event.phase === 'planning') {
              setForgeNotice(''); setForgeRoute({ target: 'ability', kind: null })
              setStudioNotice({ text: 'JARVIS arbeitet im Hintergrund an sich selbst. Fortschritt: „Öffne die Werkstatt“.' })
            }
            if (event.phase === 'ready' && socket.current?.readyState === WebSocket.OPEN) socket.current.send(JSON.stringify({ type: 'befehle_list' }))
            setEvolve(event)
            break
          case 'wake_word_detected':
            setWake(true)
            clearTimeout(wakeTimer)
            wakeTimer = setTimeout(() => setWake(false), 850)
            break
          case 'voice_level':
            setLevel(Math.min(1, Math.max(0, event.level)))
            setBands(Array.isArray(event.bands) ? event.bands : [])
            break
          case 'voice_transcript': addMessage('user', event.text); break
          case 'voice_error': setVoiceError(event.text); addMessage('error', event.text); break
          case 'voice_conversation_ended':
            setLevel(0)
            setBands([])
            setVoice(previous => ({ ...previous, conversation: false, conversation_seconds: 0 }))
            break
          case 'vision_error': addMessage('error', event.text); break
          case 'vision_windows': setWindows(event.windows); break
          case 'vision_watch': setWatched(event.window); break
          case 'vision_preview':
            setScan(event)
            pulse('vision')
            sound('scan')
            clearTimeout(scanTimer)
            scanTimer = setTimeout(() => setScan(null), 6500)
            break
          case 'answer_delta': setReply(previous => previous + event.text); break
          case 'answer': setReply(''); addMessage('jarvis', event.text, event.sources); break
          case 'error': setReply(''); addMessage('error', event.text); setBusy(false); break
          case 'approval': setApproval(event); sound('approval'); break
          case 'approval_closed': setApproval(previous => previous?.id === event.id ? null : previous); break
          case 'approval_voice': setApprovalVoice(event.phase); break
          case 'curiosity_state': setCuriosity(event); break
          case 'ui_scale': setUiScale(event); break
          case 'screenshot': setScreenshot(event); sound('scan'); break
          case 'tool': {
            const module = operationModule(event.label)
            if (event.status === 'running') setReply('')
            if (module && ['running', 'done'].includes(event.status)) pulse(module)
            setTools(previous => previous.some(tool => tool.id === event.id)
              ? previous.map(tool => tool.id === event.id ? event : tool)
              : [event, ...previous].slice(0, 40))
            break
          }
        }
      }
    }
    connect()
    return () => { stopped = true; clearTimeout(retry); clearTimeout(wakeTimer); clearTimeout(scanTimer); clearTimeout(loadTimer); clearTimeout(errorTimer); clearTimeout(banterTimer); socket.current?.close() }
  }, [sound])

  useEffect(() => {
    try {
      const history = messages.map(message => message.sources
        ? { ...message, sources: message.sources.map(({ ref, path, location, url, title, date }) => ({ ref, path, location, url, title, date })) }
        : message)
      localStorage.setItem(STORAGE, JSON.stringify({ messages: history, tools }))
    } catch {}
  }, [messages, tools])
  useEffect(() => { if (log.current) log.current.scrollTop = log.current.scrollHeight }, [messages, reply, busy, screenshot, tab])

  function submit(text) {
    text = text.trim()
    if (!text || busy || !canChat || socket.current?.readyState !== WebSocket.OPEN) return
    socket.current.send(JSON.stringify({ type: 'chat', text }))
    addMessage('user', text)
    setBusy(true)
    setDraft('')
  }

  function decide(approved) {
    if (socket.current?.readyState === WebSocket.OPEN) {
      socket.current.send(JSON.stringify({ type: 'approval', id: approval.id, approved }))
    }
    setApproval(null)
  }

  const send = useCallback((type, data) => {
    if (socket.current?.readyState !== WebSocket.OPEN) return false
    if (type.startsWith('voice_')) setVoiceError('')
    if (type === 'voice_calibrate') setCalibration(null)
    socket.current.send(JSON.stringify({ type, ...data }))
    return true
  }, [])
  useEffect(() => {
    if (!DESKTOP) return
    let fallback
    const request = () => {
      clearTimeout(fallback)
      const sent = send('shutdown_request', {})
      // Falls das Backend nicht antwortet, bleibt die App trotzdem sicher beendbar.
      fallback = setTimeout(() => setShutdown(current => current ?? { phase: 'confirm', local: true }), sent ? 4000 : 0)
    }
    const openSettings = () => {
      setTab('settings')
      document.getElementById('tab-settings')?.focus()
    }
    window.addEventListener('jarvis:shutdown', request)
    window.addEventListener('jarvis:settings', openSettings)
    return () => {
      clearTimeout(fallback)
      window.removeEventListener('jarvis:shutdown', request)
      window.removeEventListener('jarvis:settings', openSettings)
    }
  }, [send])
  const shutdownSend = useCallback((type, data) => {
    if (shutdown?.local && type === 'shutdown_decision') {
      if (data.approved) {
        setShutdown({ phase: 'closing', local: true })
        windowAction('exit')
      } else setShutdown(null)
      return true
    }
    return send(type, data)
  }, [send, shutdown])
  useEffect(() => {
    if (!DESKTOP || !confirmedShutdown) return
    const timeout = setTimeout(() => windowAction('exit'), 9000)
    return () => clearTimeout(timeout)
  }, [confirmedShutdown])
  const sendVoice = useCallback((type, active) => send(type, { active }), [send])
  const currentPerson = voiceSettings?.people?.find(item => item.id === identity.person)
  const userLabel = (currentPerson?.anrede || currentPerson?.name || 'Sie').toUpperCase()
  const [favorites, setFavorites] = useState(loadFavorites)
  const lastInArea = useRef({})
  const currentKey = tab === 'settings' ? 'settings:' + settingsSection : tab === 'work' ? 'work:' + workSection
    : STUDIO_GROUPS[tab] ? tab + ':' + studioSection : tab + ':'
  const currentEntry = entryOf(currentKey) ?? MENU_ENTRIES.find(entry => entry.tab === tab) ?? MENU_ENTRIES[0]
  useEffect(() => { lastInArea.current[currentEntry.area] = currentEntry.key }, [currentEntry])
  const openEntry = entry => entry && navigate.current?.({ tab: entry.tab, section: entry.section ?? undefined })
  const openArea = area => {
    const entry = entryOf(lastInArea.current[area]) ?? MENU_ENTRIES.find(item => item.area === area)
    openEntry(entry)
    requestAnimationFrame(() => document.getElementById('area-' + area)?.focus())
  }
  const toggleFavorite = key => setFavorites(current => {
    const next = current.includes(key) ? current.filter(item => item !== key) : [...current, key].slice(-8)
    try { localStorage.setItem(FAVORITES_KEY, JSON.stringify(next)) } catch {}
    return next
  })
  const openTab = id => {
    setTab(id)
    if (STUDIO_GROUPS[id]) setStudioSection(current => STUDIO_GROUPS[id].includes(current) ? current : STUDIO_GROUPS[id][0])
    document.getElementById('tab-' + id)?.focus()
    if (id === 'voice') send('voice_settings_get', {})
  }
  useUiSprache(wz.ui, send)
  useEffect(() => {
    const go = event => navigate.current?.(event.detail)
    const data = event => mergeWz(event.detail)
    addEventListener('solaris:navigate', go)
    addEventListener('solaris:wz', data)
    return () => { removeEventListener('solaris:navigate', go); removeEventListener('solaris:wz', data) }
  }, [mergeWz])
  navigate.current = event => {
    if (!TABS.includes(event.tab)) return
    if (event.section && STUDIO_SECTIONS[event.section] && (event.tab === 'studio' || STUDIO_GROUPS[event.tab])) event = { ...event, tab: studioTab(event.section) }
    setTab(event.tab)
    if (STUDIO_GROUPS[event.tab] && !event.section) setStudioSection(current => STUDIO_GROUPS[event.tab].includes(current) ? current : STUDIO_GROUPS[event.tab][0])
    if (event.section) {
      if (STUDIO_GROUPS[event.tab] && STUDIO_SECTIONS[event.section]) setStudioSection(event.section)
      if (event.tab === 'work' && WORK_SECTIONS[event.section]) setWorkSection(event.section)
      if (event.tab === 'settings' && SETTINGS_SECTIONS[event.section]) setSettingsSection(event.section)
    }
    if (event.tab === 'voice') send('voice_settings_get', {})
    if (event.draft) setStudioDraft({ ...event.draft, key: Date.now() })
    if (typeof event.query === 'string') setStudioQuery({ text: event.query, key: Date.now() })
  }
  useEffect(() => {
    if (connected && DESKTOP) send('baumeister_get', {})
  }, [connected, send])
  useEffect(() => {
    if (connected) send('ui_tab', { tab })
  }, [tab, connected, send])
  useEffect(() => {
    if (DESKTOP && tab === 'work' && connected) send('workspace_library', {})
  }, [tab, connected, send])
  function useDraft(text) {
    setDraft(text.slice(0, 4000))
    requestAnimationFrame(() => input.current?.focus())
  }
  const controlAutonomous = action => {
    if (autonomous) send('autonomous_control', { id: autonomous.id, action })
  }
  const hand = useHandTracking({
    rotate(x, y) { if (!approval) rotation.current = { x, y } },
    swipe(direction) {
      if (approval) return
      sound('scan')
      setTab(current => TABS[(TABS.indexOf(current) + direction + TABS.length) % TABS.length])
    },
    pause: active => sendVoice('voice_pause', active),
  })
  const modelText = { ready: 'Modell bereit', offline: 'Ollama offline', missing: 'Modell fehlt', checking: 'Modell wird geprüft' }
  const canChat = model === 'ready' || Boolean(brain?.can_remote)
  const gpu = metrics.gpus?.[gpuIndex] ?? metrics.gpus?.[0]
  const vramPercent = gpu?.total_mib > 0 ? 100 * gpu.used_mib / gpu.total_mib : null
  const alarm = shutdown ? 'Abschaltung bestätigen' : approval ? 'Freigabe erforderlich'
    : errorAlert ? 'Fehler erkannt' : loadAlert
  const alarmKind = shutdown || approval ? 'critical' : errorAlert ? 'error' : loadAlert ? 'load' : undefined
  const activeModules = new Set([
    ...tools.filter(tool => tool.status === 'running').map(tool => operationModule(tool.label)).filter(Boolean),
    ...Object.values(moduleWork),
  ])
  const phase = voice.paused ? 'Ansage pausiert' : voice.phase === 'conversation' ? 'Folgegespräch' : voice.phase === 'recording' ? 'Mikrofon' :
    voice.phase === 'speaking' && !voice.muted ? 'JARVIS spricht' : irritation ? 'Leicht verstimmt' :
    curiosity?.learning ? 'Lernt im Ruhemodus' : connected ? 'Bereitschaft' : 'Offline'
  const learning = Boolean(curiosity?.learning)
  // Ruhemodus: zurück zur Startseite, das zuletzt Geöffnete bleibt als Knopf unter dem Auge
  const [resumeEntry, setResumeEntry] = useState(null)
  const [userIdle, setUserIdle] = useState(false)
  useEffect(() => {
    let timer
    const wake = () => { setUserIdle(false); clearTimeout(timer); timer = setTimeout(() => setUserIdle(true), 10 * 60 * 1000) }
    const events = ['pointerdown', 'keydown', 'wheel']
    events.forEach(name => addEventListener(name, wake, { passive: true }))
    wake()
    return () => { clearTimeout(timer); events.forEach(name => removeEventListener(name, wake)) }
  }, [])
  const resting = sleepMode || learning || (userIdle && !busy)
  const resumeRef = useRef(null)
  resumeRef.current = tab !== 'hud' ? currentEntry : null
  useEffect(() => {
    if (!resting || !resumeRef.current) return
    setResumeEntry(resumeRef.current)
    openTab('hud')
  }, [resting])
  const avatar = avatarPreferences(identity)
  const visualVoicePhase = voice.phase === 'speaking' && (voice.paused || voice.muted) ? 'idle' : voice.phase
  const voiceMode = audioMode(visualVoicePhase)
  const speaking = voiceMode === 'output'
  const keepReactorColors = Boolean(shutdown) || voiceMode !== 'idle'
  const showAlarmColor = alarm && !keepReactorColors
  const [, avatarColor, avatarHighlight] = showAlarmColor ? REACTOR_ALARM_COLORS : palette
  const voicePalette = showAlarmColor ? REACTOR_ALARM_COLORS : restingVoiceColors(palette)
  const [voiceHighlight, voiceAccent] = speaking ? SPEECH_COLORS : [voicePalette[0], avatarColor]
  const avatarProps = {
    design: avatar.avatar, level: Math.max(level, wake ? .55 : 0), phase, learning, speaking,
    color: avatarColor, highlight: avatarHighlight, motion: avatar.avatar_bewegung, image: avatarImage(identity),
  }
  signals.current = { wake, level, bands, phase: visualVoicePhase, active: busy, alarm, alarmKind, irritation: alarm ? 0 : irritation, scan: Boolean(scan) || learning, learning, pointer, voicePalette, keepReactorColors }
  const studioActive = Boolean(studio) && (studio.mode !== 'chat' || studio.preset !== 'jarvis') && (studio.scope === 'global' || tab === 'studio')
  const studioMode = studioActive ? studio.modes.find(item => item.id === studio.mode) : null
  const studioPreset = studioActive ? studio.presets.find(item => item.id === studio.preset) : null
  const abo = studio?.settings?.antwort_abo || null
  const aboLabel = abo ? (abo === 'claude' ? 'Claude (Abo) antwortet' : 'Codex (Abo) antwortet') : null
  const modeLabel = [studioActive && studio.mode !== 'chat' && studioMode?.label, studioActive && studio.preset !== 'jarvis' && studioPreset?.name, aboLabel]
    .filter(Boolean).join(' · ') || null
  signals.current.themeColor = activeColor
  signals.current.themeOverride = identity.akzentfarbe
  const reactor = <ReactorPanel reactorDesign={activeReactorDesign} onChooseDesign={() => setReactorPicker(true)}
    expanded={reactorExpanded} onToggleSize={tab !== 'hud' ? () => setReactorExpanded(value => !value) : undefined}
    paused={Boolean(shutdown)} displayTarget={bootDisplay} onDisplayReady={setBootPainted} modeLabel={modeLabel} rotation={rotation} signals={signals} bands={bands} phase={phase}
    modulePulse={modulePulse} activeModules={activeModules} openModule={module => {
      if (module === 'memory') return openTab('memory')
      if (module === 'vision') return openTab('vision')
      useDraft('Recherchiere im Web: ')
    }}
    resume={tab === 'hud' && resumeEntry ? { label: resumeEntry.label, area: resumeEntry.areaLabel,
      open: () => { openEntry(resumeEntry); setResumeEntry(null) } } : null}
    busy={busy} alarm={alarm} sound={sound} showViewer={() => openTab('blueprint')} />
  const telemetry = <section className="panel telemetry">
      <div className="panel-caption"><h2>Telemetrie</h2><span className="bracket">{connected ? 'LIVE' : 'OFFLINE'}</span></div>
      <div className="meter-grid grid grid-cols-2 gap-3">
        <Meter label="CPU" samples={trends.cpu} percent={metrics.cpu} detail="Prozessorauslastung" />
        <Meter label="RAM" samples={trends.ram} percent={metrics.ram?.percent} detail={metrics.ram ? <><AnimatedValue value={metrics.ram.used_gib} digits={2} /> / {metrics.ram.total_gib} GiB</> : 'Arbeitsspeicher'} />
        <Meter label="GPU" samples={trends['gpu' + gpuIndex]} percent={gpu?.percent} detail={gpu?.name || 'Keine Messwerte'} gold />
        <Meter label="VRAM" samples={trends['vram' + gpuIndex]} percent={vramPercent} detail={gpu?.used_mib != null ? <><AnimatedValue value={gpu.used_mib / 1024} digits={2} />{gpu.total_mib ? ` / ${(gpu.total_mib / 1024).toFixed(2).replace('.', ',')}` : ''} GiB</> : 'Keine Messwerte'} gold />
      </div>
      {metrics.gpus?.length > 1 && <label className="adapter">Grafikadapter <select value={metrics.gpus[gpuIndex] ? gpuIndex : 0} onChange={event => setGpuIndex(Number(event.target.value))}>
        {metrics.gpus.map((item, index) => <option value={index} key={index}>{item.name}</option>)}
      </select></label>}
    </section>
  const startReport = <section className="start-diagnose">
    <p className="studio-empty">{!diagnostics || diagnostics.phase === 'disabled' ? 'Beim letzten Start wurde keine Diagnose ausgeführt.' : diagnostics.repairs?.length
      ? 'Beim Start wurde ein Fehler gefunden und automatisch repariert.' : {
        ready: 'Beim Start war alles in Ordnung.', attention: 'Beim Start gab es Hinweise – siehe unten.', checking: 'Die Startdiagnose läuft gerade …',
        repairing: 'Ein Fehler wird gerade analysiert …' }[diagnostics.phase]}</p>
    {diagnostics && diagnostics.phase !== 'disabled' && <div className="startup-report-body">
          {!!diagnostics.checks?.length && <ul>{diagnostics.checks.map(item =>
            <li key={item.text}>{item.ok ? 'Bereit' : 'Prüfen'} · {item.text}</li>)}</ul>}
          {diagnostics.notes?.map(note => <p key={note}>{note}</p>)}
          {diagnostics.repairs?.map(repair => <p key={repair.checkpoint}>{repair.text} Git {repair.checkpoint}</p>)}
          {evolve.undo && diagnostics.undo && DESKTOP && <button className="secondary" onClick={() => send('evolve_undo', {})}>Upgrade rückgängig machen</button>}
          {wz.update?.verfuegbar && <p>Update auf Version {wz.update.neu} verfügbar ·{' '}
            <button type="button" className="text-button" onClick={() => mergeWz({ bereich: 'update', fenster: true })}>Anzeigen</button></p>}
        </div>}
  </section>
  const optical = <OpticalSensor status={visionStatus} scan={scan} watched={watched} windows={windows} connected={connected}
      busy={busy} ready={model === 'ready'} send={send} submit={submit} />
  const modulInhalt = <>
            <div className="module-right">
              <div id="panel-vision" role="tabpanel" aria-labelledby="tab-vision" hidden={tab !== 'vision'}>
                {tab === 'vision' && optical}
              </div>
              <div id="panel-studio" role="tabpanel" aria-labelledby={'tab-' + tab} hidden={!STUDIO_GROUPS[tab]}>
                {STUDIO_GROUPS[tab] && <StudioPanel section={studioSection} studio={studio} send={send} busy={busy}
                  notice={studioNotice} notify={setStudioNotice} active={studioActive} draft={studioDraft} query={studioQuery} translation={translation} mission={mission} imageBusy={imageBusy} camera={camera} onOpened={() => {}} wz={wz} />}
                {tab === 'syscore' && studioSection === 'startdiagnose' && startReport}
              </div>
              {tab === 'welt' && <div id="panel-welt" role="tabpanel">
                <Welt daten={wz.welt} send={send} />
              </div>}
              {tab === 'ablaeufe' && <div id="panel-ablaeufe" role="tabpanel">
                <AblaufStudio daten={wz.ablauf} agenten={wz.agenten?.liste ?? []} send={send} notHalt={notHalt} />
              </div>}
              <div id="panel-work" role="tabpanel" aria-labelledby="tab-work" hidden={tab !== 'work'}>
                <WorkspacePanel section={workSection} library={library} connected={connected} messages={messages} useDraft={useDraft} />
              </div>
              <div id="panel-settings" role="tabpanel" aria-labelledby="tab-settings" hidden={tab !== 'settings'}>
                <section className="panel" aria-label={SETTINGS_SECTIONS[settingsSection]}>
                  <div className="panel-caption"><h2>{SETTINGS_SECTIONS[settingsSection]}</h2></div>
                  <div className="module-body settings-group">
                    {settingsSection === 'model' && <BrainControls brain={brain} connected={connected} busy={busy}
                      localStatus={modelText[model]} models={localModels} onSelect={mode => send('brain_select', { mode })} />}
                    {settingsSection === 'audio' && <>
                        <AudioSettings state={audioRoute} send={send} />
                      <div className="hud-switches">
                        <VoiceProfile settings={voiceSettings} send={send} />
                        <Readout settings={voiceSettings} send={send} />
                        <button type="button" className="secondary" disabled={!voiceSettings || voice.muted}
                          onClick={() => send('voice_preview', { profile: voiceSettings.profile })}>Aktive Stimme anhören</button>
                        {DESKTOP && <button type="button" className="secondary" disabled={!voiceSettings}
                          onClick={() => setReopenSetup(true)}>Sprache einrichten</button>}
                        <button type="button" className="secondary" onClick={() => openTab('voice')}>Stimmprobe & Voice-Lock</button>
                      </div>
                    </>}
                    {settingsSection === 'update' && <UpdatePanel wz={wz} send={send} />}
                    {settingsSection === 'appearance' && <>
                      <AppearanceColor key={identity.akzentfarbe ?? accent} selected={identity.akzentfarbe} color={accent}
                        disabled={!connected || !identity.loaded || !identity.chosen} onSelect={color => {
                          if (send('identity_set', { akzentfarbe: color })) {
                            setIdentity(current => ({ ...current, akzentfarbe: color }))
                          }
                        }} />
                      <AppearanceBackground selected={identity.hintergrund ?? 'stadt'} disabled={!connected || !identity.loaded || !identity.chosen}
                        onSelect={id => {
                          if (send('identity_set', { hintergrund: id })) setIdentity(current => ({ ...current, hintergrund: id }))
                        }} />
                      <button type="button" className="secondary" disabled={!connected || !identity.loaded}
                        onClick={() => setAvatarDialog(true)}>Gesicht ändern …</button>
                      <button type="button" className="secondary" onClick={() => setReactorPicker(true)}>Hologramm-Design …</button>
                      {DESKTOP && <div className="hud-switches">
                        <ScreenPicker screens={screens} onMove={moveScreen} />
                        <button type="button" className="secondary" onClick={openNamePicker}>Name des Assistenten ändern …</button>
                        {autoZoom && <button type="button" className="secondary" role="switch" aria-checked={autoZoom.enabled}
                          title="Auf Bildschirmen mit höherer Auflösung (z. B. 4K-Fernseher) vergrößert JARVIS sich automatisch, damit er gleich groß wirkt."
                          onClick={async () => setAutoZoom(await window.pywebview?.api?.autozoom?.(!autoZoom.enabled))}>
                          <span className={'led ' + (autoZoom.enabled ? 'online' : '')} aria-hidden="true" />
                          Größe an Bildschirm anpassen{autoZoom.enabled && autoZoom.zoom > 1.01 ? ` (gerade ${Math.round(autoZoom.zoom * 100)} %)` : ''}
                        </button>}
                        <p className="hand-status">Du kannst auch sagen: „Jarvis, wechsel auf den Fernseher“, „… auf den linken Bildschirm“, „… auf Monitor 2“
                          oder fragen „Auf welchem Bildschirm bist du?“</p>
                      </div>}
                      <div className="hud-switches">
                        {DESKTOP && <label className="voice-profile"><span>Größe der Oberfläche</span>
                          <select value={String(uiScale?.scale ?? 1.25)} disabled={!uiScale || uiScale.restart}
                            onChange={event => send('ui_scale_set', { scale: Number(event.target.value) })}>
                            {[[1, '100 %'], [1.15, '115 %'], [1.25, '125 % (Standard)'], [1.4, '140 %'], [1.6, '160 %'], [1.8, '180 %']].map(([value, label]) =>
                              <option key={value} value={String(value)}>{label}</option>)}
                          </select>
                        </label>}
                        {uiScale?.restart && <p className="hand-status" role="status">JARVIS startet neu, um die neue Größe zu übernehmen …</p>}
                        <button type="button" className="secondary" role="switch" aria-checked={Boolean(curiosity?.enabled)} disabled={!curiosity}
                          title="Lernt im Ruhemodus selbstständig aus öffentlichen Quellen und speichert belegte Erkenntnisse im Gedächtnis."
                          onClick={() => send('curiosity_set', { active: !curiosity?.enabled })}>
                          <span className={'led ' + (curiosity?.enabled ? 'online' : '')} aria-hidden="true" />Selbstständig lernen (Ruhemodus)
                        </button>
                        {curiosity?.enabled && <p className="hand-status" role="status">
                          {curiosity.learning ? `Lernt gerade${curiosity.topic ? ': ' + curiosity.topic : ' …'}` : `Heute gelernt: ${curiosity.today} / ${curiosity.limit}`}
                          {!curiosity.learning && curiosity.recent?.[0] && ` · zuletzt: ${curiosity.recent[0].topic}`}
                        </p>}
                        <button type="button" className="secondary" role="switch" aria-checked={hudAudio} data-hud-audio onClick={toggleHudAudio}>
                          <span className={'led ' + (hudAudio ? 'online' : '')} aria-hidden="true" />HUD Audio
                        </button>
                        <button type="button" className="secondary" role="switch" aria-checked={['loading', 'on'].includes(hand.state)} onClick={hand.toggle}>
                          <span className={'led ' + (hand.state === 'on' ? 'online' : '')} aria-hidden="true" />Hand-Tracking (Webcam)
                        </button>
                      </div>
                      {hand.message && <p className="hand-status" role="status">{hand.message}
                        {hand.state === 'on' && ' Pinch-Ziehen · Wischen · Handfläche halten'}</p>}
                        <div className="hud-switches">
                          <button type="button" className="secondary" onClick={() => openTab('mcp')}>MCP-Erweiterungen</button>
                          <button type="button" className="secondary" onClick={() => openTab('memory')}>Gedächtnis & Dokumente</button>
                          <button type="button" className="secondary" onClick={() => openTab('routines')}>Routinen verwalten</button>
                        </div>
                    </>}
                  </div>
                </section>
              </div>
              <div id="panel-routines" role="tabpanel" aria-labelledby="tab-routines" hidden={tab !== 'routines'}>
                <EverydayWidgets state={agenda} player={player} volume={volume} connected={connected} busy={busy}
                  error={assistantError} send={send} />
                <section className="panel activity">
                  <div className="panel-caption"><h2>Befehls-Historie</h2>{tools.length > 0 && <span className="bracket">{tools.length}</span>}</div>
                  {tools.length ? <ol>{tools.map(tool => <li key={tool.id}><span>{tool.label}</span><strong className={tool.status}>{LABELS[tool.status]}</strong></li>)}</ol> : <p className="empty-activity">Tool-Aktionen erscheinen hier.</p>}
                  {(messages.length > 0 || tools.length > 0) && <button type="button" className="text-button clear" disabled={busy} onClick={() => { setMessages([]); setTools([]); setScreenshot(null); socket.current?.close() }}>Verlauf leeren</button>}
                </section>
              </div>
              <div id="panel-blueprint" role="tabpanel" aria-labelledby="tab-blueprint" hidden={tab !== 'blueprint'}>
                {tab === 'blueprint' && <BlueprintPanel file={blueprint} setFile={setBlueprint} rotation={rotation} signals={signals} sound={sound} command={viewerCommand} />}
              </div>
              <div id="panel-memory" role="tabpanel" aria-labelledby="tab-memory" hidden={tab !== 'memory'}>
                {tab === 'memory' && <MemoryPanel connected={connected} ready={memoryModel} facts={facts}
                  status={vault} error={memoryError} result={memoryResult} send={send} />}
              </div>
              <div id="panel-mcp" role="tabpanel" aria-labelledby="tab-mcp" hidden={tab !== 'mcp'}>
                {tab === 'mcp' && <McpExtensions state={mcp} connected={connected} send={send} />}
              </div>
              <div id="panel-voice" role="tabpanel" aria-labelledby="tab-voice" hidden={tab !== 'voice'}>
                {tab === 'voice' && <VoiceSettings settings={voiceSettings} voice={voice} send={send} sample={voiceSample} identity={identity} studio={studio} />}
              </div>
              <div id="panel-forge" role="tabpanel" aria-labelledby="tab-forge" hidden={tab !== 'forge'}>
                {tab === 'forge' && <ForgePanel forge={forge} evolve={evolve} notice={forgeNotice} connected={connected} desktop={DESKTOP} send={send}
                  route={forgeRoute} befehle={befehle} befehlResult={befehlResult} studio={studio} baumeister={baumeister} lernen={lernen} fehler={fehler} />}
              </div>
            </div>
  </>
  const dialoge = <>
      <CommandSearch open={searchOpen} onClose={() => { setSearchOpen(false); requestAnimationFrame(() => input.current?.focus()) }}
        onPick={entry => navigate.current?.({ tab: entry.tab, section: entry.section })} name={identity?.name || 'Solaris'}
        onAsk={text => { setDraft(text); requestAnimationFrame(() => input.current?.focus()) }}
        onWish={text => { send('wunsch_add', { text: text.length >= 6 ? text : 'Neue Funktion: ' + text }); setStudioNotice({ text: 'Auf die Wunschliste gesetzt. Unter System › Forge „Jetzt vorbereiten“ – Solaris baut und testet es, du gibst es frei.' }) }} />
      {false && <BootSequence connected={connected} ready={showAppearance} name={identity.name} reactorDesign={activeReactorDesign}
        palette={palette} displayRef={setBootDisplay} painted={bootPainted} />}
      {DESKTOP && voiceSettings && diagnostics && !['checking'].includes(diagnostics.phase) && (!voiceSettings.setup_completed || reopenSetup) && <VoiceOnboarding identity={identity} audioRoute={audioRoute} settings={voiceSettings}
        calibration={calibration} sample={voiceSample} voice={voice} voiceError={voiceError} send={send} rotation={rotation} signals={signals}
        sound={sound} reactorDesign={activeReactorDesign} />}
      {connected && identity.loaded && (namePicker || !identity.chosen) && <NamePicker identity={identity} send={send} first={!identity.chosen} onClose={() => setNamePicker(false)}
        person={currentPerson?.anrede || currentPerson?.name || ''} reactorDesign={reactorDesign}
        onSaveReactor={saveReactorDesign} onPreview={setDesignPreview} />}
      {avatarDialog && <AvatarDialog identity={identity} palette={palette} onClose={() => setAvatarDialog(false)}
        onSave={values => {
          const sent = send('identity_set', values)
          if (sent) setAvatarDialog(false)
          return sent
        }} />}
      {reactorPicker && <ReactorDesignPicker value={reactorDesign} color={configuredColor} customColor={identity.akzentfarbe} onSave={saveReactorDesign} onClose={() => setReactorPicker(false)} />}
      {shutdown && <ShutdownConfirm status={shutdown} send={shutdownSend} rotation={rotation} signals={signals}
        sound={sound} reactorDesign={activeReactorDesign}
        avatar={avatar.avatar_groesse !== 'aus' && <AssistantAvatar {...avatarProps} placement="ecke" />} />}
      {approval && <Approval key={approval.id} request={approval} decide={decide} voicePhase={approvalVoice}
        autonomousControl={autonomous && approval.label.startsWith('Autonomous Task · ') ? controlAutonomous : undefined} />}
  </>
  // Nur noch die neue Oberfläche (Zentrale + Seiten); die klassische Ansicht ist nicht mehr erreichbar.
  const oberflaeche = 'zentrale'
  // Was früher nur die klassische Kopfleiste hatte: Startdiagnose-Hinweis und Personenwahl
  const kopfZusatz = <>
    {diagnostics && ['checking', 'repairing', 'attention'].includes(diagnostics.phase) && <button type="button" className="zj-knopf zj-leer zj-klein zj-diagnose"
      data-phase={diagnostics.phase} onClick={() => navigate.current?.({ tab: 'studio', section: 'startdiagnose' })}>
      {{ checking: 'Startdiagnose läuft …', repairing: 'Analysiere Fehler …', attention: '⚠ Startdiagnose · Hinweise' }[diagnostics.phase]}</button>}
    <PersonPicker people={voiceSettings?.people} person={identity.person} onPick={person => send('person_select', { person })} />
  </>
  const zjDialoge = <>{dialoge}<UpdateFenster wz={wz} send={send} /><NoticeOverlay notices={agenda?.notices} send={send} /></>
  const fensterProps = { desktop: DESKTOP, windowAction, startWindowDrag, resizeEdges: <ResizeEdges /> }
  // Grundfarbe der neuen Oberfläche: selbst gewählte Designfarbe (System › Aussehen), sonst kräftiges Cyan – nie grau
  const zjAkzent = farbig(identity.akzentfarbe) ? identity.akzentfarbe : '#36d6ff'
  if (oberflaeche === 'zentrale' && tab !== 'hud') {
    const bereiche = AREAS.filter(([id]) => id !== 'start').map(([id, label]) =>
      ({ id, label, eintraege: MENU_ENTRIES.filter(entry => entry.area === id) }))
    return <Seite name={identity.name} logo={<AssistantLogo id={identity.logo} name={identity.name} color={accent} size={38} />}
      akzent={zjAkzent} bereiche={bereiche} aktuell={currentEntry} onOeffnen={openEntry} onZentrale={() => openTab('hud')}
      inhalt={modulInhalt} breit={tab === 'ablaeufe' || tab === 'welt'} notice={studioNotice} notHalt={notHalt} version={wz?.update?.aktuell} {...fensterProps}
      kopfZusatz={kopfZusatz} dialoge={zjDialoge} />
  }
  if (oberflaeche === 'zentrale' && tab === 'hud') {
    const kernAnsicht = studio?.settings?.kern_ansicht ?? 'auge'
    return <Zentrale auge={kernAnsicht === 'auge' ? reactor : null} kernAnsicht={kernAnsicht}
      onKernAnsicht={wert => send('studio_settings', { settings: { ...studio?.settings, kern_ansicht: wert } })} avatar={avatar.avatar_groesse !== 'aus' ? <AssistantAvatar {...avatarProps} placement="kopf" /> : null} name={identity.name} logo={<AssistantLogo id={identity.logo} name={identity.name} color={accent} size={26} />} akzent={zjAkzent} connected={connected} canChat={canChat} modelText={modelText[model] ?? ''}
      lokal={!brain?.active || brain.active === 'ollama'} messages={messages} reply={reply} busy={busy} approval={approval}
      userLabel={userLabel} draft={draft} setDraft={setDraft} submit={submit} voice={voice} level={level} sendVoice={sendVoice}
      metrics={metrics} facts={facts} notHalt={notHalt} schlaf={sleepMode} diktat={diktat} notice={studioNotice} send={send}
      onNavigate={ziel => navigate.current?.(ziel)} onSuche={() => setSearchOpen(true)}
      onFarbe={() => navigate.current?.({ tab: 'settings', section: 'appearance' })}
      onNotHalt={() => send('nothalt', { aktiv: !notHalt })} desktop={DESKTOP} windowAction={windowAction}
      startWindowDrag={startWindowDrag} resizeEdges={<ResizeEdges />}
      kopfZusatz={kopfZusatz} dialoge={zjDialoge} />
  }
  return (
    <main ref={workspace} className="shell flight-deck"
      style={{ '--dialog-font': studio?.settings?.font ?? 1, '--voice-accent': voiceAccent, '--voice-highlight': voiceHighlight }}
      data-tab={tab} data-native={DESKTOP} data-voice={voiceMode} data-alarm={alarmKind} data-irritation={!alarm && irritation || undefined}>
      <ResizeEdges />
      <header className="window-bar" onMouseDown={e => (e.target === e.currentTarget || e.target.closest('.window-title')) && startWindowDrag(e)}
        onDoubleClick={e => DESKTOP && e.target === e.currentTarget && windowAction('maximize')}>
        <div className="window-title" onDoubleClick={DESKTOP ? () => windowAction('maximize') : undefined}>
          <div className="flight-brand"><AssistantLogo id={identity.logo} name={identity.name} color={accent} /><span>{identity.chosen ? identity.name.toUpperCase().split('').join('.') + '.' : 'ASSISTENT'}</span></div>
        </div>
        {notHalt && <span className="nothalt-banner" role="status">⛔ Not-Halt aktiv · Automatik pausiert</span>}
        {diktat && <span className="diktat-anzeige" role="status" data-phase={diktat.phase} data-error={diktat.error || undefined}
          title={diktat.text || undefined}>
          {{ aufnahme: '🎙 Diktat – sprich jetzt …', erkennen: '✎ Diktat wird erkannt …', fertig: diktat.error ? '⚠ ' + diktat.text : '✓ Diktat: ' + diktat.text,
            leer: diktat.text || 'Diktat: nichts aufgenommen', fehler: '⚠ ' + diktat.text }[diktat.phase] ?? ''}</span>}
        <span className="workspace-status" role="status"><i data-connected={connected} aria-hidden="true" />{connected ? 'Lokal verbunden' : 'Verbindung wird aufgebaut'}</span>
      {diagnostics && ['checking', 'repairing', 'attention'].includes(diagnostics.phase) && <button type="button" className="startup-chip secondary"
        data-phase={diagnostics.phase} onClick={() => navigate.current?.({ tab: 'studio', section: 'startdiagnose' })}>
        {{ checking: 'Startdiagnose läuft …', repairing: 'Analysiere Fehler …', attention: '⚠ Startdiagnose · Hinweise' }[diagnostics.phase]}</button>}
      <UpdateFenster wz={wz} send={send} />
        <PersonPicker people={voiceSettings?.people} person={identity.person} onPick={person => send('person_select', { person })} />
        {DESKTOP && <ScreenPicker screens={screens} onMove={moveScreen} compact />}
        {DESKTOP && <div className="window-buttons">
          <button type="button" className="hud-standby" onClick={() => {
            workspace.current?.classList.add('hud-hiding')
            setTimeout(() => { windowAction('hide'); workspace.current?.classList.remove('hud-hiding') }, 160)
          }}>Ein-/Ausblenden (HUD)</button>
          <button type="button" onClick={() => windowAction('minimize')} aria-label="Minimieren" title="Minimieren">─</button>
          <button type="button" onClick={() => windowAction('maximize')} aria-label="Maximieren oder wiederherstellen" title="Maximieren oder wiederherstellen">□</button>
          <button type="button" onClick={() => windowAction('close')} className="shutdown-button" aria-label="Abschalten / Beenden" title="Abschalten / Beenden">×</button>
        </div>}
      </header>
      <div className="workspace">
      <div className="workspace-main v1-grid" data-active-tab={tab} data-rail={railCompact ? 'compact' : 'full'}>
      <header className="topbar">
        <h1 className={tab === 'hud' ? 'sr-only' : undefined}>{tab === 'hud' ? 'Einsatzkonsole' : currentEntry.areaLabel + ' › ' + currentEntry.label}</h1>
        <div className="flight-status">
          <span className="flight-status-light" data-online={connected} aria-hidden="true" />
          <span>{connected ? 'System online' : 'Systemstart'}</span>
        </div>
        <LocalClock />
        <div className="cockpit-header-tools">
        <div className="header-controls">
          <button type="button" className="secondary v2-menu-button" aria-expanded={menuOpen} aria-controls="v2-menu"
            onClick={() => setMenuOpen(value => !value)} title="Alle Bereiche anzeigen">{menuOpen ? '✕ Menü' : '☰ Menü'}</button>
          {(studio?.settings?.oberflaeche ?? 'zentrale') !== 'zentrale' && <button type="button" className="secondary" disabled={!connected}
            onClick={() => { send('studio_settings', { settings: { ...studio?.settings, oberflaeche: 'zentrale' } }); openTab('hud') }}
            title="Neue Zentrale als Startseite verwenden">◎ Zentrale</button>}
          <button type="button" className="secondary nothalt-button" data-aktiv={notHalt || undefined} disabled={!connected}
            onClick={() => send('nothalt', { aktiv: !notHalt })}
            title={!connected ? 'Keine Verbindung zu Solaris – Not-Halt gerade nicht möglich' : notHalt ? 'Automatik wieder freigeben (auch per Sprache: „Not-Halt aufheben“)' : 'Alles Automatische sofort anhalten (auch per Sprache: „Not-Halt“ oder „Alles stopp“)'}>
            {notHalt ? '▶ Not-Halt aufheben' : '⛔ Not-Halt'}</button>
          <button type="button" className="secondary brain-header" onClick={() => { setSettingsSection('model'); openTab('settings') }}>{{ ollama: 'OLLAMA LOCAL', gemini: 'GEMINI FREE', groq: 'GROQ SPEED', openrouter: 'OPENROUTER FREE' }[brain?.active] ?? 'OLLAMA LOCAL'}</button>
          <AudioRoute state={audioRoute} send={send} />
          <VoiceControls voice={voice} speaker={speaker} connected={connected} ready={canChat || Boolean(brain?.available.length)}
            busy={busy} approval={approval} send={sendVoice} sleep={sleepMode} />
          <button type="button" className="secondary v1-search-button" onClick={() => setSearchOpen(true)}
            aria-keyshortcuts="Control+K" title="Bereich suchen (Strg+K)">Suchen <kbd>Strg+K</kbd></button>
          <button type="button" className="secondary header-settings" onClick={() => openTab('settings')}
            aria-label="Einstellungen öffnen" title="Einstellungen"><DeckIcon name="settings" /></button>
        </div>
        </div>
      </header>

      {menuOpen && <div className="v2-backdrop" aria-hidden="true" onClick={() => setMenuOpen(false)} />}
      <nav className="v1-rail" id="v2-menu" aria-label="JARVIS Bereiche" data-open={menuOpen || undefined}
        onClick={event => { if (event.target.closest?.('.v1-sub, .v1-favorite, [role=tab]')) setMenuOpen(false) }}>
        <div className="v1-rail-head">
          <div className="visor-voice-pod">
            {avatar.avatar_groesse === 'klein_ecke' && <AssistantAvatar {...avatarProps} placement="ecke" />}
            <VoiceScope signals={signals} phase={phase} />
          </div>
          <button type="button" className="v1-rail-toggle" aria-expanded={!allClosed}
            onClick={() => setClosedAreas(allClosed ? [] : FOLD_AREAS)}
            aria-label={allClosed ? 'Alle Unterpunkte aufklappen' : 'Alle Unterpunkte zuklappen'}
            title={allClosed ? 'Alle Unterpunkte aufklappen' : 'Alle Unterpunkte zuklappen'}>{allClosed ? '▾' : '▴'}</button>
        </div>
        <div className="hud-tabs v1-tabs" role="tablist" aria-orientation="vertical" aria-label="JARVIS Bereiche"
          onKeyDown={event => {
            if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End'].includes(event.key)) return
            event.preventDefault()
            const index = AREA_ORDER.indexOf(currentEntry.area)
            const next = event.key === 'Home' ? AREA_ORDER[0] : event.key === 'End' ? AREA_ORDER.at(-1) :
              AREA_ORDER[(index + (['ArrowRight', 'ArrowDown'].includes(event.key) ? 1 : -1) + AREA_ORDER.length) % AREA_ORDER.length]
            openArea(next)
          }}>
          {AREAS.map(([area, label, icon]) => <React.Fragment key={area}>
            <div className="v1-group" role="presentation" data-open={area !== 'start' && !closedAreas.includes(area) || undefined}>
              <div className="v1-area-row">
                <button type="button" role="tab" id={'area-' + area} data-icon={icon} aria-selected={currentEntry.area === area} title={label}
                  aria-controls="v1-module" tabIndex={currentEntry.area === area ? 0 : -1} onClick={() => openArea(area)}>
                  <div className="deck-nav-icon"><DeckIcon name={icon} /></div><span>{area === 'start' ? '⌂ Start' : label}</span>
                  {area !== 'start' && <em className="v1-count">{MENU_ENTRIES.filter(entry => entry.area === area).length}</em>}</button>
                {area !== 'start' && <button type="button" className="v1-fold" tabIndex={-1} aria-expanded={!closedAreas.includes(area)}
                  title={closedAreas.includes(area) ? label + ' aufklappen' : label + ' zuklappen'} onClick={() => toggleArea(area)}>
                  {closedAreas.includes(area) ? '▸' : '▾'}</button>}
              </div>
              {area !== 'start' && !closedAreas.includes(area) && <div className="v1-subs" role="presentation">
                {MENU_ENTRIES.filter(entry => entry.area === area).map(entry => <button key={entry.key} type="button" className="v1-sub"
                  tabIndex={-1} title={label + ' › ' + entry.label} aria-current={currentKey === entry.key ? 'page' : undefined}
                  onClick={() => openEntry(entry)}><span>{favorites.includes(entry.key) ? '★ ' : ''}{entry.label}</span></button>)}
              </div>}
            </div>
            {area === 'start' && favorites.length > 0 && <div className="v1-group v1-favorites" role="presentation">
              <span className="v1-group-title" aria-hidden="true">Favoriten</span>
              {favorites.map(entryOf).filter(Boolean).map(entry => <button key={entry.key} type="button" className="v1-favorite"
                tabIndex={-1} title={entry.areaLabel + ' › ' + entry.label} aria-current={currentKey === entry.key ? 'page' : undefined}
                onClick={() => openEntry(entry)}>
                <div className="deck-nav-icon"><DeckIcon name={entry.icon} /></div><span>{entry.label}</span></button>)}
            </div>}
          </React.Fragment>)}
        </div>
      </nav>

      <section className="v1-center" data-home={tab === 'hud' || undefined} data-reactor-expanded={reactorExpanded || undefined} aria-label="Arbeitsfläche">
        {avatar.avatar_groesse === 'gross_mitte' && <AssistantAvatar {...avatarProps} placement="mitte" />}
        <div id="panel-hud" role="tabpanel" aria-labelledby="tab-hud" className="dashboard v1-stage">{reactor}</div>
        <div id="v1-module" className="v1-module" hidden={tab === 'hud'}>
          {currentEntry.area !== 'start' && <div className="v1-submenu" role="toolbar" aria-label={currentEntry.areaLabel + ' – Unterpunkte'}>
            {MENU_ENTRIES.filter(entry => entry.area === currentEntry.area).map(entry =>
              <button key={entry.key} type="button" className="secondary" aria-pressed={entry.key === currentEntry.key}
                onClick={() => openEntry(entry)}>{favorites.includes(entry.key) && <span aria-hidden="true">★ </span>}{entry.label}</button>)}
            <button type="button" className="text-button v1-pin" aria-pressed={favorites.includes(currentEntry.key)}
              title={favorites.includes(currentEntry.key) ? 'Aus den Favoriten entfernen' : 'Als Favorit links unter Start anheften'}
              onClick={() => toggleFavorite(currentEntry.key)}>
              {favorites.includes(currentEntry.key) ? '★ Angeheftet' : '☆ Anheften'}</button>
            <button type="button" className="secondary v2-close" onClick={() => openTab('hud')}
              title="Diesen Bereich schließen und zurück zum Auge">✕ Schließen</button>
          </div>}
            {modulInhalt}
        </div>
      </section>

      <aside className="v1-right" aria-label="Dialog und Status">
        <section className="panel console v1-dialog">
          <div className="panel-caption"><h2>Dialog</h2><span className="bracket">{modelText[model]}</span></div>
          {lernen.wuensche.some(item => item.status === 'vorbereitet') && <button type="button" className="text-button v1-prepared"
            onClick={() => openTab('forge')}>
            {lernen.wuensche.filter(item => item.status === 'vorbereitet').length} neue Fähigkeit(en) vorbereitet – ansehen und einbauen</button>}
          <DeepTaskProgress progress={deepTask} />
          <AutonomousTask task={autonomous} control={controlAutonomous} />
          <div className="console-log" ref={log} role="log" aria-label="Befehle und Antworten">
            {!messages.length && <div className="welcome"><AssistantLogo id={identity.logo} name={identity.name} color={accent} size={64} /><h2>Zu Ihren Diensten{currentPerson?.anrede || currentPerson?.name ? ', ' + (currentPerson.anrede || currentPerson.name) : ''}.</h2><p>Was darf ich für Sie erledigen?</p></div>}
            {messages.length > 2 && <button type="button" className="text-button log-toggle" onClick={() => setFullLog(value => !value)}>
              {fullLog ? 'Nur letzte Antwort zeigen' : `Ganzen Verlauf zeigen (${messages.length})`}</button>}
            {(fullLog ? messages : messages.slice(reply ? -1 : -2)).map(item => <article className={'message ' + item.role} key={item.id}>
              <h3>{item.role === 'user' ? userLabel : 'JARVIS'}</h3><p>{item.text}</p>
              {!!item.sources?.length && <SourceList sources={item.sources} />}
            </article>)}
            {screenshot && <figure className="capture">
              <figcaption>Hauptbildschirm · {screenshot.width} × {screenshot.height} <button type="button" className="text-button" onClick={() => setScreenshot(null)}>Schließen</button></figcaption>
              <img src={'data:image/jpeg;base64,' + screenshot.image} alt="Screenshot des Hauptbildschirms" title="Klicken, um die Bildschirmkoordinaten als Befehlsentwurf zu übernehmen" onClick={event => {
                const rect = event.currentTarget.getBoundingClientRect()
                const x = Math.floor((event.clientX - rect.left) * screenshot.width / rect.width)
                const y = Math.floor((event.clientY - rect.top) * screenshot.height / rect.height)
                setDraft('Klicke auf dem Hauptbildschirm bei X=' + x + ', Y=' + y + '.')
                input.current?.focus()
              }} />
            </figure>}
            {reply && <article className="message jarvis" aria-live="off"><h3>JARVIS</h3><p>{reply}</p></article>}
            {busy && !reply && <p className="working">{approval ? 'Warte auf Ihre Freigabe.' : aboAnswering ? (aboAnswering === 'claude' ? 'Claude denkt nach …' : 'Codex denkt nach …') : 'In Bearbeitung …'}</p>}
          </div>
          <div className="v1-quick">{SUGGESTIONS.map(([label, prompt]) => <button key={label} type="button" className="secondary" disabled={busy || model !== 'ready'} onClick={() => submit(prompt)}>{label}</button>)}</div>
        </section>
        <div className="v1-status">
          {telemetry}
          {tab === 'hud' && optical}
        </div>
      </aside>

      <footer className="v1-command" aria-label="Befehlszeile">
        <input ref={attachInput} type="file" hidden multiple onChange={async event => {
          const files = Array.from(event.target.files ?? []).slice(0, 6)
          event.target.value = ''
          try {
            for (const file of files) {
              if (file.size > 250 * 1024 * 1024) { setStudioNotice({ text: `„${file.name}“ ist größer als 250 MB.`, error: true }); continue }
              setAttaching(file.name + ' …')
              await uploadFile(send, file, 'attach', percent => setAttaching(`${file.name} ${percent} %`))
            }
          } catch (problem) {
            setStudioNotice({ text: String(problem?.message || problem), error: true })
          } finally {
            setAttaching('')
          }
        }} />
        <button type="button" className="secondary v1-icon" aria-label="Dateien anhängen" disabled={!connected || Boolean(attaching)}
          title={attaching || 'Dateien anhängen: Bilder, Dokumente, Audio, Video (JARVIS liest sie bei jeder Frage mit)'}
          onClick={() => attachInput.current?.click()}>{attaching ? '…' : '+'}</button>
        {studio?.attachments?.length > 0 && <button type="button" className="text-button v1-attached"
          title={studio.attachments.map(item => item.name).join(', ')} onClick={() => { openTab('studio'); setStudioSection('files') }}>
          {studio.attachments.length} {studio.attachments.length === 1 ? 'Anhang' : 'Anhänge'}</button>}
        <button type="button" data-ptt="" className="secondary v1-icon v1-mic" aria-pressed={voice.ptt} disabled={!connected}
          aria-label="Gedrückt halten zum Sprechen" title={'Gedrückt halten zum Sprechen · ' + phase} data-voice={voiceMode}
          onPointerDown={event => { if (event.button !== 0) return; event.currentTarget.setPointerCapture(event.pointerId); sendVoice('voice_ptt', true) }}
          onPointerUp={() => sendVoice('voice_ptt', false)} onPointerCancel={() => sendVoice('voice_ptt', false)}
          onKeyDown={event => { if ((event.key === 'Enter' || event.key === ' ') && !event.repeat) { event.preventDefault(); sendVoice('voice_ptt', true) } }}
          onKeyUp={event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); sendVoice('voice_ptt', false) } }}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></svg>
        </button>
        <span className="v1-phase" data-voice={voiceMode} title={phase}><i aria-hidden="true" />{phase}</span>
        <button type="button" className="secondary v1-build" role="switch" aria-checked={buildMode} disabled={!connected}
          title="Bauen-Modus: Deine Eingabe wird ein Bauauftrag für die Werkstatt (neue Fähigkeit für JARVIS oder eigenes Projekt)"
          onClick={() => { setBuildMode(value => !value); requestAnimationFrame(() => input.current?.focus()) }}>Bauen</button>
        <form data-build={buildMode || undefined} onSubmit={event => {
          event.preventDefault()
          const text = draft.trim()
          if (buildMode) {
            if (text.length < 8) { setStudioNotice({ text: 'Beschreibe in ein paar Worten, was JARVIS bauen soll.', error: true }); return }
            send('build_request', { description: text, builder: studio?.settings?.baumeister ?? 'lokal' })
            setDraft('')
            setBuildMode(false)
            return
          }
          submit(draft)
        }}>
          <span className="prompt-mark" aria-hidden="true">{buildMode ? '⚒' : '›'}</span>
          <input ref={input} aria-label="Befehl" placeholder={buildMode ? 'Was soll JARVIS bauen? Zum Beispiel: einen Befehl, der mir eine Münze wirft' : canChat ? 'Befehl eingeben oder einfach sprechen …' : (model === 'missing' ? 'Modell fehlt – „Schnelles Modell laden.bat“ ausführen' : 'Wartet auf das Sprachmodell …')}
            value={draft} maxLength={4000} onChange={event => setDraft(event.target.value)} />
          <button type="submit" className="send" disabled={buildMode ? !connected || !draft.trim() : busy || !canChat || !draft.trim()}>{buildMode ? 'Bauen' : 'Senden'} <span aria-hidden="true">↗</span></button>
        </form>
        {studio && buildMode && DESKTOP && <label className="v1-pick" title="Wer baut: lokales Modell oder Claude Code / Codex mit deinem Abo">
          <span>Baumeister</span>
          <select value={studio.settings?.baumeister ?? 'lokal'} disabled={!connected}
            onChange={event => send('studio_settings', { settings: { ...studio.settings, baumeister: event.target.value } })}>
            <option value="lokal">Lokal (qwen)</option>
            <option value="claude">Claude Code{baumeister?.claude?.logged_in ? '' : ' (einrichten)'}</option>
            <option value="codex">Codex{baumeister?.codex?.logged_in ? '' : ' (einrichten)'}</option>
          </select>
        </label>}
        {studio && !buildMode && <label className="v1-pick" title="Welches KI-Modell antwortet">
          <span>Modell</span>
          <select value={abo ? 'abo:' + abo : brain?.mode && brain.mode !== 'ollama' ? 'brain:' + brain.mode : 'local:' + (studio.chat_model || '')} disabled={!connected || busy}
            onChange={event => {
              const [kind, name] = event.target.value.split(/:(.*)/s)
              if (kind === 'abo') { send('studio_settings', { settings: { ...studio.settings, antwort_abo: name } }); return }
              if (abo) send('studio_settings', { settings: { ...studio.settings, antwort_abo: null } })
              if (kind === 'brain') { send('brain_select', { mode: name }); return }
              if (brain?.mode && brain.mode !== 'ollama') send('brain_select', { mode: 'ollama' })
              send('studio_model', { model: name })
            }}>
            <option value="local:">Automatisch</option>
            {(studio.models ?? []).map(item => <option key={item.name} value={'local:' + item.name}>{item.name}</option>)}
            {DESKTOP && <option value="abo:claude" disabled={!baumeister?.claude?.logged_in}>Claude (Abo){baumeister?.claude?.logged_in ? '' : ' – erst einrichten'}</option>}
            {DESKTOP && <option value="abo:codex" disabled={!baumeister?.codex?.logged_in}>Codex (Abo){baumeister?.codex?.logged_in ? '' : ' – erst einrichten'}</option>}
            {(brain?.available ?? []).filter(route => route !== 'ollama').map(route => <option key={route} value={'brain:' + route}>
              {{ gemini: 'Gemini (online)', groq: 'Groq (online)', openrouter: 'OpenRouter (online)', openai: 'OpenAI (online, kostet)', anthropic: 'Claude (online, kostet)' }[route] ?? route}</option>)}
          </select>
        </label>}
        {studio && <label className="v1-pick" title="Wie gründlich JARVIS antwortet">
          <span>Tiefe</span>
          <select value={studio.settings?.length ?? 'normal'} disabled={!connected}
            onChange={event => send('studio_settings', { settings: { ...studio.settings, length: event.target.value } })}>
            <option value="kurz">Kurz</option><option value="normal">Mittel</option><option value="ausfuehrlich">Gründlich</option>
          </select>
        </label>}
        {studio && DESKTOP && <label className="v1-pick" title="Darf JARVIS selbst gebaute Änderungen ohne Nachfrage einbauen?">
          <span>Freigabe</span>
          <select value={studio.settings?.freigabe ?? 'faehigkeiten'} disabled={!connected}
            onChange={event => { send('studio_settings', { settings: { ...studio.settings, freigabe: event.target.value } }); setTimeout(() => send('wz_sicherheit', {}), 300) }}>
            <option value="fragen">Immer fragen</option>
            <option value="faehigkeiten">Nach Risikostufen</option>
            <option value="alles">Alles automatisch (außer PC aus)</option>
          </select>
        </label>}
        <StudioStatus studio={studioActive ? studio : null} onOpen={() => { openTab('studio'); setStudioSection('modes') }} />
        <button type="button" className="secondary v1-stop" disabled={!connected} onClick={() => send('chat', { text: 'Stopp' })}
          title="Sprachausgabe und laufenden Auftrag stoppen">Stopp</button>
        {studioNotice && !STUDIO_GROUPS[tab] && <p className={'v1-toast' + (studioNotice.error ? ' error' : '')} role="status">{studioNotice.text}</p>}
      </footer>
      <NoticeOverlay notices={agenda?.notices} send={send} />
      </div>
      </div>
      {DESKTOP && connected && baumeister && studio && !builderLater && studio.settings?.baumeister_hinweis !== 'nie'
        && !baumeister.claude?.logged_in && !baumeister.codex?.logged_in && voiceSettings?.setup_completed && !approval && !shutdown
        && <div className="v1-search-backdrop builder-prompt-backdrop">
          <section className="panel builder-prompt" role="dialog" aria-modal="true" aria-labelledby="builder-prompt-title">
            <div className="panel-caption"><h2 id="builder-prompt-title">Baumeister verbinden</h2><span className="bracket">EINMALIG</span></div>
            <div className="forge-form">
              <p>JARVIS kann sich neue Fähigkeiten selbst bauen. Am besten gelingt das mit <strong>Claude Code</strong> oder <strong>Codex</strong>,
                mit deinem eigenen Claude- bzw. ChatGPT-Abo. Einmal anmelden genügt: Die Anmeldung bleibt für deinen Windows-Benutzer fest gespeichert.</p>
              <div className="forge-builders">
                {['claude', 'codex'].map(name => <BuilderCard key={name} name={name} state={baumeister} connected={connected} send={send} />)}
              </div>
              {forgeNotice && <p className="forge-notice" role="status">{forgeNotice}</p>}
              <p className="forge-help">Ohne Anmeldung baut JARVIS mit dem lokalen Modell: kostenlos, aber nur kleine Fähigkeiten. Einrichten geht auch später
                unter Werkstatt › Baumeister.</p>
              <div className="voice-buttons">
                <button type="button" className="secondary" onClick={() => setBuilderLater(true)}>Später</button>
                <button type="button" className="text-button" onClick={() => send('studio_settings', { settings: { ...studio.settings, baumeister_hinweis: 'nie' } })}>
                  Nicht mehr fragen</button>
              </div>
            </div>
          </section>
        </div>}
      {dialoge}
    </main>
  )
}

createRoot(document.getElementById('root')).render(<App />)
