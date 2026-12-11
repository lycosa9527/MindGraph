import { nextTick } from 'vue'
import { describe, expect, it } from 'vitest'

import { mountStage } from './learningShowcaseMount'

function rect(width: number): DOMRect {
  return {
    width,
    height: 560,
    top: 0,
    left: 0,
    right: width,
    bottom: 560,
    x: 0,
    y: 0,
    toJSON() {
      return {}
    },
  }
}

describe('showcase split', () => {
  it('keeps both panes at least 220px while dragging', async () => {
    const { host, app } = await mountStage()
    const split = host.querySelector<HTMLElement>('[data-testid="learning-showcase-split"]')
    const splitter = host.querySelector<HTMLElement>('[data-testid="learning-showcase-splitter"]')
    if (!split || !splitter) throw new Error('split missing')
    split.getBoundingClientRect = () => rect(1000)

    splitter.dispatchEvent(new PointerEvent('pointerdown', { clientX: 420, bubbles: true }))
    window.dispatchEvent(new PointerEvent('pointermove', { clientX: 0 }))
    window.dispatchEvent(new PointerEvent('pointerup', { clientX: 0 }))
    await nextTick()
    expect(split.style.gridTemplateColumns).toContain('0.22fr')

    splitter.dispatchEvent(new PointerEvent('pointerdown', { clientX: 220, bubbles: true }))
    window.dispatchEvent(new PointerEvent('pointermove', { clientX: 2000 }))
    window.dispatchEvent(new PointerEvent('pointerup', { clientX: 2000 }))
    await nextTick()
    expect(split.style.gridTemplateColumns).toContain('0.78fr')
    expect(split.style.gridTemplateColumns).toContain('0.22fr')
    app.unmount()
  })
})
