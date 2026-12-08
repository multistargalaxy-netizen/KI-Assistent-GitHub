import React, { useEffect, useLayoutEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { createReactor, disposeScene } from './reactorScene.js'

export default function HologramCanvas({ file, viewer = false, rotation, signals, reset, sound, onModel, onPick, control, onViewer, reactorDesign = 'klassisch', paused = false, displayTarget, onDisplayReady }) {
  const container = useRef(null)
  const engine = useRef(null)
  const callbacks = useRef(null)
  callbacks.current = { sound, onPick, onViewer, onDisplayReady }
  const [unavailable, setUnavailable] = useState(false)
  const presentation = useRef({ reactorDesign, paused, displayTarget })
  presentation.current = { reactorDesign, paused, displayTarget }
  const themeColor = signals.current?.themeColor
  const themeOverride = signals.current?.themeOverride

  useEffect(() => {
    const host = container.current
    const canvas = document.createElement('canvas')
    const spar = document.documentElement.classList.contains('spar')
    const context = canvas.getContext('webgl2', { alpha: true, antialias: !spar })
    if (!context) { setUnavailable(true); return }
    const renderer = new THREE.WebGLRenderer({ canvas, context, alpha: true, antialias: !spar })
    renderer.setPixelRatio(spar ? 1 : Math.min(window.devicePixelRatio || 1, 1.65))
    renderer.setClearColor(0x000000, 0)
    renderer.localClippingEnabled = viewer
    const labelLayer = viewer ? document.createElement('div') : null
    if (labelLayer) {
      labelLayer.className = 'blueprint-labels'
      labelLayer.setAttribute('aria-hidden', 'true')
      host.appendChild(labelLayer)
    }

    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(39, 1, .05, 80)
    const initial = viewer ? new THREE.Vector3(4.5, 3.25, 6.7) : new THREE.Vector3(0, 0, 9.2)
    camera.position.copy(initial)
    const controls = new OrbitControls(camera, canvas)
    controls.enableDamping = true
    controls.dampingFactor = .09
    controls.enablePan = viewer
    controls.minDistance = 2.4
    controls.maxDistance = 17
    controls.zoomSpeed = .83
    controls.update()
    controls.saveState()
    let currentDesign = presentation.current.reactorDesign
    let reactor = viewer ? null : createReactor(currentDesign)
    if (reactor) scene.add(reactor.root)
    if (viewer) {
      const grid = new THREE.GridHelper(12, 24, 0x2592a8, 0x163844)
      grid.position.y = -2.05
      grid.material.transparent = true
      grid.material.opacity = .46
      scene.add(grid)
    }
    // Ausstellungssockel, Scan-Ebene und Zustand für Animationen (nur im Viewer)
    const pedestal = new THREE.Group()
    const scanPlane = new THREE.Group()
    const clip = new THREE.Plane(new THREE.Vector3(0, -1, 0), 100)
    const show = { exhibit: false, glow: 0, explode: 0, exploded: false, scan: null, mixer: null, action: null, playing: false, speed: 1, parts: [], labels: [],
      group: null, swapped: false, resumeAfter: false, clipIndex: 0, effect: 'none', wires: [], glitchUntil: 0, glitchX: 0, glitchY: 0 }
    // Effekt-Hülle: Schweben, Pulsieren und Glitch bewegen das ganze Modell, ohne seine eigene Lage zu verändern.
    const effectGroup = new THREE.Group()
    if (viewer) scene.add(effectGroup)
    const setWireOpacity = value => { for (const material of show.wires) material.opacity = value }
    if (viewer) {
      const additive = { transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide }
      const ring = new THREE.Mesh(new THREE.RingGeometry(1.92, 2.0, 128), new THREE.MeshBasicMaterial({ color: 0x54defa, opacity: .9, ...additive }))
      const outer = new THREE.Mesh(new THREE.RingGeometry(2.22, 2.25, 128), new THREE.MeshBasicMaterial({ color: 0xe0a640, opacity: .7, ...additive }))
      const disc = new THREE.Mesh(new THREE.CircleGeometry(1.92, 96), new THREE.MeshBasicMaterial({ color: 0x0b5f7a, opacity: .35, ...additive }))
      for (const part of [ring, outer, disc]) { part.rotation.x = -Math.PI / 2; pedestal.add(part) }
      pedestal.position.y = -2.03
      pedestal.visible = false
      scene.add(pedestal)
      const sheet = new THREE.Mesh(new THREE.PlaneGeometry(5.6, 5.6), new THREE.MeshBasicMaterial({ color: 0x5af1ff, opacity: .12, ...additive }))
      const edge = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.PlaneGeometry(5.6, 5.6)),
        new THREE.LineBasicMaterial({ color: 0x9ff6ff, transparent: true, opacity: .85, blending: THREE.AdditiveBlending }))
      for (const part of [sheet, edge]) { part.rotation.x = -Math.PI / 2; scanPlane.add(part) }
      scanPlane.visible = false
      scene.add(scanPlane)
    }
    const tmp = new THREE.Vector3()
    const tmpMatrix = new THREE.Matrix4()
    const notify = () => callbacks.current.onViewer?.({ exhibit: show.exhibit, exploded: show.exploded, playing: show.playing, speed: show.speed,
      scanning: Boolean(show.scan), effect: show.effect })
    function prepareModel(next) {
      show.parts = []
      show.mixer = null
      show.action = null
      show.playing = false
      show.explode = 0
      show.exploded = false
      for (const label of show.labels) label.element.remove()
      show.labels = []
      show.group = null
      show.swapped = false
      show.resumeAfter = false
      show.wires = []
      if (!next) return
      next.traverse(object => {
        const materials = Array.isArray(object.material) ? object.material : object.material ? [object.material] : []
        for (const material of materials) material.clippingPlanes = [clip]
        if (object.userData.wire) {
          const wire = object.userData.wire.material
          if (!show.wires.includes(wire)) show.wires.push(wire)
        }
      })
      if (next.userData.animated) show.mixer = new THREE.AnimationMixer(next.userData.animRoot)
      const group = next.userData.explodeGroup
      if (!group || group.children.length < 2) return
      show.group = group
      // Explosionsrichtungen: jedes Teil fliegt von der Modellmitte weg.
      const centers = group.children.map(mesh => {
        mesh.geometry.computeBoundingBox()
        const box = mesh.geometry.boundingBox.clone().applyMatrix4(mesh.userData.base)
        return { mesh, center: box.getCenter(new THREE.Vector3()), size: box.getSize(new THREE.Vector3()).length() }
      })
      if (centers.length < 2) return
      const whole = new THREE.Box3()
      for (const item of centers) whole.expandByPoint(item.center)
      const middle = whole.getCenter(new THREE.Vector3())
      const extent = Math.max(...centers.reduce((box, item) => box.union(item.mesh.geometry.boundingBox.clone().applyMatrix4(item.mesh.userData.base)),
        new THREE.Box3()).getSize(new THREE.Vector3()).toArray())
      centers.forEach((item, index) => {
        const direction = item.center.clone().sub(middle)
        if (direction.lengthSq() < 1e-8) {
          const angle = index * 2.39996
          direction.set(Math.cos(angle), ((index % 5) - 2) * .25, Math.sin(angle))
        }
        const offset = direction.clone().multiplyScalar(.5).add(direction.normalize().multiplyScalar(extent * .2))
        show.parts.push({ mesh: item.mesh, base: item.mesh.userData.base, center: item.center, offset })
      })
      const named = [...show.parts].sort((a, b) => b.mesh.geometry.boundingBox.getSize(tmp).length() - a.mesh.geometry.boundingBox.getSize(tmp).length())
      const seen = new Set()
      for (const part of named) {
        if (show.labels.length >= 12 || !labelLayer) break
        const name = (part.mesh.name || 'Teil').replace(/[_]+/g, ' ').replace(/\s+\d+$/, '').trim() || 'Teil'
        if (seen.has(name) && named.length > 12) continue
        seen.add(name)
        const element = document.createElement('span')
        element.textContent = name
        labelLayer.appendChild(element)
        show.labels.push({ part, element })
      }
    }
    function startScan() {
      if (!model) return
      const box = new THREE.Box3().setFromObject(model)
      show.scan = { from: box.min.y - .05, to: box.max.y + .05, time: 0, duration: 2.6 }
      clip.constant = show.scan.from
      scanPlane.visible = true
      callbacks.current.sound?.('scan', true)
      notify()
    }

    const raycaster = new THREE.Raycaster()
    const spherical = new THREE.Spherical()
    const offset = new THREE.Vector3()
    const pointer = new THREE.Vector2()
    let selected = null, pointerDown = null, focused = false, zoomTarget = null, lastRotation = rotation.current
    let model = null
    const orbit = (x, y, zoom = 1) => {
      spherical.setFromVector3(offset.subVectors(camera.position, controls.target))
      spherical.theta += x
      spherical.phi += y
      spherical.makeSafe()
      spherical.radius = THREE.MathUtils.clamp(spherical.radius * zoom, controls.minDistance, controls.maxDistance)
      camera.position.copy(offset.setFromSpherical(spherical).add(controls.target))
      controls.update()
    }
    function choose(x = 0, y = 0) {
      raycaster.setFromCamera(pointer.set(x, y), camera)
      if (!viewer) {
        if (!raycaster.intersectObject(reactor.target).length) return
        callbacks.current.sound('click')
        focused = !focused
        zoomTarget = focused ? 6.25 : initial.length()
        callbacks.current.onPick?.(focused ? 'Kern fokussiert' : null)
        return
      }
      if (selected) {
        selected.material.color.setHex(0x16859e)
        selected.userData.wire?.material.color.setHex(0x54defa)
      }
      const pool = !model ? [] : show.group && show.group.visible && show.group !== model ? show.group.children : model.userData.pickables ?? model.children
      selected = raycaster.intersectObjects(pool, false)[0]?.object ?? null
      if (selected) {
        selected.material.color.setHex(0xd08329)
        selected.userData.wire?.material.color.setHex(0xffcf82)
        callbacks.current.sound('click')
      }
      callbacks.current.onPick?.(selected?.name ?? null)
    }
    function resetView() {
      focused = false
      zoomTarget = null
      controls.reset()
      callbacks.current.onPick?.(null)
      if (selected) {
        selected.material.color.setHex(0x16859e)
        selected.userData.wire?.material.color.setHex(0x54defa)
        selected = null
      }
      if (viewer) {
        // Alles auf Anfang: Drehung aus, Modell zusammengebaut, Effekt aus.
        show.exhibit = false
        controls.autoRotate = false
        show.exploded = false
        show.effect = 'none'
        setWireOpacity(.72)
        notify()
      }
    }
    function recordPointer(event) {
      if (event.button !== 0) return
      host.focus({ preventScroll: true })
      callbacks.current.sound('boot', true)
      pointerDown = { x: event.clientX, y: event.clientY }
    }
    function movePointer(event) {
      if (event.buttons === 1 && pointerDown && Math.hypot(event.movementX, event.movementY) > 2) {
        callbacks.current.sound('drift')
      }
    }
    function releasePointer(event) {
      if (!pointerDown || event.button !== 0) return
      const distance = Math.hypot(event.clientX - pointerDown.x, event.clientY - pointerDown.y)
      pointerDown = null
      if (distance > 5) return
      const rect = canvas.getBoundingClientRect()
      choose((event.clientX - rect.left) / rect.width * 2 - 1, 1 - (event.clientY - rect.top) / rect.height * 2)
    }
    function key(event) {
      const movement = { ArrowLeft: [-.13, 0], ArrowRight: [.13, 0], ArrowUp: [0, -.13], ArrowDown: [0, .13],
        '+': [0, 0, .9], '-': [0, 0, 1.1] }[event.key]
      if (movement || event.key === 'Home' || event.key === 'Enter') event.preventDefault()
      if (movement) orbit(...movement)
      if (event.key === 'Home') resetView()
      if (event.key === 'Enter') choose()
    }
    const cancelZoom = () => {
      zoomTarget = null
      if (show.exhibit) {
        show.exhibit = false
        controls.autoRotate = false
        notify()
      }
    }
    controls.addEventListener('start', cancelZoom)
    canvas.addEventListener('pointerdown', recordPointer)
    canvas.addEventListener('pointermove', movePointer)
    canvas.addEventListener('pointerup', releasePointer)
    host.addEventListener('keydown', key)
    function resizeCanvas(width, height) {
      if (!width || !height) return
      renderer.setSize(width, height)
      camera.aspect = width / height
      camera.fov = Math.max(39, THREE.MathUtils.radToDeg(2 * Math.atan(3.1 / (initial.length() * camera.aspect))))
      camera.updateProjectionMatrix()
    }
    const resize = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect
      resizeCanvas(width, height)
    })
    function mountCanvas(target) {
      const visibleTarget = !viewer && target?.clientWidth && target.clientHeight ? target : host
      if (canvas.parentNode === visibleTarget) return
      resize.disconnect()
      visibleTarget.appendChild(canvas)
      resizeCanvas(visibleTarget.clientWidth, visibleTarget.clientHeight)
      resize.observe(visibleTarget)
    }
    mountCanvas(presentation.current.displayTarget)

    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
    let prior = 0, time = 0
    let paintedTarget = null
    function renderFrame() {
      renderer.render(scene, camera)
      const target = presentation.current.displayTarget
      if (target && target !== paintedTarget && canvas.parentNode === target) {
        paintedTarget = target
        callbacks.current.onDisplayReady?.(true)
      }
    }
    renderer.setAnimationLoop(now => {
      const dt = prior ? Math.min((now - prior) / 1000, .05) : .016
      prior = now
      if (presentation.current.paused) return
      time += dt
      const next = rotation.current
      if (lastRotation !== next) {
        orbit(next.x, next.y)
        lastRotation = next
      }
      if (zoomTarget != null) {
        const distance = camera.position.distanceTo(controls.target)
        orbit(0, 0, THREE.MathUtils.damp(distance, zoomTarget, 12, dt) / distance)
        if (Math.abs(distance - zoomTarget) < .02) zoomTarget = null
      }
      reactor?.tick(time, dt, signals.current, renderer.getPixelRatio(), reduced.matches)
      if (viewer) {
        show.glow = THREE.MathUtils.damp(show.glow, show.exhibit ? 1 : 0, 5, dt)
        pedestal.visible = show.glow > .01
        pedestal.children.forEach((part, index) => { part.material.opacity = show.glow * [.9, .7, .35][index] })
        pedestal.rotation.y += dt * .4
        if (show.mixer && show.playing) show.mixer.update(dt * show.speed)
        if (show.parts.length) {
          const target = show.exploded ? 1 : 0
          if (Math.abs(show.explode - target) > .0005) {
            show.explode = THREE.MathUtils.damp(show.explode, target, 3.2, dt)
            if (!show.exploded && show.explode < .002) show.explode = 0
            const eased = show.explode * show.explode * (3 - 2 * show.explode)
            for (const part of show.parts) {
              part.mesh.matrix.copy(tmpMatrix.makeTranslation(part.offset.x * eased, part.offset.y * eased, part.offset.z * eased)).multiply(part.base)
            }
            show.group?.updateMatrixWorld(true)
          }
          // Animierte Figur: nach dem Zusammenbauen zurück zur beweglichen Figur wechseln.
          if (show.swapped && !show.exploded && show.explode === 0 && model) {
            show.swapped = false
            show.group.visible = false
            model.userData.animRoot.visible = true
            if (show.resumeAfter) { show.resumeAfter = false; engine.current?.play(show.clipIndex) }
            notify()
          }
        }
        // Effekte
        effectGroup.position.set(0, 0, 0)
        effectGroup.rotation.set(0, 0, 0)
        effectGroup.scale.setScalar(1)
        if (show.effect === 'float') {
          effectGroup.position.y = Math.sin(time * 1.3) * .16
          effectGroup.rotation.z = Math.sin(time * .8) * .035
          effectGroup.rotation.x = Math.sin(time * .6) * .02
        } else if (show.effect === 'pulse') {
          const beat = .5 + .5 * Math.sin(time * 3.2)
          effectGroup.scale.setScalar(1 + beat * .035)
          setWireOpacity(.4 + .55 * beat)
        } else if (show.effect === 'glitch') {
          if (time > show.glitchUntil) {
            if (Math.random() < dt * 2.4) {
              show.glitchUntil = time + .05 + Math.random() * .16
              show.glitchX = (Math.random() - .5) * .28
              show.glitchY = (Math.random() - .5) * .1
            } else {
              show.glitchX = 0
              show.glitchY = 0
            }
          }
          effectGroup.position.set(show.glitchX, show.glitchY, 0)
          setWireOpacity(show.glitchX ? .2 + Math.random() * .75 : .72)
        }
        if (show.scan) {
          show.scan.time += dt
          const progress = Math.min(1, show.scan.time / show.scan.duration)
          const eased = 1 - Math.pow(1 - progress, 2)
          clip.constant = THREE.MathUtils.lerp(show.scan.from, show.scan.to, eased)
          scanPlane.position.y = clip.constant
          scanPlane.children[0].material.opacity = .12 * (1 - progress * .6)
          if (progress >= 1) {
            show.scan = null
            clip.constant = 100
            scanPlane.visible = false
            notify()
          }
        }
        if (show.labels.length && labelLayer) {
          const visible = show.explode > .35
          const rect = host.getBoundingClientRect()
          for (const label of show.labels) {
            if (!visible || !model) { label.element.style.opacity = '0'; continue }
            const eased = show.explode * show.explode * (3 - 2 * show.explode)
            tmp.copy(label.part.offset).multiplyScalar(eased).add(label.part.center).applyMatrix4((show.group ?? model).matrixWorld).project(camera)
            const inside = tmp.z < 1 && Math.abs(tmp.x) < 1.05 && Math.abs(tmp.y) < 1.05
            label.element.style.opacity = inside ? String(Math.min(1, (show.explode - .35) * 2.5)) : '0'
            label.element.style.transform = `translate(${(tmp.x * .5 + .5) * rect.width}px, ${(-tmp.y * .5 + .5) * rect.height}px) translate(-50%, -140%)`
          }
        }
      }
      controls.update()
      renderFrame()
    })
    engine.current = {
      syncReactorDesign(design, displayTarget) {
        if (!reactor) return
        mountCanvas(displayTarget)
        if (currentDesign !== design) {
          const next = createReactor(design)
          scene.remove(reactor.root)
          disposeScene(reactor.root)
          reactor = next
          currentDesign = design
          scene.add(reactor.root)
        }
        if (presentation.current.paused) return
        reactor.tick(time, 0, signals.current, renderer.getPixelRatio(), reduced.matches)
        renderFrame()
      },
      reset: resetView,
      show(next) {
        if (show.mixer) show.mixer.stopAllAction()
        if (model) { effectGroup.remove(model); disposeScene(model) }
        model = next
        selected = null
        prepareModel(next)
        if (next) {
          effectGroup.add(next)
          next.updateMatrixWorld(true)
          startScan()
        } else {
          clip.constant = 100
          show.scan = null
          scanPlane.visible = false
        }
        resetView()
        notify()
      },
      exhibit(on) {
        show.exhibit = Boolean(on)
        controls.autoRotate = show.exhibit
        controls.autoRotateSpeed = 1.6
        notify()
      },
      explode(on) {
        if (!show.parts.length) return false
        show.exploded = Boolean(on)
        if (show.exploded && model?.userData.animated && !show.swapped) {
          // Bewegte Figur anhalten und durch die Körperteile in Ruhehaltung ersetzen.
          show.resumeAfter = show.playing
          show.playing = false
          show.mixer?.stopAllAction()
          model.userData.animRoot.traverse(object => { if (object.isSkinnedMesh) object.skeleton.pose() })
          model.userData.animRoot.visible = false
          show.group.visible = true
          show.swapped = true
        }
        zoomTarget = show.exploded ? Math.min(controls.maxDistance, initial.length() * 1.35) : initial.length()
        callbacks.current.sound?.('scan', true)
        notify()
        return true
      },
      scan() { startScan() },
      play(index = 0) {
        if (!show.mixer || !model?.userData.clips?.length) return false
        const clipData = model.userData.clips[Math.max(0, Math.min(index, model.userData.clips.length - 1))]
        const next = show.mixer.clipAction(clipData)
        if (show.action && show.action !== next) show.action.fadeOut(.3)
        if (show.swapped) return false
        next.reset().fadeIn(.3).play()
        show.action = next
        show.clipIndex = index
        show.playing = true
        notify()
        return true
      },
      pause() {
        if (!show.mixer) return false
        show.playing = false
        notify()
        return true
      },
      resume() {
        if (!show.mixer || !show.action || show.swapped) return false
        show.playing = true
        notify()
        return true
      },
      effect(name) {
        show.effect = ['float', 'pulse', 'glitch'].includes(name) ? name : 'none'
        setWireOpacity(.72)
        notify()
      },
      speed(value) {
        show.speed = THREE.MathUtils.clamp(Number(value) || 1, .1, 3)
        notify()
      },
    }
    if (control) control.current = engine.current
    return () => {
      engine.current = null
      if (control) control.current = null
      labelLayer?.remove()
      renderer.setAnimationLoop(null)
      resize.disconnect()
      controls.dispose()
      host.removeEventListener('keydown', key)
      canvas.removeEventListener('pointerdown', recordPointer)
      canvas.removeEventListener('pointermove', movePointer)
      canvas.removeEventListener('pointerup', releasePointer)
      disposeScene(scene)
      renderer.dispose()
      renderer.forceContextLoss()
      canvas.remove()
    }
  }, [rotation, signals, viewer, control])

  useLayoutEffect(() => {
    engine.current?.syncReactorDesign(reactorDesign, displayTarget)
  }, [reactorDesign, themeColor, themeOverride, paused, displayTarget])
  useEffect(() => { engine.current?.reset() }, [reset])

  useEffect(() => {
    if (!viewer || !engine.current) return
    const view = engine.current
    view.show(null)
    if (!file) return
    let stale = false
    onModel({ loading: true })
    import('./blueprint.js').then(({ loadBlueprint }) => loadBlueprint(file)).then(({ root, triangles, parts, pieces, clips }) => {
      if (stale) { disposeScene(root); return }
      view.show(root)
      onModel({ triangles, parts, pieces: pieces ?? 0, clips: clips ?? [], animated: Boolean(root.userData.animated) })
    }).catch(error => {
      if (!stale) onModel({ error: error.message || 'Das Modell konnte nicht gelesen werden.' })
    })
    return () => { stale = true }
  }, [file, onModel, viewer])

  return <div ref={container} className="hologram-canvas" tabIndex={0} role="group" data-reactor-design={viewer ? undefined : reactorDesign}
    aria-label={viewer ? 'Interaktiver 3D-Modell-Viewer' : 'Interaktiver 3D-Reactor'}>
    {unavailable && <div className="hologram-unavailable" role="status">WebGL 2 ist in diesem Fenster nicht verfügbar.</div>}
  </div>
}
