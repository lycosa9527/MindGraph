import { expect, test, type Locator, type Page } from '@playwright/test'

const MIN_PANE = 220

async function login(page: Page): Promise<void> {
  await page.goto('/learning-space')
  const phone = page.locator('#login-phone')
  if (!(await phone.isVisible().catch(() => false))) return

  const account = process.env.MG_TEACHER_ACCOUNT
  const password = process.env.MG_TEACHER_PASSWORD
  if (!account || !password) {
    throw new Error(
      '学习空间需要登录。设置 MG_TEACHER_ACCOUNT 与 MG_TEACHER_PASSWORD，或提供已登录的 PLAYWRIGHT_STORAGE_STATE。',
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

async function openDiagramWall(page: Page): Promise<void> {
  await login(page)
  if (!page.url().includes('/learning-space')) {
    await page.goto('/learning-space')
  }
  const cards = page.locator('.ls-asg-card')
  await expect(cards.first()).toBeVisible()
  const count = await cards.count()
  for (let i = 0; i < count; i += 1) {
    await cards.nth(i).getByRole('button', { name: '详情与批改' }).click()
    await expect(page.locator('.ls-section-title')).toBeVisible()
    const submitted = await page.locator('.ls-thumb-card').count()
    if (submitted >= 6 && (await page.getByTestId('learning-showcase-open').isVisible())) {
      return
    }
    await page.locator('.ls-back').first().click()
    await expect(cards.first()).toBeVisible()
  }
  throw new Error(`看过 ${count} 次作业，没有至少 6 份带图提交。`)
}

async function leaveFour(page: Page): Promise<void> {
  const selectAll = page.getByTestId('learning-showcase-select-all')
  await selectAll.click()
  await expect(selectAll).toHaveText('取消全选')
  await selectAll.click()
  await expect(selectAll).toHaveText('全选')
  const thumbs = page.getByTestId('learning-showcase-thumb')
  for (let i = 0; i < 4; i += 1) {
    await thumbs.nth(i).click()
  }
  await expect(page.getByTestId('learning-showcase-slide')).toHaveCount(4)
}

async function dragToMinLeft(page: Page): Promise<void> {
  const split = page.getByTestId('learning-showcase-split')
  const handle = page.getByTestId('learning-showcase-splitter')
  const box = await split.boundingBox()
  const grip = await handle.boundingBox()
  if (!box || !grip) throw new Error('分界线不在页面上')
  const y = grip.y + grip.height / 2
  await page.mouse.move(grip.x + grip.width / 2, y)
  await page.mouse.down()
  await page.mouse.move(box.x + MIN_PANE, y)
  await page.mouse.up()
}

function paneWidth(locator: Locator): Promise<number> {
  return locator.evaluate((el) => el.getBoundingClientRect().width)
}

test.describe('作品展示', () => {
  test.beforeEach(async ({ page }) => {
    await openDiagramWall(page)
  })

  test('入口在作品墙标题行', async ({ page }) => {
    const open = page.getByTestId('learning-showcase-open')
    await expect(open).toBeVisible()
    await expect(page.locator('.ls-section-title').getByTestId('learning-showcase-open')).toBeVisible()
    await expect(page.locator('.ls-page-head__actions').getByTestId('learning-showcase-open')).toHaveCount(0)
    await open.click()
    await expect(page.getByTestId('learning-showcase-stage')).toBeVisible()
    await expect(page.getByTestId('learning-showcase-filmstrip')).toBeVisible()
    await expect(page.getByTestId('learning-showcase-slide')).toHaveCount(0)
  })

  test('单列点选和全选', async ({ page }) => {
    await page.getByTestId('learning-showcase-open').click()
    const film = page.getByTestId('learning-showcase-filmstrip')
    const columns = await film.locator('.ls-showcase__film-list').evaluate((el) => {
      return getComputedStyle(el).gridTemplateColumns.split(' ').filter(Boolean).length
    })
    expect(columns).toBe(1)
    await page.getByTestId('learning-showcase-thumb').nth(0).click()
    await page.getByTestId('learning-showcase-thumb').nth(2).click()
    await expect(page.getByTestId('learning-showcase-thumb').nth(0)).toHaveAttribute('data-order', '1')
    await expect(page.getByTestId('learning-showcase-thumb').nth(2)).toHaveAttribute('data-order', '2')
    const selectAll = page.getByTestId('learning-showcase-select-all')
    await selectAll.click()
    await expect(selectAll).toHaveText('取消全选')
    const total = await page.getByTestId('learning-showcase-thumb').count()
    await expect(page.getByTestId('learning-showcase-slide')).toHaveCount(total)
  })

  test('拖动分界线时两侧都不小于 220 像素', async ({ page }) => {
    await page.getByTestId('learning-showcase-open').click()
    await page.getByTestId('learning-showcase-thumb').first().click()
    await dragToMinLeft(page)
    expect(await paneWidth(page.getByTestId('learning-showcase-filmstrip'))).toBeGreaterThanOrEqual(MIN_PANE - 1)
    expect(await paneWidth(page.getByTestId('learning-showcase-stage-view'))).toBeGreaterThanOrEqual(MIN_PANE - 1)
  })

  test('四张对比是两行两列', async ({ page }) => {
    await page.getByTestId('learning-showcase-open').click()
    await leaveFour(page)
    const compare = page.getByTestId('learning-showcase-compare')
    const shape = await compare.evaluate((el) => {
      const style = getComputedStyle(el)
      return {
        columns: style.gridTemplateColumns.split(' ').filter(Boolean).length,
        rows: style.gridTemplateRows.split(' ').filter(Boolean).length,
      }
    })
    expect(shape).toEqual({ columns: 2, rows: 2 })
  })

  test('依次展示只在左右边缘翻页', async ({ page }) => {
    await page.getByTestId('learning-showcase-open').click()
    await leaveFour(page)
    await page.getByTestId('learning-showcase-mode-sequence').click()
    await expect(page.getByTestId('learning-showcase-edge-prev')).toHaveCount(0)
    await expect(page.getByTestId('learning-showcase-arrow-next')).toHaveCount(0)
    await page.getByTestId('learning-showcase-edge-next').hover()
    await expect(page.getByTestId('learning-showcase-arrow-next')).toBeVisible()
    await page.getByTestId('learning-showcase-edge-next').click()
    await page.getByTestId('learning-showcase-edge-next').click()
    await expect(page.locator('.ls-showcase__slide--single figcaption')).toContainText('3 / 4')
    await page.getByTestId('learning-showcase-edge-prev').click()
    await expect(page.locator('.ls-showcase__slide--single figcaption')).toContainText('2 / 4')
  })

  test('轮播改成 5 秒后按新间隔翻页', async ({ page }) => {
    await page.getByTestId('learning-showcase-open').click()
    await leaveFour(page)
    await page.getByTestId('learning-showcase-mode-carousel').click()
    const minus = page.locator('.ls-showcase__interval button').first()
    await minus.click()
    await minus.click()
    await minus.click()
    await expect(page.getByTestId('learning-showcase-interval')).toContainText('5')
    const before = await page.locator('.ls-showcase__slide--single figcaption').innerText()
    await page.locator('.ls-showcase__interval button').nth(2).click()
    await expect(page.getByTestId('learning-showcase-remaining')).toBeVisible()
    await expect(page.locator('.ls-showcase__slide--single figcaption')).not.toHaveText(before, {
      timeout: 7_000,
    })
  })

  test('全屏只收起左栏，退出后人选还在', async ({ page }) => {
    await page.getByTestId('learning-showcase-open').click()
    await leaveFour(page)
    await page.getByTestId('learning-showcase-fullscreen').click()
    await expect(page.getByTestId('learning-showcase-filmstrip')).toHaveCount(0)
    await page.getByTestId('learning-showcase-fullscreen').click()
    await expect(page.getByTestId('learning-showcase-filmstrip')).toBeVisible()
    await expect(page.getByTestId('learning-showcase-slide')).toHaveCount(4)
    await dragToMinLeft(page)
    expect(await paneWidth(page.getByTestId('learning-showcase-filmstrip'))).toBeGreaterThanOrEqual(MIN_PANE - 1)
  })

  test('教研听课出示学生括号图', async ({ page }) => {
    const open = page.getByTestId('learning-showcase-open')
    await expect(page.locator('.ls-section-title').getByTestId('learning-showcase-open')).toBeVisible()
    await expect(page.locator('.ls-page-head__actions').getByTestId('learning-showcase-open')).toHaveCount(0)
    await open.click()
    await leaveFour(page)
    const compare = page.getByTestId('learning-showcase-compare')
    await expect(compare).toHaveCSS('grid-template-rows', /.+/)
    const shape = await compare.evaluate((el) => getComputedStyle(el).gridTemplateRows.split(' ').length)
    expect(shape).toBe(2)

    await dragToMinLeft(page)
    expect(await paneWidth(page.getByTestId('learning-showcase-filmstrip'))).toBeGreaterThanOrEqual(MIN_PANE - 1)
    expect(await paneWidth(page.getByTestId('learning-showcase-stage-view'))).toBeGreaterThanOrEqual(MIN_PANE - 1)

    await page.getByTestId('learning-showcase-mode-sequence').click()
    await page.getByTestId('learning-showcase-edge-next').click()
    await page.getByTestId('learning-showcase-edge-next').click()
    await expect(page.locator('.ls-showcase__slide--single figcaption')).toContainText('3 / 4')
    await page.getByTestId('learning-showcase-edge-prev').click()
    await expect(page.locator('.ls-showcase__slide--single figcaption')).toContainText('2 / 4')

    await page.getByTestId('learning-showcase-mode-carousel').click()
    const minus = page.locator('.ls-showcase__interval button').first()
    await minus.click()
    await minus.click()
    await minus.click()
    await expect(page.getByTestId('learning-showcase-interval')).toContainText('5')
    const before = await page.locator('.ls-showcase__slide--single figcaption').innerText()
    await page.locator('.ls-showcase__interval button').nth(2).click()
    await expect(page.getByTestId('learning-showcase-remaining')).toBeVisible()
    await expect(page.locator('.ls-showcase__slide--single figcaption')).not.toHaveText(before, {
      timeout: 7_000,
    })

    await page.getByTestId('learning-showcase-fullscreen').click()
    await expect(page.getByTestId('learning-showcase-filmstrip')).toHaveCount(0)
    await page.getByTestId('learning-showcase-fullscreen').click()
    await expect(page.locator('.ls-showcase__order')).toHaveCount(4)

    await page.getByTestId('learning-showcase-back').click()
    await expect(page.getByTestId('learning-showcase-stage')).toHaveCount(0)
    await page.locator('.ls-thumb-card').first().click()
    await expect(page.locator('.ls-review')).toBeVisible()
  })
})
