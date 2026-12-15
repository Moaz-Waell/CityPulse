import { expect, type Locator, type Page, test as base } from '@playwright/test'
import { join } from 'node:path'
import { type ConsoleUser, SCREENSHOT_DIR } from './env.ts'
import { claimBrowserToken, login, saveBrowserToken } from './session.ts'

export { expect }

/** Same key as `REFRESH_TOKEN_KEY` in src/shared/auth/session.ts. */
const TOKEN_KEY = 'citypulse.refresh_token'
const SEEDED_KEY = 'e2e.seeded'
const TILE_HOST = 'tiles.openfreemap.org'

const readToken = (page: Page) => page.evaluate((key) => sessionStorage.getItem(key), TOKEN_KEY)

interface Options {
  /** The console user of `page`, or null for a signed-out page. */
  user: ConsoleUser | null
}

/**
 * `page`, signed in as `user`. The web app keeps its refresh token in `sessionStorage`, which
 * Playwright's `storageState` does not save, so an init script puts it there before the first
 * document of the tab loads (once: a reload keeps the rotated token, a logout stays a logout).
 * The teardown runs after a failed test too and saves the rotated token for the next test.
 */
export const test = base.extend<Options>({
  user: [null, { option: true }],
  page: async ({ page, user }, use, testInfo) => {
    // The map style and tiles are the one live external service (report §9): name it when it fails.
    const mapProblem = (what: string) => testInfo.annotations.push({ type: 'openfreemap', description: what })
    page.on('requestfailed', (request) => {
      const reason = request.failure()?.errorText ?? ''
      if (new URL(request.url()).host === TILE_HOST && !reason.includes('ERR_ABORTED')) mapProblem(reason)
    })
    page.on('response', (response) => {
      if (new URL(response.url()).host === TILE_HOST && response.status() >= 400) mapProblem(`HTTP ${response.status()}`)
    })

    if (!user) {
      await use(page)
      return
    }

    const claimed = await claimBrowserToken(user)
    let presented = false
    page.on('request', (request) => {
      if (request.url().endsWith('/api/identity/auth/refresh')) presented = true
    })
    await page.addInitScript(
      ([tokenKey, seededKey, token]) => {
        if (window.top !== window || sessionStorage.getItem(seededKey!)) return
        sessionStorage.setItem(seededKey!, '1')
        sessionStorage.setItem(tokenKey!, token!)
      },
      [TOKEN_KEY, SEEDED_KEY, claimed],
    )

    await use(page)

    if (!presented) {
      saveBrowserToken(user, claimed) // no page load: still unused
      return
    }
    // Save only a token that differs from the presented one; otherwise the next test signs in again.
    const rotated = await expect
      .poll(() => readToken(page), { timeout: 5_000 })
      .not.toBe(claimed)
      .then(() => readToken(page))
      .catch(() => null)
    if (rotated && rotated !== claimed) saveBrowserToken(user, rotated)
  },
})

/** Opens a console page as the fixture's user; one fresh login if the saved token was rejected. */
export async function openConsole(page: Page, user: ConsoleUser, path: string): Promise<void> {
  await page.goto(path)
  const signedIn = page.getByTestId('console-user')
  const loginForm = page.locator('#login-title')
  await expect(signedIn.or(loginForm)).toBeVisible()
  if (await loginForm.isVisible()) {
    const { refresh_token } = await login(user, 'browser-again')
    await page.evaluate(([key, token]) => sessionStorage.setItem(key!, token!), [TOKEN_KEY, refresh_token])
    await page.goto(path)
  }
  await expect(signedIn).toBeVisible()
}

/** The map inside `scope` has loaded its style (its sources name themselves in the attribution). */
export async function mapStyleLoaded(scope: Page | Locator): Promise<void> {
  const map = scope.getByTestId('cp-map')
  await expect(map.locator('canvas.maplibregl-canvas')).toBeVisible()
  await expect(map.locator('.maplibregl-ctrl-attrib')).toContainText('OpenFreeMap', { timeout: 30_000 })
}

/**
 * PDF screenshot, 1600 × 900. Waits until the network is quiet so the tiles are painted; a tile
 * that never comes does not fail the test (no spec asserts on tile content).
 */
export async function pdfScreenshot(page: Page, name: string): Promise<void> {
  await page.waitForLoadState('networkidle', { timeout: 15_000 }).catch(() => undefined)
  expect(page.viewportSize()).toEqual({ width: 1600, height: 900 })
  // Counted, not matched with toContainText: a failure must not print the text it found.
  const phones = await page.evaluate(() => (document.body.innerText.match(/(\+20|\b0)1\d{9}/g) ?? []).length)
  expect(phones, 'phone numbers on the screen').toBe(0)
  await page.screenshot({ path: join(SCREENSHOT_DIR, name), animations: 'disabled' })
}

/** Every image inside `scope` has loaded its pixels from storage. */
export async function imagesLoaded(scope: Locator, count: number): Promise<void> {
  const images = scope.getByRole('img').and(scope.page().locator('img'))
  await expect(images).toHaveCount(count)
  for (const image of await images.all()) {
    await image.scrollIntoViewIfNeeded() // loading="lazy"
    await expect.poll(() => image.evaluate((el) => (el as HTMLImageElement).naturalWidth)).toBeGreaterThan(0)
  }
}

/** A measured value for the evidence file. */
export function measure(name: string, value: Record<string, number | string | boolean>): void {
  test.info().annotations.push({ type: 'measure', description: JSON.stringify({ name, ...value }) })
}
