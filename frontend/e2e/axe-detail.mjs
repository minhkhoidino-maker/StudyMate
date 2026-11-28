// Print axe color-contrast details for one view: node e2e/axe-detail.mjs /schedule [light|dark] [width]
import AxeBuilder from '@axe-core/playwright'
import { chromium } from '@playwright/test'

const BASE = process.env.E2E_BASE ?? 'http://localhost:5181'
const [path = '/dashboard', theme = 'light', width = '1280'] = process.argv.slice(2)
const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL ?? 'chrome' })
const ctx = await browser.newContext({ viewport: { width: Number(width), height: 800 } })
await ctx.request.post(`${BASE}/api/v1/auth/guest`)
await ctx.request.patch(`${BASE}/api/v1/auth/me`, { data: { theme, language: 'vi' } })
const page = await ctx.newPage()
// pass the path without its leading slash on Git Bash (it rewrites "/x" into a Windows path)
await page.goto(`${BASE}/${path.replace(/^\/+/, '')}`, { waitUntil: 'networkidle' })
await page.waitForTimeout(2500)
const axe = await new AxeBuilder({ page }).withRules(['color-contrast']).analyze()
for (const v of axe.violations)
  for (const n of v.nodes)
    console.log(n.target.join(' '), '\n  ', n.failureSummary?.replace(/\s+/g, ' '))
await browser.close()
