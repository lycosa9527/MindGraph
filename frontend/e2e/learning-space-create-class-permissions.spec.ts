import { expect, test, type Page } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'

/**
 * Pilot teacher: preview allowed; create class + import students hidden.
 *
 * Mint (repo root, backend on :9527):
 *   python scripts/mint_playwright_ls_pilot_storage.py
 * Run from frontend/e2e:
 *   PLAYWRIGHT_STORAGE_STATE=.auth/pilot-teacher.json PLAYWRIGHT_BASE_URL=http://127.0.0.1:41732 \
 *     node node_modules/@playwright/test/cli.js test learning-space-create-class-permissions.spec.ts
 */
const storageStatePath =
  process.env.PLAYWRIGHT_STORAGE_STATE?.trim() || '.auth/pilot-teacher.json'

test.use({ locale: 'zh-CN' })

async function dismissBlockingDialogs(page: Page): Promise<void> {
  for (let i = 0; i < 4; i += 1) {
    const overlay = page
      .locator('.el-overlay.el-modal-dialog:visible, .el-overlay.is-message-box:visible')
      .last()
    if (!(await overlay.isVisible().catch(() => false))) break
    const action = overlay.locator('button').last()
    if (await action.isVisible().catch(() => false)) {
      await action.click({ force: true })
    } else {
      await page.keyboard.press('Escape')
    }
    await page.waitForTimeout(250)
  }
  await page.evaluate(() => {
    document.querySelectorAll('.el-overlay').forEach((el) => {
      if (el instanceof HTMLElement && getComputedStyle(el).display !== 'none') {
        el.style.display = 'none'
      }
    })
  })
}

async function ensureLearningSpace(page: Page): Promise<void> {
  await page.goto('/learning-space')
  const phone = page.locator('#login-phone')
  if (await phone.isVisible().catch(() => false)) {
    throw new Error(
      '需要已登录试点教师会话。设置 PLAYWRIGHT_STORAGE_STATE=.auth/pilot-teacher.json。',
    )
  }
  await expect(page.locator('.ls-app')).toBeVisible({ timeout: 30_000 })
  await dismissBlockingDialogs(page)
}

test.describe('试点教师班级管理权限', () => {
  test.beforeAll(() => {
    if (!fs.existsSync(path.resolve(storageStatePath))) {
      throw new Error(
        `缺少试点教师 storage：${storageStatePath}。请运行 python scripts/mint_playwright_ls_pilot_storage.py`,
      )
    }
  })

  test('预览学生端可见；创建班级与导入学生不可见', async ({ page }) => {
    await ensureLearningSpace(page)
    await page.getByRole('tab', { name: /班级|Classes/i }).click()

    await expect(page.getByTestId('learning-preview-student-shell')).toBeVisible()
    await expect(page.getByRole('button', { name: /创建班级|Create class/i })).toHaveCount(0)
    await expect(page.getByTestId('learning-import-students-open')).toHaveCount(0)

    const classCard = page.locator('.ls-class-card').first()
    if (await classCard.isVisible().catch(() => false)) {
      await classCard.click()
      await expect(page.getByTestId('learning-import-students-open')).toHaveCount(0)
    }
  })
})