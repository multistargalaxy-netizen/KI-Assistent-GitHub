import { useEffect, useRef } from 'react'

export const NODES = [['vision', 'Vision'], ['memory', 'Gedächtnis'], ['web', 'Web']]

export default function ModuleConduits({ stamps, active }) {
  const ref = useRef(null)
  const status = useRef(null)
  status.current = { stamps, active }

  useEffect(() => {
    const canvas = ref.current
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    const still = window.matchMedia('(prefers-reduced-motion: reduce)')
    let width = 0, height = 0, frame
    const resize = new ResizeObserver(([{ contentRect }]) => {
      width = contentRect.width
      height = contentRect.height
      const ratio = Math.min(1.5, window.devicePixelRatio || 1)
      canvas.width = width * ratio
      canvas.height = height * ratio
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0)
    })
    resize.observe(canvas)
    function render(now) {
      ctx.clearRect(0, 0, width, height)
      NODES.forEach(([key], index) => {
        const x = width * (index * 2 + 1) / 6
        const points = [[width * .5, height * .54], [width * .5, height * .68], [x, height * .84], [x, height - 2]]
        const age = now - (status.current.stamps[key] ?? -10000)
        const lit = status.current.active.has(key) || age < 1520
        ctx.beginPath()
        points.forEach(([pointX, pointY], i) => i ? ctx.lineTo(pointX, pointY) : ctx.moveTo(pointX, pointY))
        ctx.lineWidth = 1
        ctx.strokeStyle = lit ? 'rgba(229,169,60,.55)' : 'rgba(0,240,255,.19)'
        ctx.stroke()
        if (!lit || still.matches) return

        const traveled = Math.max(0, (now - (status.current.stamps[key] ?? 0)) % 1450 / 1450)
        const lengths = points.slice(1).map(([pointX, pointY], i) => Math.hypot(pointX - points[i][0], pointY - points[i][1]))
        let distance = traveled * lengths.reduce((sum, length) => sum + length, 0)
        let segment = 0
        while (segment < lengths.length - 1 && distance > lengths[segment]) distance -= lengths[segment++]
        const ratio = lengths[segment] > 0 ? distance / lengths[segment] : 0
        const [fromX, fromY] = points[segment], [toX, toY] = points[segment + 1]
        const glowX = fromX + (toX - fromX) * ratio, glowY = fromY + (toY - fromY) * ratio
        const halo = ctx.createRadialGradient(glowX, glowY, 0, glowX, glowY, 9)
        halo.addColorStop(0, '#fff3d4')
        halo.addColorStop(.24, '#E5A93C')
        halo.addColorStop(1, '#e5a93c00')
        ctx.fillStyle = halo
        ctx.fillRect(glowX - 9, glowY - 9, 18, 18)
      })
      frame = requestAnimationFrame(render)
    }
    frame = requestAnimationFrame(render)
    return () => { resize.disconnect(); cancelAnimationFrame(frame) }
  }, [])
  return <canvas ref={ref} className="module-conduits" aria-hidden="true" />
}
