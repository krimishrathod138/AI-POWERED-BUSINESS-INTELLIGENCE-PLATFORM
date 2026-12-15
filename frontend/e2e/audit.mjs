// Full-app audit as a brand-new user: node e2e/audit.mjs [outDir] [scenario]
// scenario: "expenses" (purchase register only, default) | "sales" (sales + expenses)
// Visits every page, triggers the main actions, records console errors, failed API calls and visible errors.
import { chromium } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'

const out = process.argv[2] || 'audit'
const scenario = process.argv[3] || 'expenses'
fs.mkdirSync(out, { recursive: true })
const SAMPLE = path.resolve('..', 'data', 'sample')
const issues = []
const note = (page, kind, detail) => { issues.push({ page, kind, detail: String(detail).slice(0, 400) }) }
let current = 'start'

const browser = await chromium.launch()
const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } })
const page = await ctx.newPage()
page.on('console', (m) => { if (m.type() === 'error' && !/Download the React DevTools/.test(m.text())) note(current, 'console', m.text()) })
page.on('pageerror', (e) => note(current, 'pageerror', e.message))
page.on('response', async (r) => {
  if (r.url().includes('/api/') && r.status() >= 400 && !(r.status() === 401 && r.url().includes('/auth/refresh'))) {
    let body = ''
    try { body = (await r.text()).slice(0, 200) } catch {}
    note(current, `http ${r.status()}`, `${r.request().method()} ${r.url().replace(/^.*\/api\/v1/, '')} ${body}`)
  }
})

