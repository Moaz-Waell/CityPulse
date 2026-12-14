import { reportDefect, ROADS, ticket } from './support/api.ts'
import { expect, imagesLoaded, mapStyleLoaded, openConsole, pdfScreenshot, test } from './support/fixtures.ts'

test.use({ user: 'mona' })

// Background for the map picture after a reset: one open report in each other seeded category.
test.beforeAll(async () => {
  for (const category of [2, 3, 4, 5]) await reportDefect('background', category)
})

test('a report appears on the civic map and table, is triaged and assigned to a crew', async ({ page }) => {
  const report = await reportDefect('civic')

  await openConsole(page, 'mona', '/civic')
  const map = page.getByRole('region', { name: 'Ticket map' }).or(page.locator('section:has([data-testid="cp-map"])')).first()
  await mapStyleLoaded(page)
  const open = page.getByRole('button', { name: `Open ticket ${report.ref}` })
  const row = page.getByRole('row').filter({ has: open })
  await expect(row).toBeVisible()
  await expect(row).toContainText(ROADS.label) // the label of the triage page, not the API name (R10)
  await expect(row).toContainText('Submitted')
  await pdfScreenshot(page, 'civic-map.png')

  // The detail with its photo.
  await open.click()
  const detail = page.getByRole('dialog', { name: report.ref })
  await expect(detail).toContainText(ROADS.label)
  await expect(detail).toContainText(report.landmark)
  await imagesLoaded(detail, 1)
  // Close only after the fly-to has ended and its view is in the URL. Closing during the last 300 ms
  // before that write brings the drawer back: a product bug, report P7-04 §6.
  await expect(page).toHaveURL(/[?&]z=16/)
  await page.keyboard.press('Escape')
  await expect(detail).toHaveCount(0)
  await expect(page).not.toHaveURL(/[?&]ticket=/)

  // Pins are drawn on the canvas. The row click centred the map on this ticket at street zoom, so
  // its pin is in the middle: hovering it opens the pin tooltip.
  const box = (await map.boundingBox())!
  await expect(async () => {
    await page.mouse.move(box.x + box.width / 2 + 60, box.y + box.height / 2)
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 4 })
    await expect(page.getByTestId('pin-tooltip')).toContainText(report.ref, { timeout: 1_000 })
  }).toPass({ timeout: 20_000 })
  await expect(page.getByTestId('pin-tooltip')).toContainText(ROADS.label)

  // Triage, then assign.
  await page.getByRole('link', { name: 'Triage' }).click()
  await page.getByTestId(`triage-open-${report.id}`).click()
  const drawer = page.getByRole('dialog', { name: report.ref })
  await expect(drawer).toContainText(ROADS.label)
  await drawer.getByTestId('triage-action-triage').click()
  await page.getByTestId('triage-severity-HIGH').check()
  await page.getByTestId('triage-submit').click()
  await expect(drawer.getByText('Triaged', { exact: true }).first()).toBeVisible()

  // Every earlier run left one inactive "E2E crew" (there is no delete). The assign dialog cannot
  // scroll, so enough of them push its buttons off the screen: a product bug, report P7-04 §6.
  // Only those rows are left out here; every real crew is the server's answer.
  await page.route('**/api/civic/crews', async (route) => {
    const response = await route.fetch()
    const crews = (await response.json()) as { name: string; is_active: boolean }[]
    await route.fulfill({ response, json: crews.filter((c) => c.is_active || !c.name.startsWith('E2E crew ')) })
  })
  await drawer.getByTestId('triage-action-assign').click()
  const crew = page.getByTestId(`assign-crew-${ROADS.crew}`)
  await expect(crew).toContainText('Suggested')
  await crew.click()
  await pdfScreenshot(page, 'triage-assign.png')
  await page.getByTestId('assign-submit').click()
  await expect(drawer.getByText('Assigned', { exact: true }).first()).toBeVisible()
  await expect(drawer).toContainText(ROADS.crewName)
  expect((await ticket(report.id)).status).toBe('ASSIGNED')
})

test('the civic map has a real height at every width', async ({ page }) => {
  await openConsole(page, 'mona', '/civic')
  const map = page.getByTestId('cp-map')
  const table = page.getByRole('table')
  for (const width of [1024, 1280, 1600]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(map.locator('canvas.maplibregl-canvas')).toBeVisible()
    await expect(table).toBeVisible()
    const mapBox = (await map.boundingBox())!
    const tableBox = (await table.boundingBox())!
    expect(mapBox.height, `map height at ${width} px`).toBeGreaterThan(400)
    if (width < 1280) expect(tableBox.y, `stacked at ${width} px`).toBeGreaterThanOrEqual(mapBox.y + mapBox.height)
    else expect(tableBox.x, `side by side at ${width} px`).toBeGreaterThanOrEqual(mapBox.x + mapBox.width)
  }
})
