// Design-Steuerung: färbt die Oberfläche passend zum Namen des Assistenten ein und tauscht den Hintergrund.
// Alle Blau-/Türkistöne der Stildateien werden auf die Wunschfarbe gedreht; Warnfarben (Rot, Orange, Gold) bleiben.

const ORIGINAL = new WeakMap()
const COLOR_TOKEN = /#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b|rgba?\([^)]*\)/gi
const CITY = /url\((["']?)[^)"']*cockpit-visor[^)"']*\1\)/gi

// ---------------------------------------------------------------- Farbrechnung
function parseColor(value) {
  value = String(value || '').trim()
  let match = value.match(/^#([0-9a-f]{3,8})$/i)
  if (match) {
    let hex = match[1]
    if (hex.length <= 4) hex = hex.split('').map(char => char + char).join('')
    return { r: parseInt(hex.slice(0, 2), 16), g: parseInt(hex.slice(2, 4), 16), b: parseInt(hex.slice(4, 6), 16),
      a: hex.length === 8 ? parseInt(hex.slice(6, 8), 16) / 255 : 1, hex: true, alphaHex: hex.length === 8 ? hex.slice(6, 8) : '' }
  }
  match = value.match(/^rgba?\(\s*([\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)$/i)
  if (match) return { r: +match[1], g: +match[2], b: +match[3], a: match[4] ?? null, hex: false }
  match = value.match(/^hsla?\(\s*([\d.]+)(?:deg)?[ ,]+([\d.]+)%[ ,]+([\d.]+)%/i)
  if (match) return { ...hslToRgb(+match[1], +match[2] / 100, +match[3] / 100), a: 1, hex: true }
  return null
}

function rgbToHsl({ r, g, b }) {
  r /= 255; g /= 255; b /= 255
  const max = Math.max(r, g, b), min = Math.min(r, g, b)
  const l = (max + min) / 2
  if (max === min) return { h: 0, s: 0, l }
  const d = max - min
  const s = l > .5 ? d / (2 - max - min) : d / (max + min)
  const h = max === r ? (g - b) / d + (g < b ? 6 : 0) : max === g ? (b - r) / d + 2 : (r - g) / d + 4
  return { h: h * 60, s, l }
}

function hslToRgb(h, s, l) {
  const k = n => (n + h / 30) % 12
  const a = s * Math.min(l, 1 - l)
  const f = n => l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)))
  return { r: Math.round(f(0) * 255), g: Math.round(f(8) * 255), b: Math.round(f(4) * 255) }
}

const hex2 = value => Math.max(0, Math.min(255, Math.round(value))).toString(16).padStart(2, '0')

export function toHex(color) {
  const parsed = parseColor(color)
  return parsed ? '#' + hex2(parsed.r) + hex2(parsed.g) + hex2(parsed.b) : null
}

export function themeHsl(color) {
  const parsed = parseColor(color)
  return parsed ? rgbToHsl(parsed) : { h: 195, s: .85, l: .58 }
}

function recolor(token, target) {
  const color = parseColor(token)
  if (!color) return token
  const { h, s, l } = rgbToHsl(color)
  // Nur die Blau-/Türkis-Familie des HUD (ca. 165°–235°) und nur sichtbar gefärbte Töne.
  if (h < 165 || h > 235 || s < .18) return token
  const hue = (target.h + (h - 197)) % 360  // kleine Abstufungen zwischen den Blautönen bleiben erhalten
  const neutral = target.s < .2 || target.l > .88  // Weiß/Silber: Blautöne werden zu edlem Grau
  const sat = neutral ? s * .1 : Math.min(1, s * (.55 + target.s * .5))
  const light = neutral ? Math.min(.96, l * 1.06) : l
  const rgb = hslToRgb((hue + 360) % 360, sat, light)
  if (color.hex) return '#' + hex2(rgb.r) + hex2(rgb.g) + hex2(rgb.b) + (color.alphaHex || '')
  return color.a === null ? `rgb(${rgb.r}, ${rgb.g}, ${rgb.b})` : `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${color.a})`
}

// ---------------------------------------------------------------- Hintergründe
// Bilder pro Name (mit Codex erstellt), dazu kleine Vorschaubilder für das Auswahlfenster.
import schmiede from './backgrounds/schmiede.jpg'
import schmiedeKlein from './backgrounds/schmiede-klein.jpg'
import duene from './backgrounds/duene.jpg'
import dueneKlein from './backgrounds/duene-klein.jpg'
import himmel from './backgrounds/himmel.jpg'
import himmelKlein from './backgrounds/himmel-klein.jpg'
import korona from './backgrounds/korona.jpg'
import koronaKlein from './backgrounds/korona-klein.jpg'
import sterne from './backgrounds/sterne.jpg'
import sterneKlein from './backgrounds/sterne-klein.jpg'

const BACKGROUNDS = {
  stadt: { label: 'Nachtstadt (Original)', image: null, thumb: null },
  schmiede: { label: 'Bronzeschmiede', image: schmiede, thumb: schmiedeKlein },
  duene: { label: 'Dünen der Zeit', image: duene, thumb: dueneKlein },
  himmel: { label: 'Windhimmel', image: himmel, thumb: himmelKlein },
  korona: { label: 'Sonnenkorona', image: korona, thumb: koronaKlein },
  sterne: { label: 'Sternennacht', image: sterne, thumb: sterneKlein },
}

export function backgroundUrl(id) {
  const image = BACKGROUNDS[id]?.image
  return image ? `url("${image}")` : null
}

export function thumbnailUrl(id) {
  const thumb = BACKGROUNDS[id]?.thumb
  return thumb ? `url("${thumb}")` : null
}

export const BACKGROUND_LIST = Object.entries(BACKGROUNDS).map(([id, item]) => ({ id, label: item.label }))

// ---------------------------------------------------------------- Anwenden
function eachRule(rules, visit) {
  for (const rule of rules) {
    if (rule.style) visit(rule)
    if (rule.cssRules) eachRule(rule.cssRules, visit)
  }
}

export function applyTheme({ color = null, background = 'stadt' } = {}) {
  const target = color ? themeHsl(color) : null
  const backgroundCss = backgroundUrl(background)
  for (const sheet of document.styleSheets) {
    let rules
    try { rules = sheet.cssRules } catch { continue }
    eachRule(rules, rule => {
      let saved = ORIGINAL.get(rule)
      if (!saved) {
        saved = []
        for (const property of rule.style) {
          const value = rule.style.getPropertyValue(property)
          if (COLOR_TOKEN.test(value) || CITY.test(value)) saved.push([property, value, rule.style.getPropertyPriority(property)])
          COLOR_TOKEN.lastIndex = 0
          CITY.lastIndex = 0
        }
        ORIGINAL.set(rule, saved)
      }
      for (const [property, value, priority] of saved) {
        let next = target ? value.replace(COLOR_TOKEN, token => recolor(token, target)) : value
        // Die Vorschaukachel „Nachtstadt“ im Namensfenster behält immer das Originalbild.
        if (backgroundCss && !rule.selectorText?.includes('name-background')) next = next.replace(CITY, backgroundCss)
        if (rule.style.getPropertyValue(property) !== next) rule.style.setProperty(property, next, priority)
      }
    })
  }
  document.documentElement.style.setProperty('--theme-accent', color || '#39c6f0')
  // Neue Oberfläche (Zentrale): gewähltes Hintergrundbild als eigene Ebene unter dem Glas
  document.documentElement.style.setProperty('--zj-bild', backgroundCss || 'none')
  document.documentElement.dataset.hintergrund = backgroundCss ? background : 'ohne'
}
