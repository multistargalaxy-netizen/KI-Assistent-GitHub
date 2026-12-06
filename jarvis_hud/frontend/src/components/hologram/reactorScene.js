import * as THREE from 'three'
import { REACTOR_ALARM_COLORS, REACTOR_DESIGNS, reactorColors, reactorDesignId } from './reactorDesigns.js'
import { SPEECH_COLORS, audioMode, bandLevel, bandPalette, restingVoiceColors } from '../../voiceSpectrum.js'

const TAU = Math.PI * 2
const SKY = 0x58c9ff
const ICE = 0x9be9ff
const ADD = { transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }

// Designfarbe des Assistenten: alle Blautöne des Auges werden auf die Farbe des Namens gedreht.
const BASE_HUE = 197 / 360
const scratch = { h: 0, s: 0, l: 0 }

function themeTone(theme) {
  const color = new THREE.Color(theme)
  const hsl = color.getHSL({ h: 0, s: 0, l: 0 })
  return { ...hsl, neutral: hsl.s < .2 || hsl.l > .88 }
}

function tint(base, tone, target = new THREE.Color()) {
  target.set(base).getHSL(scratch)
  if (!tone) return target.set(base)
  if (tone.neutral) return target.setHSL(scratch.h, scratch.s * .1, Math.min(.96, scratch.l * 1.06))
  return target.setHSL(((tone.h + scratch.h - BASE_HUE) % 1 + 1) % 1, Math.min(1, scratch.s * (.55 + tone.s * .5)), scratch.l)
}

export function disposeScene(root) {
  const resources = new Set()
  root.traverse(object => {
    if (object.isInstancedMesh) resources.add(object)
    if (object.geometry) resources.add(object.geometry)
    for (const material of [object.material].flat().filter(Boolean)) {
      resources.add(material)
      for (const value of Object.values(material)) if (value?.isTexture) resources.add(value)
    }
  })
  resources.forEach(resource => resource.dispose())
}

function polar(radius, angle, z = 0) {
  return new THREE.Vector3(Math.cos(angle) * radius, Math.sin(angle) * radius, z)
}

function line(points, color, opacity, segments = false) {
  const geometry = new THREE.BufferGeometry().setFromPoints(points)
  const material = new THREE.LineBasicMaterial({ color, opacity, ...ADD })
  material.userData.reactorColor = new THREE.Color(color)
  return segments ? new THREE.LineSegments(geometry, material) : new THREE.Line(geometry, material)
}

function arc(radius, start, span, color, opacity) {
  const steps = Math.max(18, Math.ceil(span * 34))
  return line(Array.from({ length: steps + 1 }, (_, step) => polar(radius, start + span * step / steps)), color, opacity)
}

function scale(radius, ticks, color, opacity) {
  const points = []
  for (let index = 0; index < ticks; index++) {
    const angle = index * TAU / ticks
    const length = index % 12 === 0 ? .145 : index % 3 === 0 ? .073 : .039
    points.push(polar(radius, angle), polar(radius - length, angle))
  }
  return line(points, color, opacity, true)
}

function axes() {
  const points = []
  for (const degrees of [0, 45, 90, 135, 180, 225, 270, 315]) {
    const angle = degrees * Math.PI / 180
    points.push(polar(1.94, angle), polar(2.02, angle), polar(2.44, angle), polar(2.58, angle))
    if (degrees % 90 === 0) points.push(polar(.14, angle), polar(.24, angle), polar(.62, angle), polar(1.62, angle))
  }
  return line(points, ICE, .44, true)
}

function haloTexture() {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 96
  const context = canvas.getContext('2d')
  const glow = context.createRadialGradient(48, 48, 0, 48, 48, 48)
  glow.addColorStop(0, '#fff')
  glow.addColorStop(.065, '#fffffff5')
  glow.addColorStop(.15, '#ffffff58')
  glow.addColorStop(.38, '#ffffff19')
  glow.addColorStop(1, '#ffffff00')
  context.fillStyle = glow
  context.fillRect(0, 0, 96, 96)
  return new THREE.CanvasTexture(canvas)
}

