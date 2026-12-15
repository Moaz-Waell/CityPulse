import { manifest } from './support/env.ts'
import { expect, test } from './support/fixtures.ts'

const NEUTRAL = 'If this number has an account, a code is on its way.'

/**
 * A code may be asked 5 times an hour per phone, so the staff number rotates by the minute. The
 * other number is random: the server never sends an SMS to a number without an account (§15).
 */
test('step 1 answers the same for a number with and without an account', async ({ page }) => {
  const staff = manifest.users.filter((u) => u.role !== 'CITIZEN')
  const known = staff[Math.floor(Date.now() / 60_000) % staff.length]!
  const unknown = `010${String(Math.floor(Math.random() * 1e8)).padStart(8, '0')}`
  const arabic = unknown.replace(/\d/g, (d) => String.fromCharCode(0x0660 + Number(d)))

  await page.goto('/login')
  await page.getByRole('link', { name: 'Set or forgot your password?' }).click()
  await expect(page).toHaveURL('/set-password')
  for (const phone of [arabic, `0${known.phone_number.slice(-10)}`]) {
    await expect(page.getByText('Step 1 of 2')).toBeVisible()
    await page.getByLabel('Phone number').fill(phone)
    await page.getByRole('button', { name: 'Send code' }).click()
    await expect(page.getByText(NEUTRAL)).toBeVisible()
    await expect(page.getByText('Step 2 of 2')).toBeVisible()
    await page.getByRole('button', { name: 'Use another number' }).click()
  }
})
