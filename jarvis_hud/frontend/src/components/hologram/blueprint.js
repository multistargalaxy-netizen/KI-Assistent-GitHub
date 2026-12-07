import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { STLLoader } from 'three/addons/loaders/STLLoader.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'
import { disposeScene } from './reactorScene.js'

const SOLID = { color: 0x16859e, transparent: true, opacity: .14, depthWrite: false, side: THREE.DoubleSide }
const WIRE = { color: 0x54defa, transparent: true, opacity: .72 }
const LIMIT = 600000
const MAX_PIECES = 48

function triangleCount(object) {
  const count = (object.geometry.index?.count ?? object.geometry.attributes.position.count) / 3
  return count * (object.isInstancedMesh ? object.count : 1)
}

function fit(root, target) {
  const box = new THREE.Box3().setFromObject(target)
  const size = box.getSize(new THREE.Vector3())
  const extent = Math.max(size.x, size.y, size.z)
  if (!Number.isFinite(extent) || extent <= 0) throw new Error('Das Modell enthält keine darstellbare Geometrie.')
  root.scale.setScalar(3.65 / extent)
  root.position.copy(box.getCenter(new THREE.Vector3())).multiplyScalar(-root.scale.x)
}

// Ein Hologramm-Teil: halbtransparente Fläche plus leuchtendes Drahtgitter, feste Grundmatrix für die Explosionsansicht.
function makePart(geometry, matrix, name) {
  const mesh = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial(SOLID))
  const lines = new THREE.LineSegments(new THREE.WireframeGeometry(geometry), new THREE.LineBasicMaterial(WIRE))
  lines.raycast = () => {}
  mesh.add(lines)
  mesh.userData.wire = lines
  mesh.name = name
  mesh.matrix.copy(matrix)
  mesh.matrixAutoUpdate = false
  mesh.userData.base = mesh.matrix.clone()
  return mesh
}

function triangleVertices(geometry) {
  const index = geometry.index
  const count = index ? index.count : geometry.attributes.position.count
  return { count: count / 3, vertex: index ? corner => index.getX(corner) : corner => corner }
}

function subGeometry(geometry, triangles, vertex) {
  const source = geometry.attributes.position
  const positions = new Float32Array(triangles.length * 9)
  let offset = 0
  for (const triangle of triangles) {
    for (let corner = 0; corner < 3; corner++) {
      const id = vertex(triangle * 3 + corner)
      positions[offset++] = source.getX(id)
      positions[offset++] = source.getY(id)
      positions[offset++] = source.getZ(id)
    }
  }
  const result = new THREE.BufferGeometry()
  result.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  return result
}

function limitGroups(groups, restName) {
  const sorted = [...groups].sort((a, b) => b.triangles.length - a.triangles.length)
  if (sorted.length <= MAX_PIECES) return sorted
  const kept = sorted.slice(0, MAX_PIECES - 1)
  kept.push({ name: restName, triangles: sorted.slice(MAX_PIECES - 1).flatMap(group => group.triangles) })
  return kept
}

// Unverbundene Inseln eines Netzes finden (Hut, Schwert, Knöpfe …).
function splitIslands(geometry, name) {
  const { count, vertex } = triangleVertices(geometry)
  if (count < 2 || count > 400000) return null
  const position = geometry.attributes.position
  geometry.computeBoundingBox()
  const scale = 1e5 / Math.max(geometry.boundingBox.getSize(new THREE.Vector3()).length(), 1e-9)
  const keys = new Map()
  const welded = new Int32Array(position.count)
  for (let id = 0; id < position.count; id++) {
    const key = Math.round(position.getX(id) * scale) + ',' + Math.round(position.getY(id) * scale) + ',' + Math.round(position.getZ(id) * scale)
    let target = keys.get(key)
    if (target === undefined) { target = keys.size; keys.set(key, target) }
    welded[id] = target
  }
  const parent = new Int32Array(keys.size)
  for (let id = 0; id < parent.length; id++) parent[id] = id
  const find = id => {
    while (parent[id] !== id) { parent[id] = parent[parent[id]]; id = parent[id] }
    return id
  }
  for (let triangle = 0; triangle < count; triangle++) {
    const a = find(welded[vertex(triangle * 3)])
    const b = find(welded[vertex(triangle * 3 + 1)])
    const c = find(welded[vertex(triangle * 3 + 2)])
    parent[b] = a
    parent[find(c)] = find(a)
  }
  const groups = new Map()
  for (let triangle = 0; triangle < count; triangle++) {
    const root = find(welded[vertex(triangle * 3)])
    if (!groups.has(root)) groups.set(root, [])
    groups.get(root).push(triangle)
  }
  if (groups.size < 2) return null
  const list = limitGroups([...groups.values()].map(triangles => ({ name, triangles })), 'Kleinteile')
  return list.map((group, index) => ({ geometry: subGeometry(geometry, group.triangles, vertex),
    name: group.name === 'Kleinteile' ? 'Kleinteile' : `${name} · Teil ${index + 1}` }))
}

