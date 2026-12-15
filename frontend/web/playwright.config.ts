import { defineConfig, devices } from '@playwright/test'
import { BASE_URL } from './e2e/support/env.ts'

/**
 * Browser E2E of the console through the gateway (P7-04). Manual and local: the stack must be up
 * and the gateway image must hold the current console build. Not part of Vitest or web CI.
 * Retries stay 0: a flaky spec must be seen, not hidden.
 */
export default defineConfig({
  testDir: './e2e',
  outputDir: './test-results',
  globalSetup: './e2e/support/globalSetup.ts',
  globalTeardown: './e2e/support/globalTeardown.ts',
  workers: 1,
  fullyParallel: false,
  retries: 0,
  forbidOnly: true,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  reporter: [['list'], ['./e2e/support/evidenceReporter.ts']],
  use: {
    baseURL: BASE_URL,
    locale: 'en-GB',
    timezoneId: 'Africa/Cairo',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'], viewport: { width: 1600, height: 900 } },
    },
  ],
})
