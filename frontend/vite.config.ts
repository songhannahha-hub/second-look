import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Built into the Python package, so the desk runs without Node. The API stays on the same origin.
export default defineConfig({
  base: '/desk/',
  plugins: [react()],
  build: { outDir: '../secondlook/desk/static', emptyOutDir: true, assetsInlineLimit: 0 },
  server: { proxy: { '/desk/api': { target: 'http://127.0.0.1:8012', changeOrigin: true } } },
})
