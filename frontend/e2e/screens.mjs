// Capture screenshots of key pages with the seeded demo account (node e2e/screens.mjs [outDir]).
// Requires: backend + vite running, scripts/seed_demo.py executed.
import { chromium } from '@playwright/test'
import fs from 'node:fs'

const out = process.argv[2] || 'screenshots'
fs.mkdirSync(out, { recursive: true })
const pages = [
  ['dashboard', '/app'], ['explorer', '/app/explorer'], ['dashboards', '/app/dashboards'], ['insights', '/app/insights'],
  ['anomalies', '/app/anomalies'], ['forecasting', '/app/forecasting'], ['ai', '/app/ai'], ['executive', '/app/executive-summary'],
  ['profiling', '/app/profiling'], ['cleaning', '/app/cleaning'], ['reports', '/app/reports'], ['datasets', '/app/datasets'],
]
const browser = await chromium.launch()
for (const theme of ['light', 'dark']) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 }, colorScheme: theme })
  const page = await ctx.newPage()
  await page.addInitScript((t) => localStorage.setItem('iq-theme', t), theme)
  await page.goto('http://localhost:5173/login')
  await page.getByLabel('Email').fill('demo@insightiq.dev')
  await page.locator('input[type=password]').fill('DemoPass123!')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.waitForURL(/\/app/)
  for (const [name, url] of pages) {
    if (theme === 'dark' && !['dashboard', 'explorer', 'forecasting', 'anomalies'].includes(name)) continue
    await page.getByRole('navigation').locator(`a[href="${url}"]`).first().click()
    await page.waitForLoadState('networkidle').catch(() => {})
    await page.waitForTimeout(1800)
    if (theme === 'light' && name === 'anomalies' && await page.getByText('No results yet').isVisible()) {
      await page.getByRole('button', { name: 'Detect anomalies' }).click()
      await page.getByText('Flagged records').waitFor({ timeout: 120000 })
      await page.waitForTimeout(1500)
    }
    if (theme === 'light' && name === 'forecasting' && await page.getByText('No forecast yet').isVisible()) {
      await page.getByRole('button', { name: 'Run forecast' }).click()
      await page.getByText('Model comparison').waitFor({ timeout: 120000 })
      await page.waitForTimeout(1500)
    }
    if (theme === 'light' && name === 'ai') {
      await page.getByLabel('Question').fill('Which region has the highest profit margin?')
      await page.getByRole('button', { name: 'Send' }).click()
      await page.getByText(/Result table/).waitFor({ timeout: 90000 })
      await page.waitForTimeout(1500)
    }
    await page.screenshot({ path: `${out}/${name}-${theme}.png`, fullPage: true })
  }
  // open the seeded dashboard
  if (theme === 'light') {
    await page.getByRole('navigation').locator('a[href="/app/dashboards"]').click()
    await page.getByRole('link', { name: 'Sales overview' }).click()
    await page.waitForTimeout(2500)
    await page.screenshot({ path: `${out}/dashboard-view-light.png`, fullPage: true })
  }
  await ctx.close()
}
// mobile
const m = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 })
const mp = await m.newPage()
await mp.goto('http://localhost:5173/login')
await mp.getByLabel('Email').fill('demo@insightiq.dev')
await mp.locator('input[type=password]').fill('DemoPass123!')
await mp.getByRole('button', { name: 'Sign in' }).click()
await mp.waitForURL(/\/app/)
await mp.waitForTimeout(2500)
await mp.screenshot({ path: `${out}/dashboard-mobile.png`, fullPage: true })
await browser.close()
console.log('saved to', out)
