import { resolve } from 'node:path'
import { defineConfig, loadEnv } from 'vite'

// The dev server proxies /api to FastAPI so cookies stay same-origin.
// In production (Vercel), set VITE_API_ORIGIN=https://api.studymatee.id.vn so api.js and
// media/download links talk directly to the Render backend without breaking local dev.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, import.meta.dirname, '')
  const apiOrigin = (env.VITE_API_ORIGIN || process.env.VITE_API_ORIGIN || '').replace(/\/+$/, '')
  return {
    plugins: [
      {
        name: 'studymate-api-origin',
        transformIndexHtml(html) {
          return html.replace(/__SM_API_ORIGIN__/g, apiOrigin)
        },
      },
    ],
    server: {
      port: 5173,
      proxy: { '/api': { target: 'http://localhost:8000', ws: true } },
    },
    build: {
      rollupOptions: {
        input: { main: resolve(import.meta.dirname, 'index.html') },
      },
    },
  }
})