function radialSpectrum() {
  const count = 96
  const geometry = new THREE.PlaneGeometry(.044, 1)
  const material = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, opacity: .9, ...ADD })
  const mesh = new THREE.InstancedMesh(geometry, material, count)
  mesh.frustumCulled = false
  mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage)
  const levels = new Float32Array(count)
  const matrix = new THREE.Object3D()
  const color = new THREE.Color()
  for (let index = 0; index < count; index++) mesh.setColorAt(index, color)
  mesh.instanceColor.setUsage(THREE.DynamicDrawUsage)
  let settled = false
  let previousRing
  return {
    mesh,
    update(time, dt, bands, active, volume, mood, still, ring, speaking) {
      const hasMotion = active || mood > .025
      if (!hasMotion && settled && previousRing === ring) return
      let maximum = 0
      const [low, mid, high] = ring
      for (let index = 0; index < count; index++) {
        const part = index / count
        const adjacent = ((index + 5) % count) / count
        const band = .77 * bandLevel(bands, part, volume) + .23 * bandLevel(bands, adjacent, volume)
        const flourish = still ? .46 : .47 + .33 * Math.sin(part * TAU * 3 - time * 6.4)
        const speech = active ? band * .85 + volume * .15 : 0
        const peak = Math.min(1, speech * (1 + mood * .55) + mood * flourish * .73)
        levels[index] = THREE.MathUtils.damp(levels[index], peak, peak > levels[index] ? 24 : 9, dt)
        const level = levels[index]
        maximum = Math.max(maximum, level)
        const angle = part * TAU + Math.PI / 2
        const length = .04 + (.57 + mood * .22) * level ** 1.65
        const radius = 2.26 + length * .5
        matrix.position.set(Math.cos(angle) * radius, Math.sin(angle) * radius, .055)
        matrix.rotation.z = angle - Math.PI / 2
        matrix.scale.set(1, length, 1)
        matrix.updateMatrix()
        mesh.setMatrixAt(index, matrix.matrix)
        const hueLevel = speaking || !active
          ? .4 * level + .6 * (.5 + .5 * Math.sin(part * TAU * 3))
          : level
        color.copy(hueLevel < .52 ? low : mid)
          .lerp(hueLevel < .52 ? mid : high, hueLevel < .52 ? hueLevel / .52 : (hueLevel - .52) / .48)
        mesh.setColorAt(index, color)
      }
      settled = !hasMotion && maximum < .003
      previousRing = ring
      material.opacity = hasMotion ? .9 : .35 + .5 * maximum
      mesh.instanceMatrix.needsUpdate = true
      mesh.instanceColor.needsUpdate = true
    },
  }
}

function themeRingColors(palette) {
  return palette.map(value => new THREE.Color(value))
}

const alarmRing = themeRingColors(REACTOR_ALARM_COLORS)
const speechRing = themeRingColors(SPEECH_COLORS)

function classicFrame() {
  const rim = new THREE.Group()
  rim.add(arc(2.23, 0, TAU, SKY, .26), scale(2.21, 144, SKY, .55), scale(2.43, 96, 0x2d8dca, .42))
  for (let index = 0; index < 8; index++) rim.add(arc(2.09, index * TAU / 8 + .024, .67, ICE, .52))
  const tracks = new THREE.Group()
  tracks.position.z = .025
  tracks.add(arc(1.96, 0, TAU, SKY, .47), arc(1.79, 0, TAU, 0x3c9cce, .28))
  for (let index = 0; index < 20; index++) tracks.add(arc(1.85, index * TAU / 20 + .03, .15, SKY, .40))
  const segments = new THREE.Group()
  segments.position.z = .11
  for (const start of [.12, 1.08, 2.98, 4.25]) segments.add(arc(.75, start, .83, ICE, .91))
  segments.add(scale(.88, 48, SKY, .50))
  return { rim, tracks, segments }
}

