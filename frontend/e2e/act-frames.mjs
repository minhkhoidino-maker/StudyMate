// Frames of the penguin's page-start act, for a slow-motion review (Emil: look frame by frame).
//   node e2e/act-frames.mjs [scene=dashboard] [theme=light] [width=1280]
// Saves e2e/shots/acts/<scene>-<theme>-<ms>.png crops of the tank window at fixed times.
import { mkdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

import { chromium } from '@playwright/test'

const BASE = process.env.E2E_BASE ?? 'http://localhost:5181'
const [scene = 'dashboard', theme = 'light', width = '1280'] = process.argv.slice(2)
const out = join(dirname(fileURLToPath(import.meta.url)), 'shots', 'acts')
mkdirSync(out, { recursive: true })

const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL ?? 'chrome' })
const ctx = await browser.newContext({ viewport: { width: Number(width), height: 800 } })
await ctx.request.post(`${BASE}/api/v1/auth/guest`)
await ctx.request.patch(`${BASE}/api/v1/auth/me`, { data: { theme, language: 'vi' } })
const page = await ctx.newPage()
const PUBLIC = { landing: '/', entrance: '/signin' }
let t0
if (PUBLIC[scene]) {
  // signed-out pages: load directly (a signed-in user is redirected away)
  await ctx.clearCookies()
  t0 = Date.now()
  await page.goto(BASE + PUBLIC[scene])
} else {
  // start on another page, then navigate client-side so the act plays on a settled shell
  await page.goto(`${BASE}/${scene === 'settings' ? 'dashboard' : 'settings'}`, {
    waitUntil: 'networkidle',
  })
  await page.waitForTimeout(500)
  t0 = Date.now()
  await page.evaluate((path) => {
    history.pushState({}, '', path)
    dispatchEvent(new PopStateEvent('popstate'))
  }, `/${scene}`)
}
for (const ms of [150, 500, 900, 1300, 1700, 2400]) {
  await page.waitForTimeout(Math.max(0, ms - (Date.now() - t0)))
  const band = page.locator(`[data-scene="${scene}"]`).first()
  await band.screenshot({ path: join(out, `${scene}-${theme}-${String(ms).padStart(4, '0')}.png`) })
}
await browser.close()
console.log(`frames in ${out}`)
