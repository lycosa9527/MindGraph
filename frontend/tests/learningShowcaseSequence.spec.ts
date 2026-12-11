import { nextTick } from 'vue'
import { describe, expect, it, vi } from 'vitest'

import { mountStage, thumb } from './learningShowcaseMount'

vi.mock('@/utils/learningSpaceApi', async () => {
  const actual = await vi.importActual<typeof import('@/utils/learningSpaceApi')>(
    '@/utils/learningSpaceApi',
  )
  return {
    ...actual,
    fetchSubmissionPreview: vi.fn(async () => ({
      preview_spec: { topic: '地球' },
      preview_diagram_type: 'mind_map',
      preview_title: '图',
    })),
  }
})

describe('showcase sequence edges', () => {
  it('shows arrows only on the side edges and steps one work at a time', async () => {
    const { host, app } = await mountStage()
    thumb(host, 0).click()
    thumb(host, 1).click()
    thumb(host, 2).click()
    await nextTick()
    host.querySelector<HTMLButtonElement>('[data-testid="learning-showcase-mode-sequence"]')?.click()
    await nextTick()

    expect(host.querySelector('[data-testid="learning-showcase-compare"]')).toBeNull()
    expect(host.querySelector('[data-testid="learning-showcase-arrow-next"]')).toBeNull()
    expect(host.querySelector('[data-testid="learning-showcase-edge-prev"]')).toBeNull()

    const next = host.querySelector<HTMLButtonElement>('[data-testid="learning-showcase-edge-next"]')
    next?.dispatchEvent(new MouseEvent('mouseenter', { bubbles: true }))
    await nextTick()
    expect(host.querySelector('[data-testid="learning-showcase-arrow-next"]')).not.toBeNull()
    next?.click()
    await nextTick()
    expect(host.querySelector('figcaption')?.textContent).toContain('学生2')

    const prev = host.querySelector<HTMLButtonElement>('[data-testid="learning-showcase-edge-prev"]')
    prev?.click()
    await nextTick()
    expect(host.querySelector('figcaption')?.textContent).toContain('学生1')
    expect(host.querySelector('[data-testid="learning-showcase-edge-prev"]')).toBeNull()

    host.querySelector<HTMLButtonElement>('.ls-showcase__modes button')?.click()
    await nextTick()
    expect(host.querySelector('[data-testid="learning-showcase-edge-next"]')).toBeNull()
    app.unmount()
  })
})
