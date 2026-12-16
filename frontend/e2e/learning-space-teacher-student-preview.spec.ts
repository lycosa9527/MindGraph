import { expect, test, type Page } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'

/**
 * Teacher whole-shell student preview against a live stack.
 * Requires PLAYWRIGHT_STORAGE_STATE (pilot teacher session) — no captcha bypass.
 *
 * Local mint (repo root, backend on :9527):
 *   python scripts/mint_playwright_ls_pilot_storage.py
 * Then from frontend/e2e (isolated @playwright/test):
 *   PLAYWRIGHT_STORAGE_STATE=.auth/pilot-teacher.json PLAYWRIGHT_BASE_URL=http://127.0.0.1:41732 \
 *     node node_modules/@playwright/test/cli.js test learning-space-teacher-student-preview.spec.ts
 */
const storageStatePath = process.env.PLAYWRIGHT_STORAGE_STATE?.trim()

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
      '需要已登录教师会话。设置 PLAYWRIGHT_STORAGE_STATE 指向教师 storage JSON（勿在 E2E 中绕过验证码）。',
    )
  }
  await expect(page.locator('.ls-app')).toBeVisible({ timeout: 30_000 })
  await dismissBlockingDialogs(page)
}

test.describe('教师预览学生端整壳', () => {
  test.beforeAll(() => {
    if (!storageStatePath) {
      throw new Error(
        '缺少 PLAYWRIGHT_STORAGE_STATE。请先用浏览器登录试点教师（如 13800138099）并导出 storage，或生成含 access_token 的 Playwright storage JSON。',
      )
    }
    if (!fs.existsSync(path.resolve(storageStatePath))) {
      throw new Error(`PLAYWRIGHT_STORAGE_STATE 文件不存在: ${storageStatePath}`)
    }
  })

  test('班级入口 → 桌面/手机预览 → 只读门控 → 退出', async ({ page }) => {
    await ensureLearningSpace(page)

    await page.getByRole('tab', { name: /班级|Classes/i }).click()
    await expect(page.getByTestId('learning-preview-student-shell')).toBeVisible()

    const classCard = page.locator('.ls-class-card').first()
    await expect(classCard).toBeVisible({ timeout: 20_000 })
    await classCard.click()
    await expect(page.getByTestId('learning-preview-student-shell')).toBeEnabled()

    await page.getByTestId('learning-preview-student-shell').click()
    const preview = page.getByTestId('learning-student-preview')
    await expect(preview).toBeVisible()
    await expect(
      preview.getByText(/正在预览学生端|Previewing student view/i),
    ).toBeVisible()

    const studentTabs = page.locator('.ls-app__tabs [role="tab"]')
    await expect(studentTabs.filter({ hasText: /首页|Home/i })).toBeVisible()
    await expect(studentTabs.filter({ hasText: /班级作业|Class assignments/i })).toBeVisible()
    await expect(studentTabs.filter({ hasText: /我的作品集|My portfolio/i })).toBeVisible()

    await studentTabs.filter({ hasText: /班级作业|Class assignments/i }).click()
    const assignmentCard = page.locator('.ls-asg-card, .ls-student-card').first()
    await expect(assignmentCard).toBeVisible({ timeout: 20_000 })
    await assignmentCard.click()

    const doHomework = page.getByTestId('learning-student-do-homework')
    await expect(doHomework).toBeVisible()
    await expect(doHomework).toBeDisabled()
    await doHomework.click({ force: true })
    await expect(page).not.toHaveURL(/\/canvas/)
    await expect(page.getByTestId('learning-preview-layout-desktop')).toHaveCount(0)
    await expect(page.getByTestId('learning-preview-layout-mobile')).toHaveCount(0)

    await studentTabs.filter({ hasText: /我的作品集|My portfolio/i }).click()
    await expect(page.getByTestId('learning-preview-works-empty')).toBeVisible()

    await page.getByTestId('learning-preview-exit').click()
    await expect(page.getByTestId('learning-student-preview')).toHaveCount(0)
    await expect(page.getByTestId('learning-preview-student-shell')).toBeVisible()
  })
})
