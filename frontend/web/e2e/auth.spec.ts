import type { Page } from '@playwright/test'
import { account, PASSWORD, type Who } from './support/env.ts'
import { expect, test } from './support/fixtures.ts'
import { takeLoginSlot } from './support/loginBudget.ts'

/** Real sign-ins through the form. Each one is its own session, never a saved one: logout revokes it. */
const localPhone = (who: Who) => `0${account(who).phone_number.slice(-10)}`
const toArabicIndic = (s: string) => s.replace(/\d/g, (d) => String.fromCharCode(0x0660 + Number(d)))

async function signIn(page: Page, who: Who, password: string, phone = localPhone(who)) {
  await page.goto('/login')
  await page.getByLabel('Phone number').fill(phone)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await takeLoginSlot(`ui:${who}`)
  await page.getByRole('button', { name: 'Sign in' }).click()
}

test('a wrong password shows the neutral error and stays on /login', async ({ page }) => {
  await signIn(page, 'dina', `${PASSWORD}-wrong`)
  await expect(page.getByRole('alert')).toHaveText('Wrong phone number or password. Check both and try again.')
  await expect(page).toHaveURL('/login')
})

test('a phone typed in Arabic-Indic digits signs in; dispatcher lands on the dark console; logout', async ({ page }) => {
  const request = page.waitForRequest('**/api/identity/auth/login')
  await signIn(page, 'dina', PASSWORD, toArabicIndic(localPhone('dina')))
  const sent = (await request).postDataJSON() as { phone_number: string }
  expect(/^01\d{9}$/.test(sent.phone_number), 'the request carries ASCII digits').toBe(true)

  await expect(page).toHaveURL('/dispatcher')
  await expect(page.getByTestId('console-user')).toHaveText('Dina Dispatcher')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')

  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL('/login')
  await page.goto('/dispatcher')
  await expect(page).toHaveURL('/login')
})

test('a manager lands on the light /civic page', async ({ page }) => {
  await signIn(page, 'mona', PASSWORD)
  await expect(page).toHaveURL(/\/civic(\?|$)/)
  await expect(page.getByTestId('console-user')).toHaveText('Mona Manager')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
})

test('a field worker is sent to the mobile app page', async ({ page }) => {
  await signIn(page, 'omar', PASSWORD)
  await expect(page).toHaveURL('/use-mobile-app')
  await expect(page.getByText('Signed in as Omar Roads Worker')).toBeVisible()
})
