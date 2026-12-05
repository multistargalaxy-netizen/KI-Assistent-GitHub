import { useEffect, useRef, useState } from 'react'
import { trackGestures } from './gestureClassifier.js'

const OFF = { state: 'off', message: '' }

export default function useHandTracking(actions) {
  const [status, setStatus] = useState(OFF)
  const current = useRef(null)
  const liveActions = useRef(actions)
  liveActions.current = actions

  function release(session = current.current) {
    if (!session) return
    current.current = null
    session.controller.abort()
    cancelAnimationFrame(session.frame)
    session.stream?.getTracks().forEach(track => track.stop())
    if (session.video) session.video.srcObject = null
    session.landmarker?.close()
    session.gesture?.(null, 0)
  }

  useEffect(() => {
    function hide() {
      if (document.visibilityState === 'hidden') {
        release()
        setStatus(OFF)
      }
    }
    const leave = () => { release(); setStatus(OFF) }
    document.addEventListener('visibilitychange', hide)
    window.addEventListener('pagehide', leave)
    return () => {
      document.removeEventListener('visibilitychange', hide)
      window.removeEventListener('pagehide', leave)
      release()
    }
  }, [])

  async function activate() {
    const session = { controller: new AbortController() }
    current.current = session
    setStatus({ state: 'loading', message: 'Hand-Tracking wird vorbereitet …' })
    const isCurrent = () => current.current === session
    function fail(error) {
      if (!isCurrent()) return
      release(session)
      const message = error.name === 'NotAllowedError' ? 'Webcam-Zugriff wurde abgelehnt.' :
        error.name === 'NotReadableError' ? 'Die Webcam ist belegt oder nicht erreichbar.' :
        error.name === 'NotFoundError' ? 'Keine Webcam gefunden.' : error.message
      setStatus({ state: 'error', message: message || 'Hand-Tracking konnte nicht gestartet werden.' })
    }
    try {
      if (!navigator.mediaDevices?.getUserMedia) throw new Error('Webcam-Zugriff ist in diesem Fenster nicht verfügbar.')
      const { makeLandmarker } = await import('./handTracking.js')
      if (!isCurrent()) return
      const landmarker = await makeLandmarker(session.controller.signal)
      if (!isCurrent()) { landmarker.close(); return }
      session.landmarker = landmarker
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: false, video: { width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 24, max: 30 } },
      })
      if (!isCurrent()) { stream.getTracks().forEach(track => track.stop()); return }
      session.stream = stream
      for (const track of stream.getVideoTracks()) {
        track.addEventListener('ended', () => fail(new Error('Die Webcam-Verbindung wurde getrennt.')), { once: true })
      }
      const video = document.createElement('video')
      video.muted = video.playsInline = true
      video.srcObject = stream
      session.video = video
      await video.play()
      if (!isCurrent()) return
      session.gesture = trackGestures({
        rotate: (...values) => liveActions.current.rotate(...values),
        swipe: direction => liveActions.current.swipe(direction),
        pause: active => liveActions.current.pause(active),
      })
      setStatus({ state: 'on', message: 'Webcam aktiv. Kameraaufnahmen bleiben lokal.' })
      let lastTime = 0, lastFrame = -1
      function frame(time) {
        if (!isCurrent()) return
        try {
          if (time - lastTime >= 60 && video.readyState >= 2 && video.currentTime !== lastFrame) {
            lastTime = time
            lastFrame = video.currentTime
            session.gesture(landmarker.detectForVideo(video, time).landmarks[0], time)
          }
          session.frame = requestAnimationFrame(frame)
        } catch {
          fail(new Error('Hand-Tracking wurde nach einem Kamerafehler beendet.'))
        }
      }
      session.frame = requestAnimationFrame(frame)
    } catch (error) {
      fail(error)
    }
  }

  return { ...status, toggle() {
    if (current.current) { release(); setStatus(OFF) } else { void activate() }
  } }
}
