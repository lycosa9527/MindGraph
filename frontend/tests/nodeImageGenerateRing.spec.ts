import { afterEach, describe, expect, it } from 'vitest'

import { expandRingBorderRadius, measureNodeImageRingBox } from '@/utils/nodeImageGenerateRing'

const originalGetComputedStyle = window.getComputedStyle.bind(window)

afterEach(() => {
  window.getComputedStyle = originalGetComputedStyle
})

function stubComputedRadius(el: HTMLElement, borderRadius: string): void {
  window.getComputedStyle = ((target: Element) => {
    if (target === el) {
      return { borderRadius } as CSSStyleDeclaration
    }
    return originalGetComputedStyle(target)
  }) as typeof window.getComputedStyle
}

function stubRect(el: Element, rect: Partial<DOMRect>): void {
  const full: DOMRect = {
    x: rect.left ?? 0,
    y: rect.top ?? 0,
    left: rect.left ?? 0,
    top: rect.top ?? 0,
    right: (rect.left ?? 0) + (rect.width ?? 0),
    bottom: (rect.top ?? 0) + (rect.height ?? 0),
    width: rect.width ?? 0,
    height: rect.height ?? 0,
    toJSON: () => ({}),
  }
  el.getBoundingClientRect = () => full
}

describe('expandRingBorderRadius', () => {
  it('keeps circles and pills fully round after padding', () => {
    expect(expandRingBorderRadius('50%', 4)).toBe('50%')
    expect(expandRingBorderRadius('9999px', 4)).toBe('9999px')
  })

  it('grows modest corner radii and keeps rectangles square', () => {
    expect(expandRingBorderRadius('8px', 4)).toBe('12px')
    expect(expandRingBorderRadius('0px', 4)).toBe('0px')
  })
})

describe('measureNodeImageRingBox', () => {
  it('keeps the wrapper box for mind-map underline nodes', () => {
    const nodeEl = document.createElement('div')
    const underline = document.createElement('div')
    underline.className = 'mind-map-underline-node'
    nodeEl.appendChild(underline)
    stubRect(nodeEl, { left: 10, top: 20, width: 100, height: 40 })

    expect(measureNodeImageRingBox(nodeEl, 4)).toEqual({
      left: 6,
      top: 16,
      width: 108,
      height: 48,
      borderRadius: '12px',
    })
  })

  it('follows a circle node instead of the vue-flow wrapper', () => {
    const nodeEl = document.createElement('div')
    const circle = document.createElement('div')
    circle.className = 'circle-node'
    circle.style.borderRadius = '50%'
    nodeEl.appendChild(circle)
    stubRect(nodeEl, { left: 0, top: 0, width: 140, height: 140 })
    stubRect(circle, { left: 20, top: 20, width: 80, height: 80 })
    stubComputedRadius(circle, '50%')

    expect(measureNodeImageRingBox(nodeEl, 4)).toEqual({
      left: 16,
      top: 16,
      width: 88,
      height: 88,
      borderRadius: '50%',
    })
  })

  it('follows a concept-map pill and ignores the link-handle wrapper', () => {
    const nodeEl = document.createElement('div')
    const wrapper = document.createElement('div')
    wrapper.className = 'concept-node-wrapper'
    const pill = document.createElement('div')
    pill.className = 'concept-node'
    pill.style.borderRadius = '9999px'
    wrapper.appendChild(pill)
    nodeEl.appendChild(wrapper)
    stubRect(nodeEl, { left: 0, top: 0, width: 160, height: 70 })
    stubRect(pill, { left: 8, top: 18, width: 120, height: 36 })
    stubComputedRadius(pill, '9999px')

    expect(measureNodeImageRingBox(nodeEl, 4)).toEqual({
      left: 4,
      top: 14,
      width: 128,
      height: 44,
      borderRadius: '9999px',
    })
  })
})
