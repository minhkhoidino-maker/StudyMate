import { resolve } from 'node:path'
import { defineConfig } from 'vite'

// The dev server proxies /api to FastAPI so cookies stay same-origin.
// index.html is the v9 studio file, wired to the API by public/studio/api.js (ADR 0022).
export default defineConfig({
  server: {
    port: 5173,
    proxy: { '/api': { target: 'http://localhost:8000', ws: true } },
  },
  build: {
    rollupOptions: {
      input: { main: resolve(import.meta.dirname, 'index.html') },
    },
  },
})
