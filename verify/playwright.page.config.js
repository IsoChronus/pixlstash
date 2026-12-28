import { defineConfig, devices } from '@playwright/test'

// The repository's config without its webServer part: run.sh starts both servers and waits for them.
const PORT = process.env.PIXLSTASH_E2E_PORT
export default defineConfig({
  testDir: './e2e/specs',
  testMatch: ['zz-grid-page-check.spec.js', 'stacks.spec.js', 'rating.spec.js', 'lightbox.spec.js', 'grid-keys.spec.js'],
  globalSetup: './e2e/global-setup.js',
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: 'list',
  outputDir: process.env.PAGE_OUT,
  use: { baseURL: `http://127.0.0.1:${PORT}`, storageState: './e2e/.auth/state.json', screenshot: 'only-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1920, height: 1080 } } }],
})
