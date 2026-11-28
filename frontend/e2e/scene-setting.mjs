// SET-07 end to end: the aquarium scene level lives on the account (StudyPreferences).
//   node e2e/scene-setting.mjs
// 1. Settings: choose "calm" -> the account says calm, the band is still (no drifting light).
// 2. A fresh browser (no localStorage) signed in as the same user still gets calm.
// 3. Account set to "off" -> no band on the dashboard. Exit code = number of failures.
import { chromium } from '@playwright/test'

const BASE = process.env.E2E_BASE ?? 'http://localhost:5181'
const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL ?? 'chrome' })
let failures = 0
const check = (ok, what) => {
  console.log(`${ok ? 'pass' : 'FAIL'} ${what}`)
  if (!ok) failures += 1
}

const first = await browser.newContext({ viewport: { width: 1280, height: 800 } })
await first.request.post(`${BASE}/api/v1/auth/guest`)
await first.request.patch(`${BASE}/api/v1/auth/me`, { data: { language: 'en', theme: 'light' } })
const prefs0 = await (await first.request.get(`${BASE}/api/v1/settings/study-preferences`)).json()
check(
  prefs0.aquarium_scene === 'lively',
  `new account starts lively (got ${prefs0.aquarium_scene})`,
)

await first.addInitScript(() => localStorage.setItem('studymate.language', 'en'))
const page = await first.newPage()
await page.goto(`${BASE}/settings`, { waitUntil: 'networkidle' })
await page.getByRole('radio', { name: 'Appearance' }).click() // the settings tab
await page
  .getByRole('radiogroup', { name: 'Aquarium scenes' })
  .getByRole('radio', { name: 'Calm' })
  .click()
await page.waitForTimeout(800)
const prefs1 = await (await first.request.get(`${BASE}/api/v1/settings/study-preferences`)).json()
check(
  prefs1.aquarium_scene === 'calm',
  `Settings saves calm on the account (got ${prefs1.aquarium_scene})`,
)
await page.goto(`${BASE}/dashboard`, { waitUntil: 'networkidle' })
await page.waitForTimeout(600)
check((await page.locator('.tank-window').count()) === 1, 'calm: the band is there')
check((await page.locator('.caustic-drift').count()) === 0, 'calm: no drifting light')

// Same user, a new browser profile: nothing in localStorage, the account decides
const state = await first.storageState()
const second = await browser.newContext({
  viewport: { width: 1280, height: 800 },
  storageState: { cookies: state.cookies, origins: [] },
})
const page2 = await second.newPage()
await page2.goto(`${BASE}/dashboard`, { waitUntil: 'networkidle' })
await page2.waitForTimeout(600)
check(
  (await page2.locator('.caustic-drift').count()) === 0,
  'another device follows the account (calm)',
)
const copy = await page2.evaluate(() => localStorage.getItem('studymate.scenes'))
check(copy === 'calm', `the device copy follows the account (got ${copy})`)

await second.request.patch(`${BASE}/api/v1/settings/study-preferences`, {
  data: { aquarium_scene: 'off' },
})
await page2.reload({ waitUntil: 'networkidle' })
await page2.waitForTimeout(600)
check((await page2.locator('.tank-window').count()) === 0, 'off: no band')

await browser.close()
console.log(`${failures} failure(s)`)
process.exit(failures ? 1 : 0)
