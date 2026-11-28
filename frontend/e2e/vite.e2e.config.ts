// A second dev server for the headless visual checks (docs/agents/agent2/test-loop.md), so they
// never touch the dev servers a person is running on 5173/8000.
// Run: npx vite --config e2e/vite.e2e.config.ts   (backend: uvicorn on E2E_API, default :8011)
import { mergeConfig } from 'vite'

import base from '../vite.config'

export default mergeConfig(base, {
  server: {
    port: 5181,
    strictPort: true,
    proxy: { '/api': process.env.E2E_API ?? 'http://localhost:8011' },
  },
})
