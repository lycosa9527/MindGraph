import { describe, expect, it } from 'vitest'

import { resolveFloatingToolbarAnchor } from '@/composables/canvasToolbar/useNodeFloatingToolbarPosition'

const CONTAINER = { left: 0, top: 0, right: 1000, bottom: 800 }

describe('resolveFloatingToolbarAnchor', () => {
  it('places the toolbar above when there is room after fit-to-screen', () => {
    const pos = resolveFloatingToolbarAnchor({
      nodeBounds: { left: 400, top: 120, right: 520, bottom: 160 },
      containerBounds: CONTAINER,
      toolbarHeight: 40,
      toolbarWidth: 360,
      gapPx: 10,
      padPx: 8,
    })
    expect(pos.visible).toBe(true)
    expect(pos.placement).toBe('above')
    expect(pos.top).toBe(110)
    expect(pos.left).toBe(460)
  })

  it('flips below when the node sits at the top edge', () => {
    const pos = resolveFloatingToolbarAnchor({
      nodeBounds: { left: 400, top: 12, right: 520, bottom: 52 },
      containerBounds: CONTAINER,
      toolbarHeight: 40,
      toolbarWidth: 360,
      gapPx: 10,
      padPx: 8,
    })
    expect(pos.placement).toBe('below')
    expect(pos.top).toBe(62)
  })

  it('clamps horizontally so a wide bar stays inside the container', () => {
    const pos = resolveFloatingToolbarAnchor({
      nodeBounds: { left: 0, top: 200, right: 40, bottom: 240 },
      containerBounds: CONTAINER,
      toolbarHeight: 40,
      toolbarWidth: 360,
      gapPx: 10,
      padPx: 8,
    })
    // half width 180 + pad 8
    expect(pos.left).toBe(188)
    expect(pos.placement).toBe('above')
  })

  it('places the toolbar to the right of a concept-map link icon when there is room', () => {
    const pos = resolveFloatingToolbarAnchor({
      nodeBounds: { left: 400, top: 120, right: 520, bottom: 160 },
      containerBounds: CONTAINER,
      toolbarHeight: 40,
      toolbarWidth: 360,
      gapPx: 10,
      padPx: 8,
      besideHandle: { left: 450, top: 99, right: 470, bottom: 119 },
    })
    expect(pos.visible).toBe(true)
    expect(pos.placement).toBe('above')
    // handle.right 470 + gap 10 + half width 180
    expect(pos.left).toBe(660)
    expect(pos.top).toBe(110)
  })

  it('places the toolbar to the left of the icon when the right side is tight', () => {
    const pos = resolveFloatingToolbarAnchor({
      nodeBounds: { left: 860, top: 120, right: 980, bottom: 160 },
      containerBounds: CONTAINER,
      toolbarHeight: 40,
      toolbarWidth: 360,
      gapPx: 10,
      padPx: 8,
      besideHandle: { left: 910, top: 99, right: 930, bottom: 119 },
    })
    expect(pos.placement).toBe('above')
    // handle.left 910 - gap 10 - half width 180
    expect(pos.left).toBe(720)
    expect(pos.top).toBe(110)
  })

  it('falls back above the icon when neither side can hold the bar', () => {
    const pos = resolveFloatingToolbarAnchor({
      nodeBounds: { left: 200, top: 120, right: 280, bottom: 160 },
      containerBounds: { left: 0, top: 0, right: 400, bottom: 800 },
      toolbarHeight: 40,
      toolbarWidth: 360,
      gapPx: 10,
      padPx: 8,
      besideHandle: { left: 230, top: 99, right: 250, bottom: 119 },
    })
    expect(pos.placement).toBe('above')
    expect(pos.top).toBe(89)
    // Union center 240, clamped so the 360px bar stays inside the 400px container.
    expect(pos.left).toBe(212)
  })

  it('flips below the node when the icon sits too close to the top edge', () => {
    const pos = resolveFloatingToolbarAnchor({
      nodeBounds: { left: 400, top: 12, right: 520, bottom: 52 },
      containerBounds: CONTAINER,
      toolbarHeight: 40,
      toolbarWidth: 360,
      gapPx: 10,
      padPx: 8,
      besideHandle: { left: 450, top: -9, right: 470, bottom: 11 },
    })
    expect(pos.placement).toBe('below')
    expect(pos.top).toBe(62)
  })
})
