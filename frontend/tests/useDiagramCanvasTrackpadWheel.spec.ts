import { ref } from 'vue'

import { afterEach, describe, expect, it } from 'vitest'

import { attachCanvasTrackpadWheel } from '@/composables/diagramCanvas/useDiagramCanvasTrackpadWheel'
import type { CanvasInputMode } from '@/config/canvasInputMode'

function canvas(): HTMLDivElement {
  const pane = document.createElement('div')
  pane.className = 'diagram-canvas'
  document.body.appendChild(pane)
  return pane
}

function wheel(init: WheelEventInit): WheelEvent {
  return new WheelEvent('wheel', { bubbles: true, cancelable: true, ...init })
}

describe('attachCanvasTrackpadWheel', () => {
  let detach: (() => void) | null = null

  afterEach(() => {
    detach?.()
    detach = null
    document.body.replaceChildren()
  })

  function attach(mode: CanvasInputMode, handTool = false) {
    const pane = canvas()
    const viewport = { x: 10, y: 20, zoom: 1 }
    detach = attachCanvasTrackpadWheel({
      canvasContainer: ref(pane),
      getViewport: () => viewport,
      setViewport: (next) => {
        viewport.x = next.x
        viewport.y = next.y
        viewport.zoom = next.zoom
      },
      inputMode: () => mode,
      handToolPan: () => handTool,
      canvasFrozen: () => false,
    })
    return { pane, viewport }
  }

  it('pans the laptop canvas on a two-finger pad swipe', () => {
    const { pane, viewport } = attach('laptop')
    const swipe = wheel({ deltaX: 14, deltaY: 8 })
    pane.dispatchEvent(swipe)
    expect(swipe.defaultPrevented).toBe(true)
    expect(viewport).toEqual({ x: -4, y: 12, zoom: 1 })
  })

  it('leaves a mouse-wheel tick and a pinch for zoom', () => {
    const { pane, viewport } = attach('laptop')
    const tick = wheel({ deltaY: 100 })
    pane.dispatchEvent(tick)
    const pinch = wheel({ deltaY: 12, ctrlKey: true })
    pane.dispatchEvent(pinch)
    expect(tick.defaultPrevented).toBe(false)
    expect(pinch.defaultPrevented).toBe(false)
    expect(viewport).toEqual({ x: 10, y: 20, zoom: 1 })
  })

  it('does not pan from the pad in mouse mode, or while the hand tool owns the wheel', () => {
    const mouse = attach('mouse')
    mouse.pane.dispatchEvent(wheel({ deltaX: 14, deltaY: 8 }))
    expect(mouse.viewport).toEqual({ x: 10, y: 20, zoom: 1 })
    detach?.()

    const hand = attach('laptop', true)
    hand.pane.dispatchEvent(wheel({ deltaX: 14, deltaY: 8 }))
    expect(hand.viewport).toEqual({ x: 10, y: 20, zoom: 1 })
  })
})
