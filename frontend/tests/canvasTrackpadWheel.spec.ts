import { describe, expect, it } from 'vitest'

import { canvasInputUsesTrackpadPan } from '@/config/canvasInputMode'
import { classifyCanvasWheel, trackpadPanDelta } from '@/utils/canvasTrackpadWheel'

function wheel(
  partial: Partial<{
    ctrlKey: boolean
    metaKey: boolean
    deltaMode: number
    deltaX: number
    deltaY: number
  }>
) {
  return {
    ctrlKey: false,
    metaKey: false,
    deltaMode: 0,
    deltaX: 0,
    deltaY: 0,
    ...partial,
  }
}

describe('canvasTrackpadWheel', () => {
  it('pans laptop and board pads, and leaves mouse and phone on their own wheel rules', () => {
    expect(canvasInputUsesTrackpadPan('laptop')).toBe(true)
    expect(canvasInputUsesTrackpadPan('board')).toBe(true)
    expect(canvasInputUsesTrackpadPan('mouse')).toBe(false)
    expect(canvasInputUsesTrackpadPan('mobile')).toBe(false)
  })

  it('treats pinch, a mouse tick, and a two-finger swipe as different wheel kinds', () => {
    expect(classifyCanvasWheel(wheel({ ctrlKey: true, deltaY: 8 }), null, 0)).toBe('pinch-zoom')
    expect(classifyCanvasWheel(wheel({ deltaY: 100 }), null, 0)).toBe('mouse-zoom')
    expect(classifyCanvasWheel(wheel({ deltaMode: 1, deltaY: 3 }), null, 0)).toBe('mouse-zoom')
    expect(classifyCanvasWheel(wheel({ deltaX: 12, deltaY: 4 }), null, 0)).toBe('trackpad-pan')
    expect(classifyCanvasWheel(wheel({ deltaY: 6.5 }), null, 0)).toBe('trackpad-pan')
    expect(classifyCanvasWheel(wheel({ deltaY: 18 }), null, 0)).toBe('trackpad-pan')
  })

  it('keeps a short pad swipe panning even if a later tick looks like a mouse wheel', () => {
    const first = classifyCanvasWheel(wheel({ deltaX: 3, deltaY: 9 }), null, 1000)
    expect(first).toBe('trackpad-pan')
    expect(classifyCanvasWheel(wheel({ deltaY: 100 }), { kind: first, at: 1000 }, 1040)).toBe(
      'trackpad-pan'
    )
    expect(classifyCanvasWheel(wheel({ deltaY: 100 }), { kind: first, at: 1000 }, 1200)).toBe(
      'mouse-zoom'
    )
  })

  it('maps line-mode wheel deltas into pixels for pan', () => {
    expect(trackpadPanDelta(wheel({ deltaMode: 1, deltaX: 2, deltaY: -3 }))).toEqual({
      dx: 32,
      dy: -48,
    })
  })
})
