import React, { useLayoutEffect, useRef, useState } from 'react'

// Hintergrund der Kopfleiste als EIN Stück: links und rechts schmal (60 px), in der Mitte breiter und tiefer.
// Die Form wird aus der Breite der Leiste und der Lage des Mittelstücks berechnet.

const SCHMAL = 60
const R = 16      // Ecken außen
const S = 18      // halbe Breite der Rundung am Übergang

function form(b, h, m0, m1) {
  if (!(m1 > m0) || h <= SCHMAL) {
    return `M${R} 0H${b - R}A${R} ${R} 0 0 1 ${b} ${R}V${h - R}A${R} ${R} 0 0 1 ${b - R} ${h}H${R}A${R} ${R} 0 0 1 0 ${h - R}V${R}A${R} ${R} 0 0 1 ${R} 0Z`
  }
  return [
    `M${R} 0H${b - R}A${R} ${R} 0 0 1 ${b} ${R}V${SCHMAL - R}A${R} ${R} 0 0 1 ${b - R} ${SCHMAL}`,
    `H${m1 + S}C${m1} ${SCHMAL} ${m1} ${h} ${m1 - S} ${h}`,
    `H${m0 + S}C${m0} ${h} ${m0} ${SCHMAL} ${m0 - S} ${SCHMAL}`,
    `H${R}A${R} ${R} 0 0 1 0 ${SCHMAL - R}V${R}A${R} ${R} 0 0 1 ${R} 0Z`,
  ].join('')
}

// Texte links in der Leiste dürfen nicht unter das Mittelstück laufen: Breite bis kurz davor begrenzen, sonst ausblenden.
const LINKS = ':scope > .zj-zustand, :scope > .zj-hinweis, :scope > .zj-seitentitel'
function platzLinks(el, m) {
  const hinweis = el.querySelector(':scope > .zj-hinweis')
  for (const t of el.querySelectorAll(LINKS)) {
    t.style.maxWidth = ''; t.style.visibility = ''; t.style.display = ''
    if (!m) continue
    // Ein Hinweis (Diktat, Meldung) ist wichtiger als die Zustandszeile → er bekommt den Platz.
    if (hinweis && t.classList.contains('zj-zustand')) { t.style.display = 'none'; continue }
    const frei = Math.floor(m.left - t.getBoundingClientRect().left - 14)
    t.style.maxWidth = Math.max(0, frei) + 'px'
    if (frei < 48) t.style.visibility = 'hidden'
  }
}

export default function KopfForm() {
  const anker = useRef(null)
  const [d, setD] = useState('')
  const [masse, setMasse] = useState([0, 0])
  useLayoutEffect(() => {
    const el = anker.current?.parentElement  // die Kopfleiste selbst
    if (!el) return
    const messen = () => {
      const box = el.getBoundingClientRect()
      const mitte = el.querySelector('.zj-kopfmitte')
      const m = mitte && mitte.offsetParent ? mitte.getBoundingClientRect() : null
      const b = Math.round(box.width), h = Math.round(box.height)
      setMasse([b, h])
      setD(form(b, h, m ? Math.round(m.left - box.left) : 0, m ? Math.round(m.right - box.left) : 0))
      platzLinks(el, m)
    }
    messen()
    const beobachter = new ResizeObserver(messen)
    beobachter.observe(el)
    const mitte = el.querySelector('.zj-kopfmitte')
    if (mitte) beobachter.observe(mitte)
    window.addEventListener('resize', messen)
    // Text links (Zustand, Hinweise) ändert sich ohne Größenänderung der Leiste → bei Textänderung neu begrenzen.
    const texte = new MutationObserver(() => platzLinks(el, el.querySelector('.zj-kopfmitte')?.offsetParent ? el.querySelector('.zj-kopfmitte').getBoundingClientRect() : null))
    texte.observe(el, { childList: true, characterData: true, subtree: true })
    return () => { beobachter.disconnect(); texte.disconnect(); window.removeEventListener('resize', messen) }
  }, [])
  return <>
    <span ref={anker} hidden />
    {d && <>
    <div className="zj-kopf-form" style={{ clipPath: `path('${d}')` }} aria-hidden="true" />
    <svg className="zj-kopf-rand" width={masse[0]} height={masse[1]} viewBox={`0 0 ${masse[0]} ${masse[1]}`} aria-hidden="true">
      <path d={d} />
    </svg>
    </>}
  </>
}