function bodyRegion(bone) {
  const raw = String(bone || '')
  const name = raw.toLowerCase().replace(/^mixamorig\d*[:_]?/, '').replace(/^(def|org|mch|bip\d*|armature)[-_.: ]*/, '')
  const side = /left|links/.test(name) || /(^|[_.\s-])l([_.\s-]|\d|$)/.test(name) ? ' links'
    : /right|rechts/.test(name) || /(^|[_.\s-])r([_.\s-]|\d|$)/.test(name) ? ' rechts' : ''
  if (/head|neck|jaw|eye|tongue|teeth|kopf|hals|hair|(^|[^a-z])ears?([^a-z]|$)/.test(name)) return 'Kopf'
  if (/hand|finger|thumb|index|middle|ring|pinky|wrist/.test(name)) return 'Hand' + side
  if (/arm|shoulder|clavicle|elbow|schulter/.test(name)) return 'Arm' + side
  if (/foot|toe|ankle|fuss|fuß/.test(name)) return 'Fuß' + side
  if (/leg|thigh|knee|calf|shin|bein/.test(name)) return 'Bein' + side
  if (/spine|chest|hips|pelvis|torso|body|root|abdomen|belly|rumpf|waist/.test(name)) return 'Rumpf'
  if (/tail|schwanz/.test(name)) return 'Schwanz'
  if (/wing|fluegel|flügel/.test(name)) return 'Flügel' + side
  return raw.replace(/^mixamorig\d*[:_]?/i, '').replace(/[_]+/g, ' ').trim() || 'Teil'
}

// Figuren mit Skelett entlang der Knochen in Körperteile aufteilen.
function splitByBones(object) {
  const geometry = object.geometry
  const skinIndex = geometry.attributes.skinIndex
  const skinWeight = geometry.attributes.skinWeight
  if (!object.isSkinnedMesh || !skinIndex || !skinWeight || !object.skeleton?.bones?.length) return null
  const { count, vertex } = triangleVertices(geometry)
  const dominant = id => {
    let best = 0, weight = -1
    for (let slot = 0; slot < skinIndex.itemSize; slot++) {
      const value = skinWeight.getComponent(id, slot)
      if (value > weight) { weight = value; best = skinIndex.getComponent(id, slot) }
    }
    return best
  }
  const regions = new Map()
  for (let triangle = 0; triangle < count; triangle++) {
    const votes = [dominant(vertex(triangle * 3)), dominant(vertex(triangle * 3 + 1)), dominant(vertex(triangle * 3 + 2))]
    const bone = votes[1] === votes[2] ? votes[1] : votes[0]
    const region = bodyRegion(object.skeleton.bones[bone]?.name)
    if (!regions.has(region)) regions.set(region, [])
    regions.get(region).push(triangle)
  }
  if (regions.size < 2) return null
  return limitGroups([...regions].map(([name, triangles]) => ({ name, triangles })), 'Weitere Teile')
    .map(group => ({ geometry: subGeometry(geometry, group.triangles, vertex), name: group.name }))
}

// Teile für die Explosionsansicht aus einer Liste von Netzen bauen.
function buildPieces(entries, file) {
  const skinned = entries.some(entry => entry.object.isSkinnedMesh)
  const pieces = []
  for (const entry of entries) {
    const name = entry.object.name || file.name
    const split = skinned && entries.length < 8 ? splitByBones(entry.object) : null
    if (split) {
      entry.geometry?.dispose()
      for (const part of split) pieces.push(makePart(part.geometry, entry.matrix, part.name))
    } else {
      pieces.push(makePart(entry.geometry ?? entry.object.geometry.clone(), entry.matrix, name))
    }
  }
  if (pieces.length === 1) {
    const islands = splitIslands(pieces[0].geometry, pieces[0].name)
    if (islands) {
      const matrix = pieces[0].userData.base
      disposeScene(pieces[0])
      return islands.map(part => makePart(part.geometry, matrix, part.name))
    }
  }
  return pieces
}

