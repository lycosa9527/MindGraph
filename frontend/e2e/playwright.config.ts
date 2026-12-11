import { defineConfig } from '@playwright/test'

const storageState = process.env.PLAYWRIGHT_STORAGE_STATE

export default defineConfig({
  testDir: '.',
  timeout: 120_000,
  expect: { timeout: 15_000 },
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL ?? 'http://127.0.0.1:9527',
    viewport: { width: 1440, height: 900 },
    ...(storageState ? { storageState } : {}),
  },
})
