/**
 * A wheel click that the browser treats as Back must not leave the canvas
 * when it arrives with a drag. An idle Back click still does.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'

import { attachCanvasMouseButtonGuard } from '@/composables/canvas/useCanvasMouseButtonGuard'

function mouse(type: string, init: MouseEventInit = {}): MouseEvent {
  return new MouseEvent(type, { bubbles: true, cancelable: true, ...init })
}

function canvas(): HTMLDivElement {
  const pane = document.createElement('div')
  pane.className = 'diagram-canvas'
  document.body.appendChild(pane)
  return pane
}

describe('canvas mouse button guard', () => {
  let detach: (() => void) | null = null

  afterEach(() => {
    detach?.()
    detach = null
    document.body.replaceChildren()
    vi.restoreAllMocks()
  })

  it('lets an idle Back or Forward click leave the page', () => {
    detach = attachCanvasMouseButtonGuard()
    const pane = canvas()
    let reached = 0
    pane.addEventListener('mousedown', () => {
      reached += 1
    })

    const back = mouse('mousedown', { button: 3, buttons: 8 })
    pane.dispatchEvent(back)
    const forward = mouse('mousedown', { button: 4, buttons: 16 })
    pane.dispatchEvent(forward)

    expect(back.defaultPrevented).toBe(false)
    expect(forward.defaultPrevented).toBe(false)
    expect(reached).toBe(2)
  })

  it('cancels Back and Forward while the left button is still down', () => {
    detach = attachCanvasMouseButtonGuard()
    const pane = canvas()
    let reached = 0
    pane.addEventListener('mousedown', () => {
      reached += 1
    })
    pane.dispatchEvent(mouse('mousedown', { button: 0, buttons: 1 }))

    const back = mouse('mousedown', { button: 3, buttons: 1 | 8 })
    pane.dispatchEvent(back)

    expect(back.defaultPrevented).toBe(true)
    expect(reached).toBe(1)
  })

  it('cancels Back that arrives as the drag is released', () => {
    detach = attachCanvasMouseButtonGuard()
    const pane = canvas()
    pane.dispatchEvent(mouse('mousedown', { button: 0, buttons: 1, clientX: 0, clientY: 0 }))
    pane.dispatchEvent(mouse('mousemove', { buttons: 1, clientX: 30, clientY: 0 }))
    pane.dispatchEvent(mouse('mouseup', { button: 0, buttons: 0, clientX: 30, clientY: 0 }))

    const back = mouse('mouseup', { button: 3, buttons: 0 })
    pane.dispatchEvent(back)

    expect(back.defaultPrevented).toBe(true)
  })

  it('lets Back through again once the drop has settled', () => {
    let now = 10_000
    vi.spyOn(Date, 'now').mockImplementation(() => now)
    detach = attachCanvasMouseButtonGuard()
    const pane = canvas()
    pane.dispatchEvent(mouse('mousedown', { button: 0, buttons: 1, clientX: 0, clientY: 0 }))
    pane.dispatchEvent(mouse('mousemove', { buttons: 1, clientX: 30, clientY: 0 }))
    pane.dispatchEvent(mouse('mouseup', { button: 0, buttons: 0 }))
    now += 500

    const back = mouse('mousedown', { button: 3, buttons: 8 })
    pane.dispatchEvent(back)

    expect(back.defaultPrevented).toBe(false)
  })

  it('cancels middle-click autoscroll on the canvas and still delivers pan', () => {
    detach = attachCanvasMouseButtonGuard()
    const pane = canvas()
    const field = document.createElement('input')
    pane.appendChild(field)
    let reached = 0
    pane.addEventListener('mousedown', () => {
      reached += 1
    })

    const middle = mouse('mousedown', { button: 1, buttons: 4 })
    pane.dispatchEvent(middle)
    const paste = mouse('mousedown', { button: 1, buttons: 4 })
    field.dispatchEvent(paste)

    expect(middle.defaultPrevented).toBe(true)
    expect(paste.defaultPrevented).toBe(false)
    expect(reached).toBe(2)
  })

  it('keeps a left-button drag alive when the wheel pointer lifts before the drop', () => {
    detach = attachCanvasMouseButtonGuard()
    const pane = canvas()
    let released = 0
    pane.addEventListener('pointerup', () => {
      released += 1
    })
    pane.dispatchEvent(mouse('mousedown', { button: 0, buttons: 1 }))

    const wheel = new PointerEvent('pointerup', {
      button: 1,
      buttons: 1,
      pointerType: 'mouse',
      bubbles: true,
      cancelable: true,
    })
    pane.dispatchEvent(wheel)
    const finger = new PointerEvent('pointerup', {
      button: 0,
      pointerType: 'touch',
      bubbles: true,
      cancelable: true,
    })
    pane.dispatchEvent(finger)

    expect(wheel.defaultPrevented).toBe(true)
    expect(finger.defaultPrevented).toBe(false)
    expect(released).toBe(1)
  })

  it('keeps a left-button drag alive when the wheel clicks before the drop', () => {
    detach = attachCanvasMouseButtonGuard()
    const pane = canvas()
    let released = 0
    pane.addEventListener('mouseup', () => {
      released += 1
    })

    const chord = mouse('mouseup', { button: 1, buttons: 1 })
    pane.dispatchEvent(chord)
    const panEnd = mouse('mouseup', { button: 1, buttons: 0 })
    pane.dispatchEvent(panEnd)
    const drop = mouse('mouseup', { button: 0, buttons: 0 })
    pane.dispatchEvent(drop)

    expect(chord.defaultPrevented).toBe(true)
    expect(panEnd.defaultPrevented).toBe(false)
    expect(drop.defaultPrevented).toBe(false)
    expect(released).toBe(2)
  })

  it('ignores a trackpad scroll while the left button is down on the diagram', () => {
    detach = attachCanvasMouseButtonGuard()
    const pane = canvas()
    let scrolled = 0
    pane.addEventListener('wheel', () => {
      scrolled += 1
    })
    const held = new WheelEvent('wheel', {
      deltaY: 120,
      buttons: 1,
      bubbles: true,
      cancelable: true,
    })
    pane.dispatchEvent(held)
    const idle = new WheelEvent('wheel', {
      deltaY: 120,
      buttons: 0,
      bubbles: true,
      cancelable: true,
    })
    pane.dispatchEvent(idle)
    const field = document.createElement('input')
    pane.appendChild(field)
    const typing = new WheelEvent('wheel', {
      deltaY: 120,
      buttons: 1,
      bubbles: true,
      cancelable: true,
    })
    field.dispatchEvent(typing)

    expect(held.defaultPrevented).toBe(true)
    expect(idle.defaultPrevented).toBe(false)
    expect(typing.defaultPrevented).toBe(false)
    expect(scrolled).toBe(2)
  })

  it('leaves the right button, a click, and the wheel alone', () => {
    detach = attachCanvasMouseButtonGuard()
    const pane = canvas()
    pane.dispatchEvent(mouse('mousedown', { button: 0, buttons: 1, clientX: 0, clientY: 0 }))
    pane.dispatchEvent(mouse('mouseup', { button: 0, buttons: 0, clientX: 1, clientY: 0 }))
    const right = mouse('mousedown', { button: 2, buttons: 2 })
    pane.dispatchEvent(right)
    const zoom = new WheelEvent('wheel', {
      deltaX: 120,
      deltaY: 0,
      bubbles: true,
      cancelable: true,
    })
    pane.dispatchEvent(zoom)

    expect(right.defaultPrevented).toBe(false)
    expect(zoom.defaultPrevented).toBe(false)
  })

  it('stops guarding after the editor unmounts', () => {
    const stop = attachCanvasMouseButtonGuard()
    stop()
    const back = mouse('mousedown', { button: 3, buttons: 1 | 8 })
    document.body.dispatchEvent(back)
    expect(back.defaultPrevented).toBe(false)
  })
})