// Animierte GLB-Modelle: Szenengraph bleibt erhalten, damit Knochen und Knoten sich bewegen können.
// Zusätzlich gibt es eine unsichtbare Teile-Gruppe in Ruhehaltung für die Explosionsansicht.
function buildAnimated(gltf, file) {
  const scene = gltf.scene
  const meshes = []
  let triangles = 0
  scene.updateMatrixWorld(true)
  scene.traverse(object => {
    if (!object.isMesh || !object.geometry?.attributes?.position) return
    triangles += triangleCount(object)
    if (triangles > LIMIT) throw new Error('Das Modell überschreitet das Limit von 600.000 Dreiecken.')
    meshes.push(object)
  })
  if (!triangles) throw new Error('Das Modell enthält keine darstellbare Geometrie.')
  const pieces = buildPieces(meshes.filter(object => !object.isInstancedMesh)
    .map(object => ({ object, matrix: object.matrixWorld.clone() })), file)
  for (const object of meshes) {
    object.material = new THREE.MeshBasicMaterial(SOLID)
    const wireMaterial = new THREE.MeshBasicMaterial({ ...WIRE, wireframe: true })
    let wire
    if (object.isSkinnedMesh) {
      wire = new THREE.SkinnedMesh(object.geometry, wireMaterial)
      wire.bind(object.skeleton, object.bindMatrix)
      wire.bindMode = object.bindMode
    } else {
      wire = new THREE.Mesh(object.geometry, wireMaterial)
    }
    wire.raycast = () => {}
    wire.frustumCulled = false
    object.frustumCulled = false
    object.add(wire)
    object.userData.wire = wire
    object.name = object.name || file.name
  }
  const root = new THREE.Group()
  root.add(scene)
  const explodeGroup = new THREE.Group()
  explodeGroup.visible = false
  for (const piece of pieces) explodeGroup.add(piece)
  root.add(explodeGroup)
  scene.updateMatrixWorld(true)
  fit(root, scene)
  root.userData = { animated: true, clips: gltf.animations, animRoot: scene, pickables: meshes,
    explodeGroup: pieces.length > 1 ? explodeGroup : null }
  return { root, triangles: Math.round(triangles), parts: meshes.length, pieces: pieces.length > 1 ? pieces.length : 0,
    clips: gltf.animations.map((clip, index) => clip.name || `Animation ${index + 1}`) }
}

export async function loadBlueprint(file) {
  const filename = file.name.toLowerCase()
  if (!filename.endsWith('.stl') && !filename.endsWith('.glb')) throw new Error('Wähle eine .glb- oder .stl-Datei.')
  if (!file.size || file.size > 64 * 1024 * 1024) throw new Error('Modelldateien dürfen bis zu 64 MiB groß sein.')
  const data = await file.arrayBuffer()
  const manager = new THREE.LoadingManager()
  manager.setURLModifier(url => {
    if (/^(blob:|data:)/i.test(url)) return url
    throw new Error('Das Modell verweist auf externe Ressourcen. Exportiere eine eigenständige GLB-Datei.')
  })
  let source
  let gltf = null
  if (filename.endsWith('.stl')) {
    source = new THREE.Mesh(new STLLoader().parse(data))
    source.name = file.name.replace(/\.stl$/i, '')
  } else {
    const loader = new GLTFLoader(manager).setMeshoptDecoder(MeshoptDecoder)
    loader.register(parser => ({
      name: 'Solaris_II_Blueprint',
      beforeRoot() {
        for (const mesh of parser.json.meshes ?? []) {
          for (const primitive of mesh.primitives) delete primitive.material
        }
      },
    }))
    gltf = await loader.parseAsync(data, '')
    source = gltf.scene
  }
  if (gltf?.animations?.length) {
    try {
      return buildAnimated(gltf, file)
    } catch (error) {
      disposeScene(source)
      throw error
    }
  }
  const root = new THREE.Group()
  let triangles = 0
  try {
    source.updateMatrixWorld(true)
    const entries = []
    source.traverse(object => {
      if (!object.isMesh || !object.geometry.attributes.position) return
      triangles += triangleCount(object)
      if (triangles > LIMIT) throw new Error('Das Modell überschreitet das Limit von 600.000 Dreiecken.')
      const local = new THREE.Matrix4()
      for (let index = 0; index < (object.isInstancedMesh ? object.count : 1); index++) {
        const matrix = object.matrixWorld.clone()
        if (object.isInstancedMesh) {
          object.getMatrixAt(index, local)
          matrix.multiply(local)
        }
        entries.push({ object, matrix, geometry: object.geometry.clone() })
      }
    })
    if (!triangles) throw new Error('Das Modell enthält keine darstellbare Geometrie.')
    for (const piece of buildPieces(entries, file)) root.add(piece)
    root.updateMatrixWorld(true)
    fit(root, root)
    root.userData = { animated: false, clips: [], pickables: [...root.children], explodeGroup: root }
    return { root, triangles: Math.round(triangles), parts: root.children.length, pieces: root.children.length > 1 ? root.children.length : 0, clips: [] }
  } catch (error) {
    disposeScene(root)
    throw error
  } finally {
    disposeScene(source)
  }
}
