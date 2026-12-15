import { call } from './support/api.ts'
import { runId } from './support/env.ts'
import { expect, mapStyleLoaded, openConsole, pdfScreenshot, test } from './support/fixtures.ts'

test.use({ user: 'mona' })

interface Named {
  id: number
  name: string
}

/** There is no DELETE for config rows (§21.1): what a test made is deactivated, pass or fail. */
async function deactivate(list: string, name: string) {
  const { body } = await call<Named[] | { items: Named[] }>('mona', 'GET', list)
  const row = (Array.isArray(body) ? body : body.items).find((x) => x.name === name)
  if (row) await call('mona', 'PATCH', `${list.split('?')[0]}/${row.id}`, { json: { is_active: false } })
}

test('a department and a category are added; a duplicate code is refused; the category is deactivated', async ({ page }) => {
  const department = { code: `E2E_${runId()}_D`, name: `E2E department ${runId()}` }
  const category = { code: `E2E_${runId()}_C`, name: `E2E category ${runId()}` }
  try {
    await openConsole(page, 'mona', '/admin/departments')
    const addDepartment = async () => {
      await page.getByRole('button', { name: 'New department' }).click()
      const dialog = page.getByRole('dialog', { name: 'New department' })
      await dialog.getByLabel('Code').fill(department.code)
      await dialog.getByLabel('Name').fill(department.name)
      await dialog.getByTestId('department-submit').click()
      return dialog
    }
    await expect(await addDepartment()).toHaveCount(0)
    await expect(page.getByRole('row').filter({ hasText: department.code })).toContainText(department.name)

    const again = await addDepartment()
    await expect(again.getByText('This code is already used.')).toBeVisible()
    await expect(again.getByLabel('Code')).toHaveAttribute('aria-invalid', 'true')
    await again.getByRole('button', { name: 'Cancel' }).click()

    await page.getByRole('link', { name: 'Categories' }).click()
    await page.getByRole('button', { name: 'New category' }).click()
    const dialog = page.getByRole('dialog', { name: 'New category' })
    await dialog.getByLabel('Code').fill(category.code)
    await dialog.getByLabel('Name').fill(category.name)
    await dialog.getByLabel('Department').selectOption({ label: department.name })
    await dialog.getByLabel('SLA hours').fill('72')
    await dialog.getByTestId('category-submit').click()
    await expect(dialog).toHaveCount(0)
    const row = page.getByRole('row').filter({ hasText: category.code })
    await expect(row).toContainText(department.name)

    const active = row.getByRole('switch', { name: `Active: ${category.name}` })
    await expect(active).toHaveAttribute('aria-checked', 'true')
    await active.click()
    await page.getByRole('dialog', { name: `Deactivate ${category.name}?` }).getByTestId('confirm-deactivate').click()
    await expect(active).toHaveAttribute('aria-checked', 'false')
  } finally {
    await deactivate('/civic/categories?include_inactive=true', category.name)
    await deactivate('/civic/departments', department.name)
  }
})

test('the zones page shows the four seeded zones on the map', async ({ page }) => {
  await openConsole(page, 'mona', '/admin/zones')
  for (const zone of ['Downtown', 'Zamalek', 'Garden City', 'Dokki']) {
    await expect(page.getByRole('row').filter({ has: page.getByRole('cell', { name: zone, exact: true }) })).toBeVisible()
  }
  await mapStyleLoaded(page)
  await pdfScreenshot(page, 'admin-zones.png')
})

test('a crew is created, a worker is added and removed', async ({ page }) => {
  const crew = `E2E crew ${runId()}`
  const worker = 'Tarek Parks Worker'
  try {
    await openConsole(page, 'mona', '/admin/crews')
    await page.getByRole('button', { name: 'New crew' }).click()
    const dialog = page.getByRole('dialog', { name: 'New crew' })
    await dialog.getByLabel('Name').fill(crew)
    await dialog.getByLabel('Zone').selectOption({ label: 'Downtown' })
    await dialog.getByLabel('Department').selectOption({ label: 'Parks' })
    await dialog.getByRole('button', { name: 'Create' }).click()
    await expect(dialog).toHaveCount(0)

    await page.getByRole('button', { name: `Members of ${crew}` }).click()
    const drawer = page.getByRole('dialog', { name: `${crew}: members` })
    await expect(drawer.getByText('No workers in this crew')).toBeVisible()
    await drawer.getByRole('combobox', { name: 'Find a worker' }).fill('Tarek')
    await drawer.getByRole('option', { name: worker }).click()
    await drawer.getByRole('button', { name: 'Add worker' }).click()
    const members = drawer.getByRole('list', { name: `Members of ${crew}` })
    await expect(members).toContainText(worker)
    await pdfScreenshot(page, 'admin-crews.png')

    await drawer.getByRole('button', { name: `Remove ${worker}` }).click()
    await page
      .getByRole('dialog', { name: `Remove ${worker} from ${crew}?` })
      .getByRole('button', { name: 'Remove' })
      .click()
    await expect(drawer.getByText('No workers in this crew')).toBeVisible()
  } finally {
    await deactivate('/civic/crews', crew)
  }
})

test('the staff page lists staff and puts no phone number in a URL', async ({ page }) => {
  const urls: string[] = []
  page.on('request', (request) => urls.push(request.url()))
  await openConsole(page, 'mona', '/admin/staff')
  await expect(page.getByRole('row').filter({ hasText: 'Omar Roads Worker' })).toBeVisible()
  await expect(page.getByRole('row').filter({ hasText: 'Dina Dispatcher' })).toBeVisible()
  await page.getByRole('button', { name: 'Dispatcher', exact: true }).click()
  await expect(page.getByRole('row').filter({ hasText: 'Omar Roads Worker' })).toHaveCount(0)
  await expect(page.getByRole('row').filter({ hasText: 'Dina Dispatcher' })).toBeVisible()
  // Counted, not printed: a failure must not put a phone number in the output.
  const leaks = [page.url(), ...urls].filter((url) => /(\+|%2B)?20?1\d{9}/i.test(url)).length
  expect(leaks, 'URLs with a phone number').toBe(0)
})
