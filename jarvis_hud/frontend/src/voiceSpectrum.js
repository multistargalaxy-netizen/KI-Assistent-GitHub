export const SPEECH_COLORS = ['#ffe252', '#ff852b', '#ff3927']

export const REST_COLOR_WARMTH = [.32, .4, .67]

export function restingVoiceColors(palette) {
  return palette.map((base, index) => {
    const target = SPEECH_COLORS[index]
    const warmth = REST_COLOR_WARMTH[index]
    const rgb = [1, 3, 5].map(offset => {
      const start = Number.parseInt(base.slice(offset, offset + 2), 16)
      const end = Number.parseInt(target.slice(offset, offset + 2), 16)
      return Math.round(start + (end - start) * warmth).toString(16).padStart(2, '0')
    })
    return '#' + rgb.join('')
  })
}

export function audioMode(phase) {
  if (phase === 'speaking') return 'output'
  if (phase === 'recording' || phase === 'conversation') return 'input'
  return 'idle'
}

export function bandPalette(colors, position) {
  return colors[Math.min(colors.length - 1, Math.floor(position * colors.length))]
}

export function bandLevel(bands, fraction, level = 0) {
  const value = bands?.[Math.min(bands.length - 1, Math.floor(fraction * bands.length))]
  return Math.sqrt(Math.min(1, Math.max(0, value ?? level)))
}