function designFrame(design) {
  const frame = {
    rim: new THREE.Group(),
    tracks: new THREE.Group(),
    segments: new THREE.Group(),
  }
  frame.tracks.position.z = .045
  frame.segments.position.z = .11
  // Mehrere kurze Linien derselben Farbe teilen sich einen Buffer.
  const strokes = new Map()
  for (const { points, layer, tone, opacity } of design.paths) {
    const key = layer + ':' + tone + ':' + opacity
    if (!strokes.has(key)) strokes.set(key, { layer, tone, opacity, vertices: [] })
    const { vertices } = strokes.get(key)
    for (let index = 1; index < points.length; index++) {
      const [x0, y0] = points[index - 1]
      const [x1, y1] = points[index]
      vertices.push(new THREE.Vector3(x0, y0, 0), new THREE.Vector3(x1, y1, 0))
    }
  }
  for (const { layer, tone, opacity, vertices } of strokes.values()) {
    const stroke = line(vertices, design.colors[tone], opacity, true)
    stroke.material.userData.reactorTone = tone
    frame[layer].add(stroke)
  }
  return frame
}

export function createReactor(designId) {
  const id = reactorDesignId(designId)
  const design = id === 'klassisch' ? null : REACTOR_DESIGNS[id]
  const root = new THREE.Group()
  const optic = new THREE.Group()
  root.add(optic)
  const { rim, tracks, segments } = design ? designFrame(design) : classicFrame()
  const innerRim = arc(.53, 0, TAU, SKY, .76)
  innerRim.position.z = .13
  const pupilRim = arc(.29, 0, TAU, ICE, .39)
  pupilRim.position.z = .17

  const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: haloTexture(), color: 0x9af3ff, opacity: .91, ...ADD }))
  const ownLines = []
  const frameLines = []
  let appliedTheme
  let appliedOverride
  let themed = reactorColors(id, null)
  let ringColors = themeRingColors(restingVoiceColors(themed))
  let previousFrameTint
  const applyTheme = (theme, override) => {
    appliedTheme = theme
    appliedOverride = override
    const baseColor = override || theme
    const tone = !design && baseColor ? themeTone(baseColor) : null
    themed = reactorColors(id, theme, override)
    ringColors = themeRingColors(restingVoiceColors(themed))
    previousFrameTint = undefined
    for (const [material, base, rest] of ownLines) {
      const role = material.userData.reactorTone
      if (role !== undefined) rest.set(themed[role])
      else tint(base, tone, rest)
      material.color.copy(rest)
    }
  }
  halo.position.z = .19
  halo.scale.setScalar(1.16)

  const geometry = new THREE.PlaneGeometry(.035, 1)
  const bars = Array.from({ length: 11 }, (_, index) => {
    const bar = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, ...ADD }))
    bar.position.set((index - 5) * .067, 0, .22)
    bar.scale.y = .016
    return bar
  })

  const coreCrosshair = line([
    polar(.32, 0), polar(.48, 0), polar(.32, Math.PI), polar(.48, Math.PI),
    polar(.32, Math.PI / 2), polar(.48, Math.PI / 2),
    polar(.32, -Math.PI / 2), polar(.48, -Math.PI / 2),
  ], SKY, .61, true)
  coreCrosshair.position.z = .18
  const spectrum = radialSpectrum()
  optic.add(rim, tracks, segments, innerRim, pupilRim, coreCrosshair, halo, spectrum.mesh, ...bars)
  if (!design) optic.add(axes())
  optic.traverse(({ material }) => {
    const base = material?.userData.reactorColor
    if (base) ownLines.push([material, base, material.color.clone()])
  })
  for (const group of [rim, tracks, segments]) {
    const materials = new Set(group.children.map(child => child.material))
    for (const line of ownLines) {
      if (materials.has(line[0])) frameLines.push(line)
    }
  }
  const target = new THREE.Mesh(new THREE.CircleGeometry(1.05, 32),
    new THREE.MeshBasicMaterial({ visible: false, side: THREE.DoubleSide }))
  target.position.z = .25
  optic.add(target)

  let energy = 0
  let tilt = 0
  let blickX = 0, blickY = 0  // Pupille folgt der Maus (pointer: -1 … 1)
  const pupille = [pupilRim, coreCrosshair, halo, ...bars]
  const ruhe = new Map(pupille.map(teil => [teil, teil.position.clone()]))
  let alarmGlow = 0
  let mood = 0
  return {
    root, target,
    tick(time, dt, state, _pixelRatio, still) {
      const mode = audioMode(state.phase)
      const active = mode !== 'idle'
      const speaking = mode === 'output'
      if (state.themeColor !== appliedTheme || state.themeOverride !== appliedOverride) {
        applyTheme(state.themeColor, state.themeOverride)
      }
      const showAlarmColor = state.alarm && !state.keepReactorColors
      const palette = speaking ? speechRing : showAlarmColor ? alarmRing : ringColors
      mood = THREE.MathUtils.damp(mood, (state.irritation ?? 0) / 3, 5, dt)
      const warning = state.alarmKind === 'critical' ? 1 : state.alarm ? .58 : 0
      alarmGlow = THREE.MathUtils.damp(alarmGlow, warning, 9, dt)
      const glowPulse = !still && warning === 1 ? .13 * (1 + Math.sin(time * TAU * .9)) : 0
      const volume = active ? state.level ?? 0 : 0
      // Self-learning in idle mode: strong, rhythmic blinking of the ocular core.
      const learning = state.learning && !still ? .5 + .5 * Math.sin(time * TAU * 1.6) : 0
      const demand = Math.min(1, volume * 1.15 + (state.wake ? .38 : state.scan ? .35 : 0) + learning * .85)
      energy = THREE.MathUtils.damp(energy, demand, demand > energy ? 18 : 6, dt)
      const spin = still ? 0 : time
      tracks.rotation.z = -spin * (id === 'radar' ? .4 : state.scan ? .16 : design ? .1 : .037)
      rim.rotation.z = spin * .018
      segments.rotation.z = spin * .095
      segments.scale.setScalar(1 + .21 * energy)
      const frameTint = speaking ? .42 + .46 * energy : .28
      if (frameTint !== previousFrameTint) {
        frameLines.forEach(([material, , rest], index) => {
          material.color.copy(rest).lerp(speechRing[material.userData.reactorTone ?? index % 3], frameTint)
        })
        previousFrameTint = frameTint
      }
      innerRim.material.color.set(palette[1])
      pupilRim.material.color.set(palette[2])
      coreCrosshair.material.color.set(palette[1])
      halo.material.color.set(palette[2])
      halo.material.opacity = alarmGlow > .05 ? Math.min(1, .72 + alarmGlow * .3 + glowPulse)
        : active ? .48 + .36 * energy : .79 + .1 * energy + learning * .2
      halo.scale.setScalar(1.08 + energy * .38 + alarmGlow * .65 + glowPulse + mood * .32)
      spectrum.update(time, dt, state.bands, active, volume, mood, still,
        palette, speaking)
      tilt = THREE.MathUtils.damp(tilt, still ? 0 : state.pointer?.current?.x ?? 0, 7, dt)
      optic.rotation.y = tilt * .075
      // Blick: die Mitte des Auges wandert der Maus nach, die Ringe kippen leicht mit
      const zielX = still ? 0 : Math.max(-1, Math.min(1, state.pointer?.current?.x ?? 0))
      const zielY = still ? 0 : Math.max(-1, Math.min(1, state.pointer?.current?.y ?? 0))
      blickX = THREE.MathUtils.damp(blickX, zielX, 6, dt)
      blickY = THREE.MathUtils.damp(blickY, zielY, 6, dt)
      optic.rotation.x = -blickY * .12
      optic.rotation.y += blickX * .12
      for (const teil of pupille) {
        const basis = ruhe.get(teil)
        teil.position.x = basis.x + blickX * .16
        teil.position.y = basis.y + blickY * .16
      }
      bars.forEach((bar, index) => {
        const fraction = index / bars.length
        const level = active ? bandLevel(state.bands, fraction, volume) : 0
        const height = active ? .025 + level * .41 : .006
        bar.scale.y = THREE.MathUtils.damp(bar.scale.y, height, 17, dt)
        bar.material.color.set(bandPalette(palette, fraction))
        bar.material.opacity = active ? .42 + .56 * level : 0
      })
    },
  }
}
