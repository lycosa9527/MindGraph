import { nextTick } from 'vue'
import { describe, expect, it, vi } from 'vitest'

import { mountStage, thumb } from './learningShowcaseMount'

vi.mock('@/utils/learningSpaceApi', async () => {
  const actual = await vi.importActual<typeof import('@/utils/learningSpaceApi')>(
    '@/utils/learningSpaceApi',
  )
  return { ...actual, fetchSubmissionPreview: vi.fn(async () => ({ preview_spec: null })) }
})

describe('showcase fullscreen', () => {
  it('hides the filmstrip and restores the split ratio', async () => {
    const { host, app } = await mountStage()
    const split = host.querySelector<HTMLElement>('[data-testid="learning-showcase-split"]')
    const splitter = host.querySelector<HTMLElement>('[data-testid="learning-showcase-splitter"]')
    if (!split || !splitter) throw new Error('split missing')
    split.getBoundingClientRect = () =>
      ({
        width: 1000,
        height: 560,
        top: 0,
        left: 0,
        right: 1000,
        bottom: 560,
        x: 0,
        y: 0,
        toJSON: () => ({}),
      }) as DOMRect
    splitter.dispatchEvent(new PointerEvent('pointerdown', { clientX: 420, bubbles: true }))
    window.dispatchEvent(new PointerEvent('pointermove', { clientX: 0 }))
    window.dispatchEvent(new PointerEvent('pointerup', { clientX: 0 }))
    await nextTick()
    const ratio = split.style.gridTemplateColumns

    thumb(host, 0).click()
    thumb(host, 1).click()
    await nextTick()
    host.querySelector<HTMLButtonElement>('[data-testid="learning-showcase-fullscreen"]')?.click()
    await nextTick()
    expect(host.querySelector('[data-testid="learning-showcase-filmstrip"]')).toBeNull()
    expect(host.querySelectorAll('[data-testid="learning-showcase-slide"]')).toHaveLength(2)

    host.querySelector<HTMLButtonElement>('[data-testid="learning-showcase-fullscreen"]')?.click()
    await nextTick()
    expect(host.querySelector('[data-testid="learning-showcase-filmstrip"]')).not.toBeNull()
    expect(split.style.gridTemplateColumns).toBe(ratio)
    app.unmount()
  })
})
