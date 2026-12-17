import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  calculateBubbleMapRadius,
  measureTextDimensions,
} from '@/stores/specLoader/textMeasurement'
import { scheduleMindMapRelayoutWhenFontsLoad } from '@/utils/mindMapFontRelayout'

describe('layout measurement isolation', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('does not cap a bubble at the previous wrapped label width', () => {
    vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockImplementation(function (
      this: HTMLElement
    ) {
      return Math.min(180, Number.parseFloat(this.style.maxWidth) || Infinity)
    })
    const expected = calculateBubbleMapRadius('First wide label')
    measureTextDimensions('Narrow wrapped label', 16, { maxWidth: 50 })
    expect(calculateBubbleMapRadius('Other wide label')).toBe(expected)
  })

  it('restacks each canvas once, even when their load and measurement batches overlap', async () => {
    const fonts = new EventTarget()
    const ready = Promise.resolve(fonts)
    vi.stubGlobal('document', { fonts: Object.assign(fonts, { status: 'loading', ready }) })
    const editor = vi.fn()
    const preview = vi.fn()
    scheduleMindMapRelayoutWhenFontsLoad(editor)
    scheduleMindMapRelayoutWhenFontsLoad(preview)
    scheduleMindMapRelayoutWhenFontsLoad(editor)
    await ready
    expect(editor).toHaveBeenCalledOnce()
    expect(preview).toHaveBeenCalledOnce()
  })
})
