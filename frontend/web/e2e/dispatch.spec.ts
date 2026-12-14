import { call, clearActiveAlert, panicSos, until } from './support/api.ts'
import { expect, mapStyleLoaded, measure, openConsole, pdfScreenshot, test } from './support/fixtures.ts'

test.use({ user: 'dina' })

declare global {
  interface Window {
    /** Alert id → `Date.now()` of the first frame painted with its row. */
    e2eRowSeen: Record<string, number>
  }
}

test.beforeEach(clearActiveAlert)
test.afterEach(clearActiveAlert) // a failed run must not leave Ali with an open SOS

test('a panic SOS reaches the open console and is handled to CLOSED', async ({ page }) => {
  // Timed inside the page: Playwright's own polling would add up to a second.
  await page.addInitScript(() => {
    window.e2eRowSeen = {}
    new MutationObserver(() => {
      for (const row of document.querySelectorAll<HTMLElement>('[data-testid="alert-row"]')) {
        const id = row.dataset.alertId!
        if (id in window.e2eRowSeen) continue
        window.e2eRowSeen[id] = 0
        requestAnimationFrame(() => {
          window.e2eRowSeen[id] = Date.now()
        })
      }
    }).observe(document, { childList: true, subtree: true })
  })
  // GET /active is sent after the socket's auth frame: its answer means the live feed is in place.
  const synced = page.waitForResponse((r) => r.url().endsWith('/api/emergency/active') && r.ok())
  await openConsole(page, 'dina', '/dispatcher')
  await synced
  await expect(page.getByTestId('connection-banner')).toHaveCount(0)
  await mapStyleLoaded(page)
  const enableSound = page.getByRole('button', { name: 'Click to enable sound' })
  await enableSound.click() // a browser plays no alert sound before the first click
  await expect(enableSound).toHaveCount(0)

  const sos = await panicSos()
  const row = page.locator(`[data-testid="alert-row"][data-alert-id="${sos.id}"]`)
  const marker = page.locator(`[data-testid="sos-marker"][data-alert-id="${sos.id}"]`)
  await expect(row).toBeVisible()
  await expect(marker).toBeVisible()
  const seenAt = await page.evaluate((id) => window.e2eRowSeen[id]!, sos.id)
  const fromAnswer = seenAt - sos.answeredAt
  measure('sos_to_row', {
    ms: Math.max(0, fromAnswer),
    row_before_201: fromAnswer < 0,
    sent_to_row_ms: seenAt - sos.sentAt,
    sos_201_ms: sos.answeredAt - sos.sentAt,
  })
  expect(seenAt - sos.sentAt, 'SOS sent → row visible (QA 5.1: < 1 s)').toBeLessThan(1000)

  await expect(row).toHaveAttribute('data-status', 'RECEIVED')
  await pdfScreenshot(page, 'dispatcher-live-alert.png') // before the drawer dims the map
  await row.click()
  const drawer = page.getByRole('dialog')
  await expect(drawer.getByTestId('alert-drawer-body')).toHaveAttribute('data-alert-id', sos.id)
  await expect(drawer.getByText('Received', { exact: true }).first()).toBeVisible()
  // FR-13: the button is there; the WebRTC call itself is a live check (P7-04 §3.5).
  await expect(drawer.getByTestId('call-start')).toBeVisible()
  await expect(drawer.getByTestId('call-start')).toBeEnabled()

  await drawer.getByTestId('action-acknowledge').click()
  const classify = page.getByRole('dialog', { name: 'Acknowledge and classify' })
  await classify.getByLabel('Branch').selectOption('AMBULANCE')
  await classify.getByLabel('Emergency type').selectOption('UNCONSCIOUS')
  await classify.getByTestId('classify-submit').click()
  await expect(row).toHaveAttribute('data-status', 'ACKNOWLEDGED')
  await expect(drawer.getByText('Acknowledged', { exact: true }).first()).toBeVisible()
  await expect(drawer.getByText('Unconscious person')).toBeVisible()
  await expect(drawer.getByTestId('handled-by')).toHaveText('You')

  await drawer.getByTestId('action-dispatch').click()
  await expect(row).toHaveAttribute('data-status', 'DISPATCHED')
  await expect(drawer.getByText('Unit dispatched', { exact: true }).first()).toBeVisible()

  await drawer.getByTestId('action-on-scene').click()
  await expect(row).toHaveAttribute('data-status', 'ON_SCENE')
  await expect(drawer.getByText('On scene', { exact: true }).first()).toBeVisible()

  await drawer.getByTestId('action-close').click()
  await expect(drawer.getByText('Closed', { exact: true }).first()).toBeVisible()
  await expect(drawer.getByTestId('action-bar')).toHaveCount(0)
  await expect(marker).toHaveCount(0)
  await expect(row).toHaveCount(0)

  // The whole timeline, once the archive has the last step (about a second): on the history page,
  // freshly loaded. The drawer that was open while closing never shows "Closed": report §6.
  await until(
    'CLOSED in the archive',
    async () => {
      const { body } = await call<{ history: { to_status: string }[] }>('dina', 'GET', `/emergency/${sos.id}`)
      return body.history.some((h) => h.to_status === 'CLOSED') ? true : null
    },
    10_000,
  )
  await openConsole(page, 'dina', '/dispatcher/history')
  await page.locator(`[data-testid="history-row"][data-alert-id="${sos.id}"]`).click()
  for (const step of ['Acknowledged', 'Unit dispatched', 'On scene', 'Closed']) {
    await expect(drawer.getByTestId('timeline').getByText(step, { exact: true })).toBeVisible()
  }
  await pdfScreenshot(page, 'dispatcher-closed.png')
})
