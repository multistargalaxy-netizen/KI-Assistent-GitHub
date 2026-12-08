import React, { useEffect, useRef } from 'react'

// Der lebendige Kern der Zentrale: Glaskugel aus Lichtpunkten mit hellem Zentrum, Orbit-Ringen und HUD-Strichen.
// Er sitzt über der freien Mitte (Element `ziel`), folgt leicht der Maus und reagiert auf Solaris:
// zuhören = heller, denken = dreht schneller, sprechen = pulsiert mit der Lautstärke.

const PUNKTE = 900

function kugelPunkte(anzahl) {
  // gleichmäßig verteilte Punkte auf einer Kugel (Fibonacci-Gitter)
  const liste = []
  const winkel = Math.PI * (3 - Math.sqrt(5))
  for (let i = 0; i < anzahl; i++) {
    const y = 1 - (i / (anzahl - 1)) * 2
    const r = Math.sqrt(1 - y * y)
    liste.push([Math.cos(winkel * i) * r, y, Math.sin(winkel * i) * r, Math.random()])
  }
  return liste
}

function farbeLesen(element) {
  const wert = getComputedStyle(element).getPropertyValue('--zj-akzent').trim() || '#36d6ff'
  const probe = document.createElement('canvas').getContext('2d')
  probe.fillStyle = wert
  const hex = probe.fillStyle  // normiert zu #rrggbb
  const n = parseInt(hex.slice(1), 16)
  return Number.isFinite(n) ? [(n >> 16) & 255, (n >> 8) & 255, n & 255] : [54, 214, 255]
}

