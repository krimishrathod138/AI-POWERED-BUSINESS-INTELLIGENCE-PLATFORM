import { expect, test, type Page } from '@playwright/test'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

/**
 * Full product workflow:
 * register → login → workspace → upload → profile → clean → KPIs → dashboard → AI → anomalies → forecast → export
 * Runs against the real backend (no mocks). Uses the synthetic 3k-row sales sample.
 */
const here = path.dirname(fileURLToPath(import.meta.url))
const SAMPLE = path.resolve(here, '../../data/sample/Sales_Sample_3k.csv')
const stamp = Date.now()
const EMAIL = `e2e.${stamp}@example.com`
const PASSWORD = 'E2eStrongPass1'

const nav = (page: Page, label: string) => page.getByRole('navigation').getByRole('link', { name: label, exact: true }).click()

test('complete analytics workflow', async ({ page }) => {
  const consoleErrors: string[] = []
  page.on('pageerror', (e) => consoleErrors.push(e.message))

  // 1. Register (auto-login) ------------------------------------------------
  await page.goto('/register')
  await page.getByLabel('Full name').fill('E2E Tester')
  await page.getByLabel('Work email').fill(EMAIL)
  await page.locator('input[type=password]').fill(PASSWORD)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL(/\/app\/workspaces/)

  // 2. Log out and log in again ------------------------------------------------
  await page.getByRole('button', { name: /account menu|E2E Tester/i }).first().click()
  await page.getByRole('menuitem', { name: /sign out/i }).or(page.getByRole('button', { name: /sign out/i })).first().click()
  await expect(page).toHaveURL(/\/login|\/$/)
  await page.goto('/login')
  await page.getByLabel('Email').fill(EMAIL)
  await page.locator('input[type=password]').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/\/app/)

  // 3. Create workspace ---------------------------------------------------------
  await nav(page, 'Workspaces')
  await page.getByRole('button', { name: 'Create workspace' }).first().click()
  await page.getByPlaceholder('e.g. Acme Retail').fill(`E2E Retail ${stamp}`)
  await page.getByRole('dialog').getByRole('button', { name: 'Save' }).click()
  const switcher = page.getByLabel('Active workspace')
  await expect(switcher.locator('option', { hasText: `E2E Retail ${stamp}` })).toHaveCount(1)
  await switcher.selectOption({ label: `E2E Retail ${stamp}` })

  // 4. Upload dataset -------------------------------------------------------------
  await nav(page, 'Upload Data')
  await page.getByTestId('file-input').setInputFiles(SAMPLE)
  await expect(page.getByRole('button', { name: 'Import dataset' })).toBeVisible()
  await expect(page.getByText('Order_Date: date')).toBeVisible()
  await page.getByLabel('Dataset name').fill('E2E Sales')
  await page.getByRole('button', { name: 'Import dataset' }).click()
  await expect(page).toHaveURL(/\/app\/datasets\/[\w-]+/)
  await expect(page.getByText('3,000').first()).toBeVisible({ timeout: 60_000 })

  // 5. Profile ----------------------------------------------------------------------
  await nav(page, 'Data Profiling')
  await expect(page.getByRole('heading', { name: 'Data profiling' })).toBeVisible()
  await expect(page.getByTestId('kpi-card').filter({ hasText: 'Quality score' })).toBeVisible()
  await expect(page.getByTestId('kpi-card').filter({ hasText: 'Rows' }).first()).toContainText('3,000')

  // 6. Clean: trim whitespace → preview → apply (creates v2) -------------------------
  await nav(page, 'Data Cleaning')
  await page.getByRole('button', { name: 'Preview' }).click()
  await expect(page.getByText('Before / after preview')).toBeVisible()
  await page.getByRole('button', { name: 'Apply & create version' }).click()
  await expect(page.getByText(/Created version v2/)).toBeVisible()

  // 7. KPIs on the business dashboard ----------------------------------------------------
  await nav(page, 'Dashboard')
  const revenue = page.getByTestId('headline-figure').filter({ hasText: 'Total revenue' })
  await expect(revenue).toBeVisible({ timeout: 30_000 })
  await expect(revenue).not.toContainText('—')

  // 8. Dashboard builder: create dashboard, add widget, save ------------------------------
  await nav(page, 'Dashboard Builder')
  await page.getByRole('button', { name: 'New dashboard' }).first().click()
  await page.getByRole('dialog').getByLabel('Name').fill('E2E Board')
  await page.getByRole('dialog').getByRole('button', { name: 'Create' }).click()
  await expect(page).toHaveURL(/\/app\/dashboards\/[\w-]+\?edit=1/)
  await page.getByRole('button', { name: 'Add widget' }).first().click()
  const dlg = page.getByRole('dialog')
  await dlg.getByLabel('Title').fill('Revenue trend')
  await expect(dlg.getByText('Live preview')).toBeVisible()
  await expect(dlg.locator('canvas, svg').first()).toBeVisible({ timeout: 30_000 })
  await dlg.getByRole('button', { name: 'Add widget' }).click()
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Dashboard saved')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'E2E Board' })).toBeVisible()
  await expect(page.getByText('Revenue trend')).toBeVisible()

  // 9. AI analyst (deterministic fallback when no LLM is running) ---------------------------
  await nav(page, 'AI Data Analyst')
  await page.getByLabel('Question').fill('Show the top 10 products by revenue')
  await page.getByRole('button', { name: 'Send' }).click()
  await expect(page.getByText(/Deterministic engine|AI \(/).first()).toBeVisible({ timeout: 90_000 })
  await expect(page.getByText(/Result table \(\d+ rows\)/)).toBeVisible()

  // 10. Anomaly detection --------------------------------------------------------------------
  await nav(page, 'Anomaly Detection')
  await page.getByRole('button', { name: 'Detect anomalies' }).click()
  await expect(page.getByText('Flagged records')).toBeVisible({ timeout: 90_000 })
  await expect(page.getByTestId('kpi-card').filter({ hasText: 'Records analysed' })).toContainText('3,000')

  // 11. Forecast -------------------------------------------------------------------------------
  await nav(page, 'Predictive Analytics')
  await page.getByRole('button', { name: 'Run forecast' }).click()
  await expect(page.getByText('Model comparison').or(page.getByText('Not enough history for a reliable forecast'))).toBeVisible({ timeout: 120_000 })
  await expect(page.getByText(/Estimate:/)).toBeVisible()

  // 12. Export a PDF report -----------------------------------------------------------------------
  await nav(page, 'Reports')
  const download = page.waitForEvent('download', { timeout: 120_000 })
  await page.getByRole('button', { name: /Generate & download/ }).click()
  const file = await download
  expect(file.suggestedFilename()).toMatch(/\.pdf$/)
  await nav(page, 'Export History')
  await expect(page.getByText('Executive Business Report').first()).toBeVisible()

  expect(consoleErrors, consoleErrors.join('\n')).toEqual([])
})
