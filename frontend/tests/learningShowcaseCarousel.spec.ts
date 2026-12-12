import { nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { mountStage, thumb } from './learningShowcaseMount'

vi.mock('@/utils/learningSpaceApi', async () => {
  const actual = await vi.importActual<typeof import('@/utils/learningSpaceApi')>(
    '@/utils/learningSpaceApi',
  )
  return {
    ...actual,
    fetchSubmissionPreview: vi.fn(async () => ({
      preview_spec: null,
      preview_diagram_type: 'mind_map',
      preview_title: '图',
    })),
  }
})

function caption(host: HTMLElement): string {
  return host.querySelector('figcaption')?.textContent ?? ''
}

describe('showcase carousel interval', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('uses the interval the teacher just set', async () => {
    vi.useFakeTimers()
    const { host, app } = await mountStage()
    thumb(host, 0).click()
    thumb(host, 1).click()
    await nextTick()
    host.querySelector<HTMLButtonElement>('[data-testid="learning-showcase-mode-carousel"]')?.click()
    await nextTick()
    const start = [...host.querySelectorAll<HTMLButtonElement>('.ls-showcase__interval button')][2]
    start?.click()
    await nextTick()
    await vi.advanceTimersByTimeAsync(19_000)
    expect(caption(host)).toContain('学生1')

    const minus = [...host.querySelectorAll<HTMLButtonElement>('.ls-showcase__interval button')][0]
    minus?.click()
    minus?.click()
    minus?.click()
    await nextTick()
    expect(host.querySelector('[data-testid="learning-showcase-interval"]')?.textContent).toContain('5')
    await vi.advanceTimersByTimeAsync(5_000)
    expect(caption(host)).toContain('学生2')

    host.querySelector<HTMLButtonElement>('[data-testid="learning-showcase-edge-prev"]')?.click()
    await nextTick()
    expect(caption(host)).toContain('学生1')
    await vi.advanceTimersByTimeAsync(6_000)
    expect(caption(host)).toContain('学生1')
    app.unmount()
  })
})
