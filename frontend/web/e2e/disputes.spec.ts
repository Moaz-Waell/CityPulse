import { dispute, repair, reportDefect, ROADS, ticket } from './support/api.ts'
import { expect, imagesLoaded, openConsole, pdfScreenshot, test } from './support/fixtures.ts'

test.use({ user: 'mona' })

test('a disputed repair is reviewed with its photos and decided', async ({ page }) => {
  const report = await reportDefect('disputes')
  await repair(report)
  const reason = `${report.landmark}: the hole is still there`
  const opened = await dispute(report, reason)

  await openConsole(page, 'mona', '/disputes')
  await expect(page.getByTestId('nav-disputes-badge')).toHaveText(/^\d+\+?$/)
  const card = page.getByTestId(`dispute-card-${opened.id}`)
  const loadMore = page.getByRole('button', { name: 'Load more' })
  await expect(async () => {
    // Open disputes left by earlier runs can push this one to a later page.
    if (!(await card.isVisible()) && (await loadMore.isVisible())) await loadMore.click()
    await expect(card).toBeVisible({ timeout: 2_000 })
  }).toPass({ timeout: 30_000 })
  await expect(card).toContainText(ROADS.label)
  await expect(card).toContainText(ROADS.crewName)
  await expect(card).toContainText(reason)
  await expect(card.getByText('Disputed', { exact: true })).toBeVisible()
  await imagesLoaded(card, 3)

  for (const pane of ['Before', 'After (crew)']) {
    await card.getByRole('button', { name: `Open ${pane} — photo 1` }).click()
    const photo = page.getByRole('dialog', { name: pane })
    await imagesLoaded(photo, 1)
    await page.keyboard.press('Escape')
    await expect(photo).toHaveCount(0)
  }
  await card.scrollIntoViewIfNeeded()
  await pdfScreenshot(page, 'dispute-review.png')

  await page.getByTestId(`dispute-decide-${opened.id}`).click()
  await page.getByTestId('decision-reject').check()
  await page.getByTestId('decision-reason').fill('E2E check: the photo shows the finished repair')
  await page.getByTestId('decision-submit').click()
  await expect(page.getByText(`Dispute rejected — ${report.ref} closed`, { exact: true })).toBeVisible()
  await expect(card).toHaveCount(0)
  expect((await ticket(report.id)).status).toBe('CLOSED_BY_MANAGER')
})
