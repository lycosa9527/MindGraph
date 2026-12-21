/**
 * Tablet / board box-select uses one finger on empty canvas.
 * Mouse slash still owns the plain pointer drag, so Control stays on that path.
 */
import type { NodeScreenRect } from '@/utils/canvasTouchGestures'

export type ScreenRect = {
  left: number
  top: number
  right: number
  bottom: number
}

export function screenRectFromPoints(ax: number, ay: number, bx: number, by: number): ScreenRect {
  return {
    left: Math.min(ax, bx),
    top: Math.min(ay, by),
    right: Math.max(ax, bx),
    bottom: Math.max(ay, by),
  }
}

function rectsOverlap(a: ScreenRect, b: NodeScreenRect): boolean {
  return a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top
}

export function nodeIdsInScreenRect(nodes: NodeScreenRect[], rect: ScreenRect): string[] {
  return nodes.filter((node) => rectsOverlap(rect, node)).map((node) => node.id)
}

export type BoardMarqueeSession = {
  begin: (x: number, y: number) => void
  move: (x: number, y: number) => void
  finish: (nodes: NodeScreenRect[]) => string[] | null
  cancel: () => void
  active: () => boolean
}

/** Draw a finger marquee on the canvas host and collect the nodes it covers. */
export function createBoardMarqueeSession(host: HTMLElement): BoardMarqueeSession {
  let startX = 0
  let startY = 0
  let current: ScreenRect | null = null
  let overlay: HTMLDivElement | null = null

  function ensureOverlay(): HTMLDivElement {
    if (overlay) return overlay
    overlay = document.createElement('div')
    overlay.className = 'canvas-board-marquee'
    host.appendChild(overlay)
    return overlay
  }

  function paint(rect: ScreenRect): void {
    const bounds = host.getBoundingClientRect()
    const box = ensureOverlay()
    box.style.left = `${rect.left - bounds.left}px`
    box.style.top = `${rect.top - bounds.top}px`
    box.style.width = `${Math.max(0, rect.right - rect.left)}px`
    box.style.height = `${Math.max(0, rect.bottom - rect.top)}px`
  }

  function hide(): void {
    overlay?.remove()
    overlay = null
    current = null
  }

  return {
    begin(x: number, y: number): void {
      startX = x
      startY = y
      current = screenRectFromPoints(x, y, x, y)
      paint(current)
    },
    move(x: number, y: number): void {
      if (!current) return
      current = screenRectFromPoints(startX, startY, x, y)
      paint(current)
    },
    finish(nodes: NodeScreenRect[]): string[] | null {
      if (!current) return null
      const ids = nodeIdsInScreenRect(nodes, current)
      hide()
      return ids
    },
    cancel(): void {
      hide()
    },
    active(): boolean {
      return current !== null
    },
  }
}
