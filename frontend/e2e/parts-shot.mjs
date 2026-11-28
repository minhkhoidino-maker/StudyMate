// CHT-17 review sheet in every combination, with axe and a keyboard check of the lesson tree.
//   node e2e/parts-shot.mjs [label]
// Shots: e2e/shots/<label>/parts-<width>-<theme>-<lang>[-reduced].png. Exit code = failures.
import { mkdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

import AxeBuilder from '@axe-core/playwright'
import { chromium } from '@playwright/test'

const BASE = process.env.E2E_BASE ?? 'http://localhost:5181'
const label = process.argv[2] ?? 'parts'
const out = join(dirname(fileURLToPath(import.meta.url)), 'shots', label)
mkdirSync(out, { recursive: true })
const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL ?? 'chrome' })
let failures = 0
const fail = (where, what) => {
  failures += 1
  console.log(`FAIL ${where}: ${what}`)
}

for (const width of [360, 1280, 3440]) {
  for (const theme of ['light', 'dark']) {
    for (const lang of ['vi', 'en']) {
      for (const motion of ['no-preference', 'reduce']) {
        const where = `${width} ${theme} ${lang} ${motion}`
        const ctx = await browser.newContext({
          viewport: { width, height: width > 3000 ? 1440 : 900 },
          reducedMotion: motion,
        })
        const page = await ctx.newPage()
        const errors = []
        page.on('pageerror', (e) => errors.push(String(e)))
        await page.goto(`${BASE}/e2e/parts.html?theme=${theme}&lang=${lang}`, {
          waitUntil: 'networkidle',
        })
        await page.waitForTimeout(700)
        if (errors.length) fail(where, errors.join(' | '))
        const name = `parts-${width}-${theme}-${lang}${motion === 'reduce' ? '-reduced' : ''}.png`
        await page.screenshot({ path: join(out, name), fullPage: true })

        if (motion === 'no-preference' && lang === 'vi') {
          const axe = await new AxeBuilder({ page })
            .withRules(['color-contrast', 'button-name', 'link-name', 'label', 'aria-allowed-attr', 'aria-valid-attr-value', 'nested-interactive'])
            .analyze()
          for (const v of axe.violations)
            fail(where, `axe ${v.id}: ${v.nodes.slice(0, 3).map((n) => n.target.join(' ')).join(' ; ')}`)
        }

        if (motion === 'reduce') {
          const moving = await page.evaluate(() =>
            document
              .getAnimations()
              .filter((a) => a.playState === 'running')
              .flatMap((a) => (a.effect?.getKeyframes?.() ?? []).flatMap((k) => Object.keys(k)))
              .filter((p) => !['offset', 'easing', 'composite', 'computedOffset', 'opacity'].includes(p)),
          )
          if (moving.length) fail(where, `movement under reduced motion: ${[...new Set(moving)]}`)
        }

        // Keyboard: focus the current step, ArrowDown moves to the next step, Home to the first
        if (width === 1280 && theme === 'light' && motion === 'no-preference' && lang === 'vi') {
          await page.locator('[aria-current="step"]').focus()
          await page.keyboard.press('ArrowDown')
          const next = await page.evaluate(() => document.activeElement?.textContent ?? '')
          if (!next.includes('Toán tử *')) fail(where, `ArrowDown went to "${next}"`)
          await page.keyboard.press('Home')
          const first = await page.evaluate(() => document.activeElement?.textContent ?? '')
          if (!first.includes('Biến là gì')) fail(where, `Home went to "${first}"`)
          await page.screenshot({ path: join(out, 'parts-focus-step.png') })
        }
        await ctx.close()
      }
    }
  }
}
await browser.close()
console.log(`${failures} failure(s); shots in ${out}`)
process.exit(failures ? 1 : 0)
