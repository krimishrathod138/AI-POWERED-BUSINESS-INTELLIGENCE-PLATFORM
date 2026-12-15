import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

/**
 * Automated accessibility audit (axe-core, WCAG 2.1 A/AA rules) of every page, in light and dark theme.
 * Fails on "serious" or "critical" violations. Automated checks catch roughly a third of WCAG issues;
 * they do not replace testing with a real screen reader.
 */
const here = path.dirname(fileURLToPath(import.meta.url))
const SAMPLE = path.resolve(here, '../../data/sample/Sales_Sample_3k.csv')
const PUBLIC = ['/', '/login', '/register', '/forgot-password']
const APP = ['workspaces', 'datasets', 'upload', 'profiling', 'cleaning', 'explorer', 'dashboards', 'ai', 'insights',
  'anomalies', 'forecasting', 'executive-summary', 'reports', 'exports', 'profile', 'settings']

async function audit(page: Page, label: string) {
  await page.waitForLoadState('networkidle')
  await page.waitForTimeout(400) // let charts and query results settle
  const r = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  return r.violations
    .filter((v) => v.impact === 'serious' || v.impact === 'critical')
    .map((v) => `${label}: [${v.impact}] ${v.id} – ${v.help} (${v.nodes.length}×: ${v.nodes.slice(0, 2).map((n) => n.target.join(' ')).join(' | ')})`)
}

for (const theme of ['light', 'dark'] as const) {
  test(`accessibility (${theme} theme)`, async ({ page }) => {
    await page.addInitScript((t) => localStorage.setItem('iq-theme', t), theme)
    const problems: string[] = []
    for (const p of PUBLIC) {
      await page.goto(p)
      problems.push(...(await audit(page, p)))
    }
    // A user with one workspace and one dataset, so pages show real content rather than empty states.
    const stamp = `${Date.now()}${theme}`
    await page.goto('/register')
    await page.getByLabel('Full name').fill('A11y Tester')
    await page.getByLabel('Work email').fill(`a11y.${stamp}@example.com`)
    await page.locator('input[type=password]').fill('A11yStrongPass1')
    await page.getByRole('button', { name: 'Create account' }).click()
    await expect(page).toHaveURL(/\/app\/workspaces/)
    await page.getByRole('button', { name: 'Create workspace' }).first().click()
    await page.getByPlaceholder('e.g. Acme Retail').fill(`A11y ${stamp}`)
    await page.getByRole('dialog').getByRole('button', { name: 'Save' }).click()
    await page.getByLabel('Active workspace').selectOption({ label: `A11y ${stamp}` })
    await page.goto('/app/upload')
    await page.getByTestId('file-input').setInputFiles(SAMPLE)
    await page.getByLabel('Dataset name').fill('A11y Sales')
    await page.getByRole('button', { name: 'Import dataset' }).click()
    await expect(page).toHaveURL(/\/app\/datasets\/[\w-]+/)
    await expect(page.getByText('3,000').first()).toBeVisible({ timeout: 60_000 })
    problems.push(...(await audit(page, 'dataset preview')))
    await page.goto('/app')
    problems.push(...(await audit(page, '/app (dashboard)')))
    for (const p of APP) {
      await page.goto(`/app/${p}`)
      problems.push(...(await audit(page, `/app/${p}`)))
    }
    expect(problems, problems.join('\n')).toEqual([])
  })
}
