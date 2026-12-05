const FULL = Math.PI * 2

function path(points, layer, tone = 0, opacity = .72) {
  return { points, layer, tone, opacity }
}

function arc(radius, start, span, layer, tone, opacity, { ry = radius, tilt = 0, steps = 72 } = {}) {
  const angle = tilt * FULL
  const cos = Math.cos(angle), sin = Math.sin(angle)
  return path(Array.from({ length: steps + 1 }, (_, index) => {
    const turn = (start + span * index / steps) * FULL
    const x = Math.cos(turn) * radius, y = Math.sin(turn) * ry
    return [x * cos - y * sin, x * sin + y * cos]
  }), layer, tone, opacity)
}

function polygon(radius, sides, layer, tone, opacity, start = .25) {
  return arc(radius, start, 1, layer, tone, opacity, { steps: sides })
}

function spokes(count, inside, outside, layer, tone, opacity, start = 0) {
  return Array.from({ length: count }, (_, index) => {
    const turn = (start + index / count) * FULL
    return path([inside, outside].map(radius => [Math.cos(turn) * radius, Math.sin(turn) * radius]), layer, tone, opacity)
  })
}

export const REACTOR_DESIGNS = {
  klassisch: { label: 'Klassisch', colors: ['#39b7ee', '#69d6fc', '#a8f3ff'], paths: [
    arc(2.23, 0, 1, 'rim', 0), arc(2.09, 0, 1, 'rim', 1),
    arc(1.96, 0, 1, 'tracks', 0, .6), arc(1.79, 0, 1, 'tracks', 0, .35),
    ...spokes(72, 2.15, 2.22, 'rim', 1, .6),
    ...spokes(4, .58, 1.85, 'rim', 1, .55),
  ] },
  radar: { label: 'Radar', colors: ['#159f73', '#53efa8', '#cfffb1'], paths: [
    ...[.95, 1.45, 1.94, 2.37].map((radius, index) => arc(radius, 0, 1, 'rim', index === 3 ? 1 : 0)),
    ...spokes(8, .72, 2.37, 'rim', 0, .45),
    ...spokes(48, 2.26, 2.37, 'rim', 1, .5),
    ...[0, .04, .08, .12].map((turn, index) => path([[0, 0], [2.28 * Math.cos(turn * FULL), 2.28 * Math.sin(turn * FULL)]],
      'tracks', index === 0 ? 2 : 1, .9 - index * .2)),
  ] },
  prisma: { label: 'Prisma', colors: ['#7150f9', '#b48cff', '#ffd0f6'], paths: [
    polygon(2.42, 6, 'rim', 1), polygon(2.21, 6, 'rim', 0, .64),
    polygon(1.92, 3, 'tracks', 2, .8), polygon(1.92, 3, 'tracks', 1, .7, .75),
    polygon(.85, 6, 'segments', 1), ...spokes(6, 2.26, 2.43, 'rim', 2, .95, .25),
  ] },
  orbit: { label: 'Orbit', colors: ['#1e93dd', '#46deff', '#e7acff'], paths: [
    arc(2.36, 0, 1, 'rim', 0, .36),
    ...[-.16, -.045, .07].map((tilt, index) => arc(2.42, 0, 1, 'tracks', index, .87, { ry: 1.1 + index * .15, tilt })),
    ...[0, .33, .63].map(turn => arc(1.03, turn, .23, 'segments', 1, .84)),
    ...spokes(16, 2.27, 2.42, 'rim', 0, .66),
  ] },
  sonnentor: { label: 'Sonnentor', colors: ['#ea6a29', '#ffbc4c', '#ffe4a0'], paths: [
    arc(2.08, 0, 1, 'rim', 0, .56),
    ...Array.from({ length: 10 }, (_, index) => arc(1.94, index / 10 + .01, .068, 'tracks', 1, .95)),
    ...spokes(24, 2.17, 2.42, 'rim', 1, .8), ...spokes(24, 2.23, 2.33, 'rim', 0, .52, 1 / 48),
    arc(1.34, .05, .73, 'segments', 0, .9), arc(1.18, .42, .42, 'segments', 2, .86),
  ] },
  kompass: { label: 'Kompass', colors: ['#cf3860', '#ff778e', '#ffddba'], paths: [
    polygon(2.42, 8, 'rim', 1), polygon(2.27, 4, 'rim', 2, .72),
    ...spokes(4, .85, 2.39, 'rim', 1, .68), ...spokes(4, 1.5, 2.34, 'rim', 0, .7, .125),
    ...[0, .25, .5, .75].map(turn => arc(1.48, turn + .035, .18, 'tracks', 1, .82)),
    polygon(.92, 4, 'segments', 2, .9, .125),
  ] },
}

export const REACTOR_STORAGE_KEY = 'solaris-hologramm-design'

export function reactorDesignId(value) {
  return Object.hasOwn(REACTOR_DESIGNS, value) ? value : 'klassisch'
}

function blend(hex, target, amount) {
  const channels = [1, 3, 5].map(offset => {
    const channel = Number.parseInt(hex.slice(offset, offset + 2), 16)
    return Math.round(channel + (target - channel) * amount).toString(16).padStart(2, '0')
  })
  return '#' + channels.join('')
}

export function reactorColors(design, color, custom) {
  if (custom) return [blend(custom, 0, .18), custom, blend(custom, 255, .37)]
  const id = reactorDesignId(design)
  return id === 'klassisch' && color ? [color, color, color] : REACTOR_DESIGNS[id].colors
}

export const REACTOR_ALARM_COLORS = ['#ff3d31', '#ff463c', '#ff624e']
