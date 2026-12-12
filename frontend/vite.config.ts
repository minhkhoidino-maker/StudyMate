/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { resolve } from 'node:path'
import { defineConfig } from 'vite'

// The dev server proxies /api to FastAPI so cookies stay same-origin.
// index.html is the v9 studio (ADR 0022); v7.html keeps the React UI of ADR 0021 until v9 is wired.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: { '/api': { target: 'http://localhost:8000', ws: true } },
  },
  build: {
    rollupOptions: {
      input: { main: resolve(__dirname, 'index.html'), v7: resolve(__dirname, 'v7.html') },
    },
  },
  // vitest's default "forks" and "threads" pools failed to start any suite on Node 26 (Windows,
  // 2026-11-21: "Cannot read properties of undefined (reading 'config')"); vmThreads works.
  test: { pool: 'vmThreads' },
})
