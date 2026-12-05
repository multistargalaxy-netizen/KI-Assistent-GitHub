import React from 'react'
import { SPEECH_COLORS } from './voiceSpectrum.js'

export const AVATAR_DEFAULTS = { avatar: 'auge', avatar_groesse: 'gross_mitte', avatar_bewegung: 'lebhaft' }
export const AVATAR_IMAGE_URL = '/api/identity/avatar'

export function avatarPreferences(identity) {
  return {
    avatar: identity.avatar ?? AVATAR_DEFAULTS.avatar,
    avatar_groesse: identity.avatar_groesse ?? AVATAR_DEFAULTS.avatar_groesse,
    avatar_bewegung: identity.avatar_bewegung ?? AVATAR_DEFAULTS.avatar_bewegung,
  }
}

function JarvisEye() {
  return <span className="eye-field" aria-hidden="true"><i className="eye-orbit" /><span className="eye-outline"><i className="eye-iris" /></span></span>
}

function AvatarSvg({ children }) {
  return <svg className="avatar-art" viewBox="0 0 100 100" aria-hidden="true" focusable="false">{children}</svg>
}

function Reaktor() {
  return <AvatarSvg>
    <circle cx="50" cy="50" r="44" opacity=".45" />
    <circle className="avatar-spin" cx="50" cy="50" r="34" pathLength="100" strokeWidth="5" strokeDasharray="17 8" />
    <circle cx="50" cy="50" r="24" opacity=".45" />
    <circle className="avatar-core" cx="50" cy="50" r="15" />
    <circle className="avatar-light avatar-center" cx="50" cy="50" r="6" />
  </AvatarSvg>
}

const BAR_HEIGHTS = [17, 29, 47, 68, 80, 68, 47, 29, 17]

function Welle() {
  return <AvatarSvg>
    {BAR_HEIGHTS.map((height, index) => <rect key={index} className="avatar-bar" x={7 + index * 10} y={50 - height / 2}
      width="6" height={height} rx="3" style={{ '--bar-gain': [0.8, 0.62, 0.75, 0.83, 0.7][index % 5], '--bar-delay': index * -0.18 + 's' }} />)}
  </AvatarSvg>
}

function Sonne() {
  return <AvatarSvg>
    <circle className="avatar-core" cx="50" cy="50" r="24" />
    <circle cx="50" cy="50" r="30" opacity=".3" />
    <g transform="rotate(-27 50 50)">
      <ellipse cx="50" cy="50" rx="45" ry="17" opacity=".25" />
      <path d="M5 50a45 17 0 0 0 90 0" />
      <g transform="translate(50 50) scale(1 .38)">
        <g className="avatar-moon-orbit">
          <circle className="avatar-light" cx="44" cy="0" r="7" />
        </g>
      </g>
    </g>
  </AvatarSvg>
}

function Robot() {
  return <AvatarSvg>
    <path d="M50 24V14M43 14h14M10 44v16m80-16v16" opacity=".65" />
    <rect x="17" y="24" width="66" height="57" rx="17" />
    <circle className="avatar-light" cx="36" cy="46" r="5" />
    <circle className="avatar-light" cx="64" cy="46" r="5" />
    <path className="avatar-mouth" d="M38 61q12 15 24 0Z" />
  </AvatarSvg>
}

const PARTICLES = Array.from({ length: 12 }, (_, index) => index * 30)

function Partikel() {
  return <AvatarSvg>
    <g className="avatar-spin">{PARTICLES.map((angle, index) =>
      <circle key={angle} className="avatar-light" cx="50" cy="8" r={index % 3 === 0 ? 3 : 1.5} transform={'rotate(' + angle + ' 50 50)'} />)}</g>
    <g className="avatar-spin avatar-reverse">{PARTICLES.map(angle =>
      <circle key={angle} cx="50" cy="21" r="1.75" opacity=".6" transform={'rotate(' + (angle + 15) + ' 50 50)'} />)}</g>
    <circle className="avatar-core" cx="50" cy="50" r="13" />
  </AvatarSvg>
}

function Kristall() {
  return <AvatarSvg>
    <polygon points="50,5 89,28 89,72 50,95 11,72 11,28" opacity=".65" />
    <polygon className="avatar-spin" points="50,20 76,35 76,65 50,80 24,65 24,35" />
    <polygon className="avatar-core" points="50,35 63,43 63,57 50,65 37,57 37,43" />
  </AvatarSvg>
}

function Pixel() {
  return <AvatarSvg>
    <g shapeRendering="crispEdges">
      <path d="M28 20h44v8h8v8h8v36h-8v8H20v-8h-8V36h8v-8h8Z" />
      <path className="avatar-light" d="M28 41h12v12H28Zm32 0h12v12H60Z" />
      <path className="avatar-mouth avatar-light" d="M32 62h8v6h20v-6h8v12H32Z" />
    </g>
  </AvatarSvg>
}

function EigenesBild({ image }) {
  return image
    ? <img className="avatar-art avatar-photo" src={image} alt="" draggable="false" />
    : <AvatarSvg>
        <circle cx="50" cy="50" r="43" strokeDasharray="3 4" opacity=".65" />
        <path d="M36 50h28M50 36v28" />
      </AvatarSvg>
}

const DESIGNS = {
  auge: ['Auge', JarvisEye],
  reaktor: ['Reaktor', Reaktor],
  welle: ['Welle', Welle],
  sonne: ['Sonne', Sonne],
  robot: ['Roboter', Robot],
  partikel: ['Partikel', Partikel],
  kristall: ['Kristall', Kristall],
  pixel: ['Pixel', Pixel],
  eigenes_bild: ['Eigenes Bild', EigenesBild],
}

export const AVATAR_DESIGNS = Object.entries(DESIGNS).map(([id, [label]]) => [id, label])

export default function AssistantAvatar({ design, level = 0, phase, learning = false, speaking = false, color, highlight, motion = 'lebhaft', image, placement }) {
  const [label, Design] = Object.hasOwn(DESIGNS, design) ? DESIGNS[design] : DESIGNS.auge
  const energy = Math.min(1, Math.max(0, level || 0))
  const eye = Design === JarvisEye
  return <span className={'assistant-avatar' + (eye ? ' app-eye' : '')} data-avatar-placement={placement}
    data-motion={motion} data-learning={learning || undefined} data-speaking={speaking || undefined}
    data-avatar-tinted={Boolean(color) || undefined}
    style={{ '--eye-energy': energy, '--avatar-color': color || undefined, '--avatar-highlight': highlight || undefined,
      '--avatar-speech-gold': SPEECH_COLORS[0], '--avatar-speech-orange': SPEECH_COLORS[1], '--avatar-speech-red': SPEECH_COLORS[2] }} role="img"
    aria-label={phase ? label + ' – ' + phase : label}>
    <span className="avatar-figure">
      <Design level={energy} phase={phase} learning={learning} color={color} motion={motion} image={image} />
    </span>
    {phase && <span className={eye ? 'eye-phase' : 'avatar-phase'}>{phase}</span>}
  </span>
}
