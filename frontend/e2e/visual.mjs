// Headless visual loop (docs/agents/agent2/test-loop.md). Never drives a person's keyboard/mouse.
//
//   FRONTEND_ORIGIN=http://localhost:5181 uvicorn src.main:app --port 8011   (the CSRF check
//     rejects the chat POST from another origin, so the e2e backend must allow :5181)
//   npx vite --config e2e/vite.e2e.config.ts          (dev server on :5181 -> backend :8011)
//   node e2e/visual.mjs [label] [--views=dashboard,chat] [--widths=360,1280,3440] [--quick]
//
// For each view x width x theme x language x motion it saves a screenshot under
// e2e/shots/<label>/ and runs checks: axe-core (contrast and names), animations under reduced
// motion (opacity only, no infinite loops), "the penguin never takes a click" and keyboard focus.
// A summary is written to e2e/shots/<label>/summary.json; the exit code is the failure count.
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

import AxeBuilder from '@axe-core/playwright'
import { chromium } from '@playwright/test'

const BASE = process.env.E2E_BASE ?? 'http://localhost:5181'
const here = dirname(fileURLToPath(import.meta.url))
const args = process.argv.slice(2)
const label =
  args.find((a) => !a.startsWith('--')) ??
  new Date().toISOString().slice(0, 16).replace(/[:T]/g, '-')
const opt = (name, fallback) => {
  const hit = args.find((a) => a.startsWith(`--${name}=`))
  return hit ? hit.split('=')[1].split(',') : fallback
}
const quick = args.includes('--quick')

const VIEWS = {
  dashboard: '/dashboard',
  chat: '/chat',
  schedule: '/schedule',
  exams: '/exams',
  library: '/library',
  progress: '/progress',
  shop: '/shop',
  settings: '/settings',
  onboarding: '/onboarding',
  signin: '/signin',
  signup: '/signup',
  forgot: '/forgot-password',
  landing: '/',
  // CHT-17: the side chat's lesson tab (mock lesson via route) and the sheet of every chat part
  lesson: '/dashboard',
  parts: '/e2e/parts.html',
}
const views = opt('views', Object.keys(VIEWS))
const widths = opt('widths', ['360', '1280', '3440']).map(Number)
const themes = quick ? ['light', 'dark'] : opt('themes', ['light', 'dark'])
const langs = quick ? ['vi'] : opt('langs', ['vi', 'en'])
const motions = quick ? ['no-preference'] : opt('motions', ['no-preference', 'reduce'])
const PUBLIC = new Set(['signin', 'signup', 'forgot', 'landing', 'parts'])

const out = join(here, 'shots', label)
mkdirSync(out, { recursive: true })

// Open the Ask panel, send one message so a conversation exists, serve the mock lesson for it,
// then switch to the Lesson tab (the stub provider has no lesson of its own).
async function openLessonTab(page, lang) {
  await page.route('**/api/v1/chat/conversations/*/lesson', async (route) => {
    const { LESSON } = await page.evaluate(() => import('/src/pages/chat/parts/fixtures.ts'))
    await route.fulfill({ json: LESSON })
  })
  await page
    .getByRole('button', { name: lang === 'en' ? 'Ask StudyMate' : 'Hỏi StudyMate' })
    .click()
  await page.getByRole('dialog').getByRole('textbox').fill('hello')
  // Wait for the answer to finish (not a fixed pause: a wide screen is slower), so the
  // conversation exists before the Lesson tab asks for its lesson at every width.
  const answered = page.waitForResponse(
    (r) => r.url().includes('/api/v1/chat/stream') && r.request().method() === 'POST',
    { timeout: 15000 },
  )
  await page.keyboard.press('Enter')
  await answered
  await page.waitForTimeout(800)
  const lesson = page.waitForResponse(/\/api\/v1\/chat\/conversations\/\d+\/lesson/, {
    timeout: 8000,
  })
  await page.getByRole('tab', { name: lang === 'en' ? 'Lesson' : /Bài học/ }).click()
  await lesson
  await page.waitForTimeout(400)
}

const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL ?? 'chrome' })
const results = []
let failures = 0
const fail = (where, what) => {
  failures += 1
  results.push({ where, what })
  console.log(`FAIL ${where}: ${what}`)
}

// One guest account (sample data), shared by every private view.
const auth = await browser.newContext()
const guest = await auth.request.post(`${BASE}/api/v1/auth/guest`)
if (!guest.ok()) throw new Error(`guest sign-in failed: ${guest.status()}`)
const storage = await auth.storageState()
await auth.close()

