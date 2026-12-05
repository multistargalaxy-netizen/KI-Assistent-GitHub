const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z)

export function trackGestures(actions) {
  let pinch = null, anchor = null, pause = false, cooldown = 0, lastPalm = 0
  const togglePause = active => {
    if (pause === active) return
    pause = active
    actions.pause(active)
  }
  return (hand, time) => {
    if (!hand) {
      pinch = anchor = null
      if (!time || time - lastPalm > 145) togglePause(false)
      return
    }
    const wrist = hand[0]
    const palm = Math.max(.02, distance(wrist, hand[9]))
    const closed = distance(hand[4], hand[8]) < palm * .36
    if (closed) {
      anchor = null
      togglePause(false)
      const current = hand[8]
      if (pinch) actions.rotate((current.x - pinch.x) * -4, (current.y - pinch.y) * 4)
      pinch = current
      return
    }
    pinch = null
    const extended = [8, 12, 16, 20].every(tip => distance(wrist, hand[tip]) > distance(wrist, hand[tip - 2]) * 1.17)
    if (!extended) {
      anchor = null
      togglePause(false)
      return
    }
    lastPalm = time
    const { x, y } = hand[9]
    anchor ??= { x, y, time }
    const dx = x - anchor.x
    const age = time - anchor.time
    const vertical = Math.abs(y - anchor.y)
    if (Math.abs(dx) > .19 && vertical < .16 && age <= 540 && time >= cooldown && !pause) {
      actions.swipe(dx > 0 ? -1 : 1)
      cooldown = time + 900
      anchor = { x, y, time }
      return
    }
    if (!pause && (Math.abs(dx) > .07 || vertical > .06)) {
      if (age >= 450 || vertical > .16) anchor = { x, y, time }
      return
    }
    if (age >= 640 && time >= cooldown) togglePause(true)
  }
}
