import React from 'react'
import eyeMark from './jarvis-mark.png'

// Eigene Logos für die Namensvorschläge – schlichte Linien im HUD-Stil, jeweils mit eigener Farbe.
export const LOGOS = {
  talos: { label: 'Helm', color: '#d9934a' },
  kairo: { label: 'Sanduhr', color: '#3fd6c4' },
  zephyr: { label: 'Wind', color: '#8fd6ff' },
  solaris: { label: 'Sonne', color: '#f4b63f' },
  lyra: { label: 'Sternbild', color: '#b8a1ff' },
  auge: { label: 'Auge', color: '#39c6f0' },
}

function Motif({ id }) {
  switch (id) {
    case 'talos': // Bronzehelm des Wächters mit T-Sehschlitz
      return <>
        <path d="M17 47V31c0-10 6.5-17 15-17s15 7 15 17v16l-8 4.5M17 47l8 4.5" />
        <path d="M22 31.5h20M32 31.5v15" />
        <path d="M32 14c2-5 9-7 15-4" opacity=".6" />
      </>
    case 'kairo': // Sanduhr – der richtige Moment
      return <>
        <path d="M21 15h22M21 49h22" />
        <path d="M24 15c0 11 16 14 16 17s-16 6-16 17M40 15c0 11-16 14-16 17s16 6 16 17" />
        <path d="M28 44h8" opacity=".7" /><circle cx="32" cy="33" r="1.4" fill="currentColor" stroke="none" />
      </>
    case 'zephyr': // Windwirbel
      return <>
        <path d="M13 26h24a6 6 0 1 0-6-6" />
        <path d="M13 34h31a6.5 6.5 0 1 1-6.5 6.5" />
        <path d="M18 42h12" opacity=".7" />
      </>
    case 'solaris': // Sonne mit Strahlenkranz
      return <>
        <circle cx="32" cy="32" r="8.5" />
        <circle cx="32" cy="32" r="3" fill="currentColor" stroke="none" opacity=".8" />
        {[0, 45, 90, 135, 180, 225, 270, 315].map(angle => <path key={angle} d="M32 15.5v5" transform={`rotate(${angle} 32 32)`} />)}
      </>
    case 'lyra': // Sternbild Leier mit hellem Hauptstern
      return <>
        <path d="M32 14l-3.5 12M32 14l6 13.5" opacity=".6" />
        <path d="M28.5 26l9.5 1.5-2 18.5-10-1.5z" />
        <circle cx="32" cy="14" r="2.6" fill="currentColor" stroke="none" />
        {[[28.5, 26], [38, 27.5], [36, 46], [26, 44.5]].map(([x, y]) => <circle key={x + '-' + y} cx={x} cy={y} r="1.6" fill="currentColor" stroke="none" />)}
      </>
    default:
      return null
  }
}

// Farbwahl für das Logo – „null“ heißt: die eigene Farbe des Logos.
export const LOGO_COLORS = [
  { id: null, label: 'Eigene Farbe' },
  { id: '#39c6f0', label: 'Solaris-Blau' },
  { id: '#e0453a', label: 'Rot' },
  { id: '#e0a640', label: 'Gold' },
  { id: '#4ee08a', label: 'Grün' },
  { id: '#b8a1ff', label: 'Violett' },
  { id: '#eef3f8', label: 'Weiß' },
]

// Selbst entworfene Logos für eigene Namen: „gen:<Variante>:<Farbton>“.
export const GEN_VARIANTS = ['Monogramm', 'Hexagon', 'Umlaufbahn', 'Doppel']

function nameHue(name) {
  let hash = 0
  for (const char of name.toLowerCase()) hash = (hash * 31 + char.codePointAt(0)) % 360
  return hash
}

export function generatedLogos(name) {
  const base = nameHue(name || 'x')
  return GEN_VARIANTS.map((label, variant) => ({ id: `gen:${variant}:${(base + variant * 67) % 360}`, label }))
}

function Generated({ id, name, size, className, color: override }) {
  const [, variantText, hueText] = id.split(':')
  const variant = Number(variantText) || 0
  const color = override || `hsl(${Number(hueText) || 0} 85% 66%)`
  const letters = (name || '?').replace(/[^\p{L}]/gu, '')
  const initial = (letters[0] || '?').toUpperCase()
  const text = { fontFamily: 'Rajdhani, Orbitron, "Segoe UI", sans-serif', fontWeight: 700, fill: 'currentColor', stroke: 'none', textAnchor: 'middle' }
  return <svg viewBox="0 0 64 64" width={size} height={size} className={'assistant-logo ' + className} aria-hidden="true"
    style={{ color }} fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="2" y="2" width="60" height="60" rx="14" fill="#0b1118" stroke="none" />
    {variant === 0 && <>
      <circle cx="32" cy="32" r="20" />
      <circle cx="32" cy="32" r="25" opacity=".35" strokeWidth="1.2" strokeDasharray="30 8" />
      <text x="32" y="40.5" fontSize="24" style={text}>{initial}</text>
    </>}
    {variant === 1 && <>
      <path d="M32 9.5l19.5 11.25v22.5L32 54.5 12.5 43.25v-22.5z" />
      <path d="M32 15l14.7 8.5" opacity=".5" />
      <text x="32" y="40.5" fontSize="23" style={text}>{initial}</text>
    </>}
    {variant === 2 && <>
      <circle cx="32" cy="32" r="13" />
      <ellipse cx="32" cy="32" rx="25" ry="9" transform="rotate(-28 32 32)" opacity=".7" />
      <circle cx="53" cy="21" r="2.6" fill="currentColor" stroke="none" />
      <text x="32" y="39" fontSize="19" style={text}>{initial}</text>
    </>}
    {variant === 3 && <>
      <rect x="10" y="14" width="44" height="36" rx="8" opacity=".85" />
      <path d="M18 43h28" opacity=".6" />
      <text x="32" y="37" fontSize="17" letterSpacing="1.5" style={text}>{(letters.slice(0, 2) || '?').toUpperCase()}</text>
    </>}
  </svg>
}

export function AssistantLogo({ id = 'auge', size = 34, className = '', name = '', color = null }) {
  if (typeof id === 'string' && id.startsWith('gen:')) return <Generated id={id} name={name} size={size} className={className} color={color} />
  if (!LOGOS[id] || id === 'auge') {
    return <img src={eyeMark} alt="" draggable="false" width={size} height={size} className={className} />
  }
  return <svg viewBox="0 0 64 64" width={size} height={size} className={'assistant-logo ' + className} aria-hidden="true"
    style={{ color: color || LOGOS[id].color }} fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
    <rect x="2" y="2" width="60" height="60" rx="14" fill="#0b1118" stroke="none" />
    <circle cx="32" cy="32" r="25" opacity=".35" strokeWidth="1.2" strokeDasharray="30 8" />
    <Motif id={id} />
  </svg>
}