for (const width of widths) {
  const height = width >= 3000 ? 1440 : width >= 1000 ? 800 : 780
  for (const theme of themes) {
    for (const lang of langs) {
      for (const motion of motions) {
        const ctx = await browser.newContext({
          viewport: { width, height },
          reducedMotion: motion,
          colorScheme: theme,
          storageState: storage,
        })
        await ctx.addInitScript((l) => localStorage.setItem('studymate.language', l), lang)
        const patch = await ctx.request.patch(`${BASE}/api/v1/auth/me`, {
          data: { theme, language: lang },
        })
        if (!patch.ok()) fail('setup', `PATCH /auth/me ${patch.status()}`)
        for (const view of views) {
          const page = await ctx.newPage()
          const where = `${view} ${width} ${theme} ${lang} ${motion}`
          const errors = []
          page.on('pageerror', (e) => errors.push(String(e)))
          // Public pages redirect a signed-in user, so they run signed out
          await ctx.clearCookies()
          if (!PUBLIC.has(view)) await ctx.addCookies(storage.cookies)
          const url = view === 'parts' ? `${VIEWS[view]}?theme=${theme}&lang=${lang}` : VIEWS[view]
          await page.goto(BASE + url, { waitUntil: 'networkidle' })
          if (view === 'lesson') await openLessonTab(page, lang)
          await page.waitForTimeout(motion === 'reduce' ? 600 : 2600) // let entries settle
          const file = `${view}-${width}-${theme}-${lang}${motion === 'reduce' ? '-reduced' : ''}.png`
          await page.screenshot({ path: join(out, file), fullPage: width < 3000 })
          if (errors.length) fail(where, `page errors: ${errors.join(' | ')}`)

          // Theme really applied (the app follows the signed-in user's theme)
          const applied = await page.evaluate(() => document.documentElement.dataset.theme)
          if (!PUBLIC.has(view) && applied !== theme) fail(where, `data-theme is ${applied}`)

          // Contrast and accessible names (one language is enough: both share the tokens)
          if (lang === langs[0] && motion === 'no-preference') {
            const axe = await new AxeBuilder({ page })
              .withRules(['color-contrast', 'button-name', 'link-name', 'image-alt', 'label'])
              .analyze()
            for (const v of axe.violations)
              fail(
                where,
                `axe ${v.id}: ${v.nodes
                  .slice(0, 3)
                  .map((n) => n.target.join(' '))
                  .join(' ; ')}`,
              )
          }

          // Reduced motion: only opacity may animate, nothing loops forever
          if (motion === 'reduce') {
            const bad = await page.evaluate(() =>
              document
                .getAnimations()
                .filter((a) => a.playState === 'running')
                .map((a) => {
                  const t = a.effect?.getTiming?.() ?? {}
                  const props = (a.effect?.getKeyframes?.() ?? []).flatMap((k) =>
                    Object.keys(k).filter(
                      (p) => !['offset', 'easing', 'composite', 'computedOffset'].includes(p),
                    ),
                  )
                  return {
                    name: a.animationName ?? a.transitionProperty ?? '',
                    iterations: t.iterations,
                    props: [...new Set(props)],
                  }
                })
                // movement is never allowed; an endless loop only as an opacity-only loader
                .filter((a) => a.props.some((p) => p !== 'opacity')),
            )
            if (bad.length) fail(where, `motion under reduce: ${JSON.stringify(bad).slice(0, 300)}`)
          }

          // The penguin never takes a click: the Ask button's centre hits the button
          const blocked = await page.evaluate(() => {
            const ask = [...document.querySelectorAll('button')].find(
              (b) =>
                b.closest('.fixed') &&
                b.querySelector('svg') &&
                b.className.includes('rounded-full bg-accent'),
            )
            if (!ask || !ask.offsetParent || document.querySelector('[role=dialog]')) return null
            const r = ask.getBoundingClientRect()
            const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)
            return hit && (hit === ask || ask.contains(hit))
              ? null
              : (hit?.outerHTML ?? 'nothing').slice(0, 120)
          })
          if (blocked) fail(where, `Ask button covered by ${blocked}`)

          // The tank window never overlaps content; its penguin is hidden under 768 px and only
          // one animated penguin (the band actor or the seat penguin) shows at a time
          const tank = await page.evaluate(() => {
            const band = document.querySelector('.tank-window')
            const content = document.querySelector('main .page-enter')
            if (!band || !content) return { band: false }
            const actor = band.querySelector('.penguin-actor')
            // rendered at all: a display:none ancestor leaves no boxes
            const actorShown = !!actor && actor.getClientRects().length > 0
            const seat = [...document.querySelectorAll('.fixed svg')].some(
              (s) =>
                s.closest('.hidden.md\\:block') &&
                getComputedStyle(s.closest('.hidden.md\\:block')).display !== 'none',
            )
            return {
              band: true,
              height: Math.round(band.getBoundingClientRect().height),
              overlap:
                band.getBoundingClientRect().bottom > content.getBoundingClientRect().top + 0.5,
              actorShown,
              seat,
            }
          })
          if (tank.band) {
            if (tank.overlap) fail(where, 'tank window overlaps content')
            if (width < 768 && tank.actorShown) fail(where, 'penguin actor shown under 768 px')
            if (tank.actorShown && tank.seat) fail(where, 'two penguin actors at once')
            results.push({ where, bandHeight: tank.height })
          }

          // Scene penguins never overlap a form or card (auth entrance, onboarding)
          const covered = await page.evaluate(() => {
            const cards = [...document.querySelectorAll('main form, main .rounded-sheet')].map(
              (el) => el.getBoundingClientRect(),
            )
            return [...document.querySelectorAll('.penguin-actor')]
              .filter((a) => a.getClientRects().length > 0 && !a.closest('.rounded-sheet'))
              .some((a) => {
                const r = a.getBoundingClientRect()
                return cards.some(
                  (c) =>
                    r.left < c.right && r.right > c.left && r.top < c.bottom && r.bottom > c.top,
                )
              })
          })
          if (covered) fail(where, 'scene penguin overlaps a form or card')

          // Keyboard focus: the first Tab lands on a visible control with a focus ring
          if (motion === 'no-preference' && lang === langs[0] && theme === themes[0]) {
            await page.keyboard.press('Tab')
            const focus = await page.evaluate(() => {
              const el = document.activeElement
              if (!el || el === document.body) return 'nothing focused'
              const s = getComputedStyle(el)
              return s.outlineStyle === 'none' && s.boxShadow === 'none'
                ? `no ring on ${el.tagName}`
                : null
            })
            if (focus) fail(where, `focus: ${focus}`)
          }
          results.push({ where, shot: file })
          await page.close()
        }
        await ctx.close()
      }
    }
  }
}
await browser.close()
writeFileSync(join(out, 'summary.json'), JSON.stringify({ failures, results }, null, 2))
console.log(`${failures} failure(s); shots in ${out}`)
process.exit(failures ? 1 : 0)
