// Screenshot the pose review sheet (e2e/poses.html) in both themes: node e2e/poses-shot.mjs
import { mkdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

import { chromium } from '@playwright/test'

const BASE = process.env.E2E_BASE ?? 'http://localhost:5181'
const out = join(dirname(fileURLToPath(import.meta.url)), 'shots', 'poses')
mkdirSync(out, { recursive: true })
const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL ?? 'chrome' })
const page = await browser.newPage({ viewport: { width: 900, height: 320 } })
for (const theme of ['light', 'dark']) {
  await page.goto(`${BASE}/e2e/poses.html?theme=${theme}`, { waitUntil: 'networkidle' })
  await page.screenshot({ path: join(out, `poses-${theme}.png`) })
}
await browser.close()
console.log(`poses in ${out}`)
