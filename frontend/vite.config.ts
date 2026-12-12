/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The dev server proxies /api to FastAPI so cookies stay same-origin.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: { '/api': { target: 'http://localhost:8000', ws: true } },
  },
  // vitest's default "forks" and "threads" pools failed to start any suite on Node 26 (Windows,
  // 2026-11-21: "Cannot read properties of undefined (reading 'config')"); vmThreads works.
  test: { pool: 'vmThreads' },
})