async function shot(name) { await page.screenshot({ path: `${out}/${name}.png`, fullPage: true }) }
async function settle(ms = 1500) { await page.waitForLoadState('networkidle').catch(() => {}); await page.waitForTimeout(ms) }
async function visibleErrors(name) {
  const txt = await page.locator('main').innerText().catch(() => '')
  for (const pat of [/something went wrong/i, /failed/i, /error/i, /not found/i, /cannot/i, /couldn't/i, /no data/i, /unavailable/i, /NaN|undefined|null%|\[object Object\]/]) {
    const m = txt.match(new RegExp(`[^\\n]*${pat.source}[^\\n]*`, pat.flags.replace('g', '')))
    if (m) note(name, 'visible-text', m[0].trim())
  }
}
async function step(name, fn) {
  current = name
  try { await fn() } catch (e) { note(name, 'step-failed', e.message.split('\n')[0]) }
  await settle(800)
  await visibleErrors(name)
  await shot(name)
}
const nav = async (url) => { await page.goto(`http://localhost:5173${url}`); await settle() }

// --- register a fresh user and workspace
const email = `audit${Date.now()}@example.com`
await step('register', async () => {
  await nav('/register')
  await page.getByLabel(/full name/i).fill('Audit User')
  await page.getByLabel(/email/i).fill(email)
  const pw = page.locator('input[type=password]')
  for (let i = 0; i < await pw.count(); i++) await pw.nth(i).fill('StrongPass1!')
  await page.getByRole('button', { name: /create account|register|sign up/i }).click()
  await page.waitForURL(/\/app/, { timeout: 20000 })
})
await step('workspaces', async () => {
  await nav('/app/workspaces')
  const btn = page.getByRole('button', { name: /new workspace|create workspace/i }).first()
  if (await btn.isVisible().catch(() => false)) {
    await btn.click()
    await page.getByLabel(/name/i).first().fill('Audit Co')
    await page.getByRole('button', { name: /^save$/i }).click()
    // .first() would match the hidden <option> in the workspace switcher; wait for a visible one.
    await page.locator('main').getByText('Audit Co').first().waitFor({ state: 'visible', timeout: 15000 })
    await settle()
  }
})

async function upload(file, sheet) {
  await nav('/app/upload')
  await page.getByTestId('file-input').setInputFiles(path.join(SAMPLE, file))
  await page.getByRole('button', { name: 'Import dataset' }).waitFor({ timeout: 60000 })
  if (sheet) await page.locator('select').first().selectOption(sheet).catch(() => {})
  await settle(1000)
  await page.getByRole('button', { name: 'Import dataset' }).click()
  await page.waitForURL(/\/app\/datasets\//, { timeout: 30000 })
  await page.getByText(/Current version/).first().waitFor({ timeout: 180000 })
}
await step('upload-purchase', () => upload('Purchase_Register_Demo.xlsx', 'Inward '))
if (scenario === 'sales') {
  await step('upload-sales', () => upload('Sales_Sample_3k.csv'))
  await step('upload-expenses', () => upload('Expenses.xlsx', 'Expenses'))
}
await step('dataset-detail', async () => {
  for (const t of ['Columns', 'Business metric mapping', /Versions/]) {
    await page.getByRole('tab', { name: t }).or(page.getByRole('button', { name: t })).first().click().catch(() => {})
    await settle(500)
  }
})

for (const [name, url] of [['home', '/app'], ['datasets', '/app/datasets'], ['profiling', '/app/profiling'], ['cleaning', '/app/cleaning'],
  ['explorer', '/app/explorer'], ['insights', '/app/insights'], ['executive-summary', '/app/executive-summary'],
  ['export-history', '/app/exports'], ['profile', '/app/profile'], ['settings', '/app/settings'], ['admin', '/app/admin']]) {
  await step(name, () => nav(url))
}
await step('explorer-run', async () => {
  await nav('/app/explorer')
  const run = page.getByRole('button', { name: /run|apply/i }).first()
  if (await run.isVisible().catch(() => false)) await run.click()
  await settle(2500)
})
await step('explorer-correlation', async () => {  // heatmap + visualMap (modular ECharts must include both)
  await page.getByRole('tab', { name: /correlation/i }).or(page.getByRole('button', { name: /^correlation$/i })).first().click()
  await settle(2500)
})
await step('anomalies-run', async () => {
  await nav('/app/anomalies')
  await page.getByRole('button', { name: /detect anomalies/i }).click()
  await page.getByText(/Flagged records|No anomalies/i).first().waitFor({ timeout: 180000 })
})
await step('forecast-run', async () => {
  await nav('/app/forecasting')
  await page.getByRole('button', { name: /run forecast/i }).click()
  await page.getByText(/Model comparison|can't|cannot|not enough/i).first().waitFor({ timeout: 180000 })
})
await step('dashboards', async () => {
  await nav('/app/dashboards')
  await page.getByRole('button', { name: /new dashboard|create/i }).first().click()
  await settle(1000)
  const nameInput = page.getByLabel(/name|title/i).first()
  if (await nameInput.isVisible().catch(() => false)) await nameInput.fill('Audit dashboard')
  await page.getByRole('button', { name: /^create|save/i }).last().click().catch(() => {})
  await settle(2000)
})
await step('dashboard-add-widget', async () => {
  const add = page.getByRole('button', { name: /add widget/i }).first()
  await add.click()
  await settle(2500)
  await page.getByPlaceholder(/Revenue by region/).fill('Spend by month')
  await page.getByRole('dialog').getByRole('button', { name: 'Add widget', exact: true }).click()
  await settle(2000)
  await page.getByRole('button', { name: /^save/i }).first().click().catch(() => {})
})
for (const q of ['Describe my data', 'What is my total spend?', 'How are my expenses trending?', 'Which vendors do I spend the most with?',
  'Show invoice amount by month', 'Are there unusual transactions?', 'What will my expenses be next quarter?', 'How many invoices per Charge type?']) {
  await step(`ai-${q.slice(0, 30).replace(/\W+/g, '-')}`, async () => {
    if (current === 'x') return
    if (!page.url().includes('/app/ai')) await nav('/app/ai')
    await page.getByLabel('Question').fill(q)
    await page.getByRole('button', { name: 'Send' }).click()
    await page.getByText('Analysing your data').waitFor({ state: 'detached', timeout: 240000 }).catch(() => {})
    await settle(1500)
    const last = page.locator('.prose-sm').last()
    const ans = await last.innerText().catch(() => '')
    const flags = await page.locator('text=Not answerable from data').count()
    note(current, 'ai-answer', `${flags ? '[UNANSWERABLE] ' : ''}${ans.slice(0, 250)}`)
  })
}
await step('reports', async () => {
  await nav('/app/reports')
  const gen = page.getByRole('button', { name: /generate/i }).first()
  await gen.click()
  await page.getByText(/ready|completed|download/i).first().waitFor({ timeout: 120000 }).catch(() => {})
})
await browser.close()
fs.writeFileSync(`${out}/issues.json`, JSON.stringify(issues, null, 2))
for (const i of issues) console.log(`[${i.page}] ${i.kind}: ${i.detail}`)
console.log(`\n${issues.filter((i) => i.kind !== 'ai-answer').length} issues; screenshots in ${out}`)
