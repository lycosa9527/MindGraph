import { expect, test, type Page } from '@playwright/test'

async function loginStudent(page: Page): Promise<void> {
  await page.goto('/m/learning-space')
  const phone = page.locator('#login-phone')
  if (!(await phone.isVisible().catch(() => false))) return

  const account = process.env.MG_STUDENT_ACCOUNT
  const password = process.env.MG_STUDENT_PASSWORD
  if (!account || !password) {
    throw new Error(
      '手机端学习空间提交需要学生登录。设置 MG_STUDENT_ACCOUNT 与 MG_STUDENT_PASSWORD，或提供已登录的 PLAYWRIGHT_STORAGE_STATE。'
    )
  }
  await phone.fill(account)
  await page.locator('#login-password').fill(password)
  if (await page.locator('#login-captcha').isVisible().catch(() => false)) {
    throw new Error('登录页要求图形验证码。此场景不绕过验证码，也不能代填验证码。')
  }
  const tencent = page.locator('#TencentCaptcha, .tcaptcha-transform, iframe[src*="captcha"]')
  if (await tencent.first().isVisible().catch(() => false)) {
    throw new Error('登录页要求腾讯验证码。此场景不绕过验证码。')
  }
  await page.locator('form button[type="submit"]').first().click()
  await expect(phone).toBeHidden()
}

test.use({ viewport: { width: 390, height: 844 } })

test('mobile homework canvas shows a compact submit bar outside the icon toolbar', async ({
  page,
}) => {
  await loginStudent(page)
  if (!page.url().includes('/m/learning-space')) {
    await page.goto('/m/learning-space')
  }

  const doHomework = page.getByRole('button', { name: /去做作业|编辑并重新提交|Do homework|Edit/i })
  if (!(await doHomework.first().isVisible().catch(() => false))) {
    // Fall back: open first assignment card then look for the action.
    const card = page.locator('.ls-asg-card, .ls-student-card, article').first()
    if (await card.isVisible().catch(() => false)) {
      await card.click()
    }
  }
  const openBtn = page.getByRole('button', {
    name: /去做作业|编辑并重新提交|Do homework|Edit and resubmit/i,
  })
  await expect(openBtn.first()).toBeVisible({ timeout: 30_000 })
  await openBtn.first().click()

  await expect(page).toHaveURL(/\/m\/canvas\?.*assignmentId=/)
  const bar = page.getByTestId('mobile-homework-submit-bar')
  await expect(bar).toBeVisible()
  await expect(bar.getByRole('button', { name: /提交作业|重新提交|已提交|作业已截止/ })).toBeVisible()

  const toolbar = page.locator('.mobile-toolbar')
  await expect(toolbar.getByRole('button', { name: '提交作业' })).toHaveCount(0)

  await page.goto('/m/canvas')
  await expect(page.getByTestId('mobile-homework-submit-bar')).toHaveCount(0)
})