export default function KernOrb({ ziel, zustand }) {
  const leinwand = useRef(null)
  const lage = useRef(zustand)
  lage.current = zustand

  useEffect(() => {
    const canvas = leinwand.current
    if (!canvas) return undefined
    const ctx = canvas.getContext('2d')
    const punkte = kugelPunkte(PUNKTE)
    const ruhig = matchMedia('(prefers-reduced-motion: reduce)').matches
    let farbe = farbeLesen(canvas)
    let maus = [0, 0], mausZiel = [0, 0]
    let drehung = 0, puls = 0, hell = 0, zeit = 0, letzte = performance.now(), bild = 0
    let breite = 0, hoehe = 0, dpr = 1

    const groesse = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2)
      breite = canvas.clientWidth; hoehe = canvas.clientHeight
      canvas.width = Math.round(breite * dpr); canvas.height = Math.round(hoehe * dpr)
      farbe = farbeLesen(canvas)
    }
    const bewegt = event => {
      if (!breite) return
      mausZiel = [(event.clientX / breite - .5) * 2, (event.clientY / hoehe - .5) * 2]
    }
    groesse()
    const beobachter = new ResizeObserver(groesse)
    beobachter.observe(canvas)
    addEventListener('pointermove', bewegt)
    const farbWechsel = new MutationObserver(() => { farbe = farbeLesen(canvas) })
    if (canvas.parentElement) farbWechsel.observe(canvas.parentElement, { attributes: true, attributeFilter: ['style', 'data-schema'] })

    const rgba = (a, aufhellen = 0) => {
      const [r, g, b] = farbe.map(wert => Math.round(wert + (255 - wert) * aufhellen))
      return `rgba(${r},${g},${b},${Math.max(0, Math.min(1, a))})`
    }

    const zeichnen = jetzt => {
      bild = requestAnimationFrame(zeichnen)
      // Sparmodus: nur ca. 30 Bilder pro Sekunde zeichnen (gleiches Aussehen) – schont schwache PCs deutlich
      const spar = document.documentElement.classList.contains('spar')
      if (spar && jetzt - letzte < 33) return
      const dt = Math.min(spar ? .1 : .05, (jetzt - letzte) / 1000)
      letzte = jetzt
      if (document.hidden) return
      zeit += dt
      const z = lage.current || {}
      const phase = z.phase || 'idle'
      const hoeren = ['listening', 'recording', 'conversation', 'cue'].includes(phase)
      const denken = phase === 'thinking' || phase === 'transcribing' || phase === 'verifying' || z.busy
      const sprechen = phase === 'speaking'
      const pegel = Math.min(1, Math.max(0, Number(z.level) || 0))

      // weiche Übergänge
      hell += ((hoeren ? 1 : sprechen ? .7 : denken ? .5 : .15) - hell) * Math.min(1, dt * 4)
      puls += ((sprechen ? .35 + pegel * .9 : hoeren ? pegel * .6 : 0) - puls) * Math.min(1, dt * 10)
      drehung += dt * (ruhig ? 0 : denken ? .9 : .18)
      maus[0] += (mausZiel[0] - maus[0]) * Math.min(1, dt * 3)
      maus[1] += (mausZiel[1] - maus[1]) * Math.min(1, dt * 3)

      // Mitte über der freien Fläche
      const flaeche = ziel?.current?.getBoundingClientRect()
      const cx = flaeche && flaeche.width ? flaeche.left + flaeche.width / 2 : breite / 2
      const cy = flaeche && flaeche.height ? flaeche.top + flaeche.height / 2 : hoehe / 2
      const basis = Math.max(60, Math.min(flaeche?.width || breite, flaeche?.height || hoehe) * .24)
      const radius = basis * (1 + puls * .08)

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, breite, hoehe)
      ctx.globalCompositeOperation = 'lighter'

      // Schein
      const schein = ctx.createRadialGradient(cx, cy, 0, cx, cy, radius * 2.2)
      schein.addColorStop(0, rgba(.22 + hell * .15))
      schein.addColorStop(.45, rgba(.06 + hell * .05))
      schein.addColorStop(1, rgba(0))
      ctx.fillStyle = schein
      ctx.fillRect(cx - radius * 2.2, cy - radius * 2.2, radius * 4.4, radius * 4.4)

      // Ringe und HUD-Striche
      ctx.lineWidth = 1.2
      const ringe = [[1.32, 0.6, [6, 10]], [1.5, -0.35, [26, 14]], [1.68, 0.2, [2, 7]]]
      ringe.forEach(([faktor, tempo, strich], i) => {
        ctx.save()
        ctx.translate(cx, cy)
        ctx.rotate(drehung * tempo + i)
        ctx.setLineDash(strich)
        ctx.strokeStyle = rgba(.34 + hell * .3 - i * .05)
        ctx.beginPath(); ctx.arc(0, 0, radius * faktor, 0, Math.PI * 2); ctx.stroke()
        ctx.restore()
      })
      ctx.setLineDash([])
      ctx.save(); ctx.translate(cx, cy); ctx.rotate(-drehung * .5)
      ctx.strokeStyle = rgba(.55 + hell * .35, .3); ctx.lineWidth = 2.5
      ctx.beginPath(); ctx.arc(0, 0, radius * 1.5, -.5, .35); ctx.stroke()
      ctx.beginPath(); ctx.arc(0, 0, radius * 1.5, Math.PI - .2, Math.PI + .25); ctx.stroke()
      ctx.restore()
      for (let i = 0; i < 72; i++) {
        const w = i / 72 * Math.PI * 2 + drehung * .1
        const innen = radius * 1.82, aussen = innen + (i % 6 === 0 ? 10 : 4)
        ctx.strokeStyle = rgba(.26 + (i % 6 === 0 ? .25 : 0))
        ctx.lineWidth = 1
        ctx.beginPath(); ctx.moveTo(cx + Math.cos(w) * innen, cy + Math.sin(w) * innen)
        ctx.lineTo(cx + Math.cos(w) * aussen, cy + Math.sin(w) * aussen); ctx.stroke()
      }

      // Glaskugel aus Lichtpunkten (gedreht, Maus kippt leicht)
      const kippX = maus[1] * .35, kippY = drehung + maus[0] * .5
      const sx = Math.sin(kippX), cxr = Math.cos(kippX), sy = Math.sin(kippY), cyr = Math.cos(kippY)
      for (const [px, py, pz, zufall] of punkte) {
        const x1 = px * cyr + pz * sy, z1 = -px * sy + pz * cyr
        const y2 = py * cxr - z1 * sx, z2 = py * sx + z1 * cxr
        const tiefe = (z2 + 1) / 2
        const flackern = .6 + .4 * Math.sin(zeit * 2 + zufall * 20)
        const a = (.12 + tiefe * .55) * flackern * (.6 + hell * .6)
        const g = .6 + tiefe * 1.3
        ctx.fillStyle = rgba(a, tiefe * .4)
        ctx.fillRect(cx + x1 * radius - g / 2, cy + y2 * radius - g / 2, g, g)
      }
      // Glashülle
      ctx.strokeStyle = rgba(.4 + hell * .25, .2)
      ctx.lineWidth = 1.5
      ctx.beginPath(); ctx.arc(cx, cy, radius, 0, Math.PI * 2); ctx.stroke()

      // helles Zentrum
      const kern = radius * (.13 + puls * .1)
      const licht = ctx.createRadialGradient(cx, cy, 0, cx, cy, kern * 3)
      licht.addColorStop(0, 'rgba(255,255,255,.95)')
      licht.addColorStop(.25, rgba(.9, .5))
      licht.addColorStop(1, rgba(0))
      ctx.fillStyle = licht
      ctx.beginPath(); ctx.arc(cx, cy, kern * 3, 0, Math.PI * 2); ctx.fill()

      // Energieblitze beim Denken und Sprechen
      if (!ruhig && (denken || sprechen) && Math.random() < (sprechen ? .25 + pegel * .4 : .12)) {
        const w = Math.random() * Math.PI * 2
        let x = cx, y = cy
        ctx.strokeStyle = rgba(.7, .6); ctx.lineWidth = 1
        ctx.beginPath(); ctx.moveTo(x, y)
        for (let s = 1; s <= 6; s++) {
          const r = radius * s / 6 * .95
          x = cx + Math.cos(w + (Math.random() - .5) * .5) * r
          y = cy + Math.sin(w + (Math.random() - .5) * .5) * r
          ctx.lineTo(x, y)
        }
        ctx.stroke()
      }
      ctx.globalCompositeOperation = 'source-over'
    }
    bild = requestAnimationFrame(zeichnen)
    return () => {
      cancelAnimationFrame(bild)
      beobachter.disconnect()
      farbWechsel.disconnect()
      removeEventListener('pointermove', bewegt)
    }
  }, [ziel])

  return <canvas ref={leinwand} className="zj-kern" aria-hidden="true" />
}
