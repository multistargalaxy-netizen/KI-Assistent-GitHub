export const spectra = {
  idle: ['#268aca', '#47cfff', '#88eaff'],
  input: ['#238eff', '#26e4f2', '#66ffd4'],
  output: ['#5b88ff', '#d080ff', '#ffbc73'],
  alarm: ['#ff5647', '#ff9754', '#ffe4a0'],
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
