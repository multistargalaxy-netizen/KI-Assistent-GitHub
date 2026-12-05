import { FilesetResolver, HandLandmarker } from '@mediapipe/tasks-vision'
import simdLoader from 'mediapipe-wasm/vision_wasm_internal.js?url'
import simdBinary from 'mediapipe-wasm/vision_wasm_internal.wasm?url'
import basicLoader from 'mediapipe-wasm/vision_wasm_nosimd_internal.js?url'
import basicBinary from 'mediapipe-wasm/vision_wasm_nosimd_internal.wasm?url'

export async function makeLandmarker(signal) {
  const [simd, model] = await Promise.all([
    FilesetResolver.isSimdSupported(),
    fetch('/assets/hologram/hand_landmarker.task', { signal }),
  ])
  if (!model.ok) throw new Error('Das lokale Handmodell fehlt. Führe npm run setup:hologram aus und baue das HUD neu.')
  return HandLandmarker.createFromOptions({
    wasmLoaderPath: simd ? simdLoader : basicLoader,
    wasmBinaryPath: simd ? simdBinary : basicBinary,
  }, {
    baseOptions: { modelAssetBuffer: new Uint8Array(await model.arrayBuffer()), delegate: 'CPU' },
    runningMode: 'VIDEO', numHands: 1,
  })
}


