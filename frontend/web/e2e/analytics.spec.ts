import { call, confirmRepair, repair, reportDefect, until } from './support/api.ts'
import { expect, mapStyleLoaded, openConsole, pdfScreenshot, test } from './support/fixtures.ts'

test.use({ user: 'mona' })

interface Overall {
  overall: unknown
}

/**
 * The page needs one repaired and rated ticket. Ratings are read live; response times come from a
 * view the worker refreshes every 5 minutes, so the first run on an empty database waits for it. The page's window
 * ends at the last full minute (windowFor in model/filters.ts), so the same window is asked here.
 */
const MINUTE = 60_000
const isoMinute = (ms: number) => new Date(Math.floor(ms / MINUTE) * MINUTE).toISOString()
const pageWindow = () => `from=${isoMinute(Date.now() - 30 * 24 * 60 * MINUTE)}&to=${isoMinute(Date.now())}`

test.beforeAll(async () => {
  test.setTimeout(420_000)
  const report = await reportDefect('analytics')
  await repair(report)
  await confirmRepair(report)
  for (const path of ['/civic/analytics/crew-ratings?', '/civic/analytics/response-times?group_by=crew&']) {
    const ready = async () => ((await call<Overall>('mona', 'GET', path + pageWindow())).body.overall ? true : null)
    await until(path, ready, 360_000, 5_000)
  }
})

test('KPI tiles, heatmap, response times and crew ratings render; filters live in the URL', async ({ page }) => {
  await openConsole(page, 'mona', '/analytics')
  const tiles = page.getByTestId('kpi')
  await expect(tiles).toHaveCount(4)
  await expect(tiles.nth(0)).toContainText(/Open defects: \d+/)
  await expect(tiles.nth(1)).toContainText(/Median response time \d+\.\d minutes/)
  await expect(tiles.nth(1)).toContainText('min')
  await expect(tiles.nth(2)).toContainText(/Average quality rating \d\.\d of 5 stars/)
  await expect(tiles.nth(2)).toContainText('★')
  await expect(tiles.nth(3)).toContainText(/Open disputes: \d+/)

  const heatmap = page.getByTestId('heatmap')
  await mapStyleLoaded(heatmap)
  await expect(heatmap.locator('[data-source="view"]')).toBeVisible()
  await expect(heatmap.getByTestId('heat-legend')).toBeVisible()

  const bars = page.getByTestId('response-times')
  await expect(bars.getByTestId('cp-bar-row').first()).toBeVisible()
  await expect(bars.getByTestId('cp-bar-row').first()).toContainText(/\d+\.\d min/)
  const ratings = page.getByTestId('crew-ratings').getByRole('table')
  await expect(ratings.getByRole('row').filter({ hasText: 'Downtown Roads Crew' })).toContainText(/\d\.\d\d/)
  await expect(page.getByRole('button', { name: 'Try again' })).toHaveCount(0)
  await pdfScreenshot(page, 'analytics.png')

  // `?map=now|period` picks the view or the live query; the default is left out of the URL.
  expect(new URL(page.url()).searchParams.has('map')).toBe(false)
  await heatmap.getByTestId('map-mode').getByRole('button', { name: 'Reported in 30 days' }).click()
  await expect(page).toHaveURL(/[?&]map=period/)
  await expect(heatmap.locator('[data-source="live"]')).toBeVisible()
  await page.getByTestId('period-chips').getByRole('button', { name: '7 days', exact: true }).click()
  await expect(page).toHaveURL(/[?&]period=7/)
  await expect(page).toHaveURL(/[?&]map=period/)
  await expect(heatmap.getByRole('button', { name: 'Reported in 7 days' })).toHaveAttribute('aria-pressed', 'true')
  await expect(heatmap.locator('[data-source="live"]')).toBeVisible()
  await heatmap.getByTestId('map-mode').getByRole('button', { name: 'Open now' }).click()
  await expect(page).not.toHaveURL(/[?&]map=/)
})
