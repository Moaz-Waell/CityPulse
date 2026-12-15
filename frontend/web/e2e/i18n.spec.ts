import type { Page } from '@playwright/test'
import { expect, mapStyleLoaded, openConsole, pdfScreenshot, test } from './support/fixtures.ts'

/** Visible texts that look like an i18n key ("civic.table.ref"): a missing translation. */
const rawKeys = (page: Page) =>
  page.evaluate(() => {
    const found: string[] = []
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
    while (walker.nextNode()) {
      const text = walker.currentNode.textContent?.trim() ?? ''
      if (/^[a-z]+\.[a-zA-Z.]+$/.test(text) && walker.currentNode.parentElement?.checkVisibility()) found.push(text)
    }
    return found
  })

async function switchToArabic(page: Page) {
  await page.getByTestId('language-switch').getByRole('button', { name: 'العربية' }).click()
  await expectArabic(page)
}

async function expectArabic(page: Page) {
  await expect(page.locator('html')).toHaveAttribute('lang', 'ar')
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl')
}

test.describe('dispatcher', () => {
  test.use({ user: 'dina' })
  test('the live console reads right to left in Arabic', async ({ page }) => {
    await openConsole(page, 'dina', '/dispatcher')
    await switchToArabic(page)
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(/[؀-ۿ]/)
    expect(await rawKeys(page)).toEqual([])
  })
})

test.describe('manager', () => {
  test.use({ user: 'mona' })
  test('map, analytics and admin read right to left in Arabic, also after a reload', async ({ page }) => {
    await openConsole(page, 'mona', '/civic')
    await switchToArabic(page)
    await mapStyleLoaded(page)
    await expect(page.getByRole('table')).toBeVisible()
    expect(await rawKeys(page)).toEqual([])

    await openConsole(page, 'mona', '/analytics')
    await expectArabic(page)
    await mapStyleLoaded(page.getByTestId('heatmap'))
    await expect(page.getByTestId('kpi')).toHaveCount(4)
    expect(await rawKeys(page)).toEqual([])
    await pdfScreenshot(page, 'console-arabic.png')

    await openConsole(page, 'mona', '/admin/departments')
    await expectArabic(page)
    await expect(page.getByRole('row').filter({ hasText: 'ROADS' })).toBeVisible()
    expect(await rawKeys(page)).toEqual([])
  })
})
