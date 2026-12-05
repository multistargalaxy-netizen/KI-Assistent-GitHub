import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { resolve } from 'node:path'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Absolute alias (cwd = frontend) so staged self-upgrade/preflight builds in a subfolder resolve the same files.
  resolve: { alias: { 'mediapipe-wasm': resolve(process.cwd(), 'node_modules/@mediapipe/tasks-vision/wasm') } },
  server: {
    host: '127.0.0.1', port: 5173, strictPort: true,
    proxy: { '/api/identity/avatar': 'http://127.0.0.1:8765' },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('/three/build/three.core.js')) return 'three-core'
          if (id.includes('/three/build/three.module.js')) return 'three-renderer'
        },
      },
    },
  },
})
