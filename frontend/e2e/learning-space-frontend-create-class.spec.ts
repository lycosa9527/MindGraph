import { expect, test, type Page } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'

/**
 * Superadmin: create class + import students on /learning-space (not /admin).
 *
 * Mint (repo root, backend on :9527):
 *   python scripts/mint_playwright_ls_superadmin_storage.py
 * Run from frontend/e2e:
 *   PLAYWRIGHT_STORAGE_STATE=.auth/superadmin.json PLAYWRIGHT_BASE_URL=http://127.0.0.1:41732 \
 *     node node_modules/@playwright/test/cli.js test learning-space-frontend-create-class.spec.ts
 */
const storageStatePath =
  process.env.PLAYWRIGHT_STORAGE_STATE?.trim() || '.auth/superadmin.json'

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
      '需要已登录超级管理员会话。设置 PLAYWRIGHT_STORAGE_STATE=.auth/superadmin.json（勿在 E2E 中绕过验证码）。',
    )
  }
  await expect(page.locator('.ls-app')).toBeVisible({ timeout: 30_000 })
  await dismissBlockingDialogs(page)
}

test.describe('学习空间前端创建班级与导入学生', () => {
  test.beforeAll(() => {
    if (!fs.existsSync(path.resolve(storageStatePath))) {
      throw new Error(
        `缺少超级管理员 storage：${storageStatePath}。请运行 python scripts/mint_playwright_ls_superadmin_storage.py`,
      )
    }
  })

  test('创建班级 → 花名册导入 → 预览与密码', async ({ page }) => {
    await ensureLearningSpace(page)
    await expect(page).not.toHaveURL(/\/admin/)

    await page.getByRole('tab', { name: /班级|Classes/i }).click()

    await page.getByRole('button', { name: /创建班级|Create class/i }).click()
    await expect(page.getByTestId('learning-create-class-modal')).toBeVisible()
    await expect(page).not.toHaveURL(/\/admin/)

    const classLabel = `E2E班级-${Date.now()}`
    await page.getByTestId('learning-create-class-name').fill(classLabel)

    const pilotSelect = page.getByTestId('learning-create-class-pilot')
    await expect(pilotSelect).toBeVisible()
    const options = pilotSelect.locator('option')
    await expect(options).not.toHaveCount(0)
    let picked = false
    const optionCount = await options.count()
    for (let i = 0; i < optionCount; i += 1) {
      const value = await options.nth(i).getAttribute('value')
      if (value && value.trim() !== '') {
        await pilotSelect.selectOption(value)
        picked = true
        break
      }
    }
    if (!picked) {
      throw new Error('无可用试点教师，无法创建班级')
    }

    await page.getByTestId('learning-create-class-submit').click()
    await expect(page.getByTestId('learning-create-class-modal')).toBeHidden({ timeout: 30_000 })

    const createdCard = page.locator('.ls-class-card').filter({ hasText: classLabel })
    await expect(createdCard).toBeVisible({ timeout: 30_000 })
    await createdCard.click()

    await page.getByTestId('learning-import-students-open').click()
    await expect(page.getByTestId('learning-import-students-modal')).toBeVisible()

    const studentA = `E2E学生甲${Date.now() % 100000}`
    const studentB = `E2E学生乙${(Date.now() % 100000) + 1}`
    await page.getByTestId('learning-import-students-names').fill(`${studentA}\n${studentB}`)

    await page.getByTestId('learning-import-students-preview').click()
    await expect(page.getByTestId('learning-import-students-preview-table')).toBeVisible({
      timeout: 20_000,
    })

    await page.getByTestId('learning-import-students-run').click()
    await expect(page.getByTestId('learning-import-students-passwords')).toBeVisible({
      timeout: 60_000,
    })

    await expect(page.locator('.ls-roster-table__name').filter({ hasText: studentA })).toBeVisible({
      timeout: 30_000,
    })
    await expect(page.locator('.ls-roster-table__name').filter({ hasText: studentB })).toBeVisible()
  })
})