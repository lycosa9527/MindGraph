/**
 * Geometry for the canvas node-image generation ring.
 * Mind-map underline nodes keep the current wrapper box; other nodes follow painted chrome.
 */

export const NODE_IMAGE_RING_PAD_PX = 4
export const NODE_IMAGE_RING_UNDERLINE_RADIUS = '12px'

const NODE_SHAPE_SELECTOR = [
  '.circle-node',
  '.concept-node',
  '.topic-node',
  '.branch-node',
  '.flow-node',
  '.brace-node',
  '.flow-substep-node',
].join(', ')

const UNDERLINE_SELECTOR = [
  '.mind-map-underline-node',
  '.circle-node--underline',
  '.node-shape-underline',
].join(', ')

export type NodeImageRingBox = {
  left: number
  top: number
  width: number
  height: number
  borderRadius: string
}

function isUnderlineNodeChrome(nodeEl: Element): boolean {
  return nodeEl.querySelector(UNDERLINE_SELECTOR) != null
}

function paintedNodeShapeElement(nodeEl: Element): Element {
  return nodeEl.querySelector(NODE_SHAPE_SELECTOR) ?? nodeEl
}

export function expandRingBorderRadius(radius: string, padPx: number): string {
  const trimmed = radius.trim()
  if (!trimmed) return '0px'
  if (trimmed.includes('%')) return trimmed

  const parts = trimmed.split(/\s+/).filter(Boolean)
  if (parts.length === 0) return '0px'

  return parts
    .map((part) => {
      const value = Number.parseFloat(part)
      if (!Number.isFinite(value)) return part
      if (value <= 0) return '0px'
      if (value >= 999) return part
      return `${value + padPx}px`
    })
    .join(' ')
}

function boxFromRect(rect: DOMRectReadOnly, padPx: number, borderRadius: string): NodeImageRingBox {
  return {
    left: rect.left - padPx,
    top: rect.top - padPx,
    width: rect.width + padPx * 2,
    height: rect.height + padPx * 2,
    borderRadius,
  }
}

export function measureNodeImageRingBox(
  nodeEl: Element,
  padPx: number = NODE_IMAGE_RING_PAD_PX
): NodeImageRingBox | null {
  if (isUnderlineNodeChrome(nodeEl)) {
    const rect = nodeEl.getBoundingClientRect()
    if (rect.width < 1 || rect.height < 1) return null
    return boxFromRect(rect, padPx, NODE_IMAGE_RING_UNDERLINE_RADIUS)
  }

  const shapeEl = paintedNodeShapeElement(nodeEl)
  const rect = shapeEl.getBoundingClientRect()
  if (rect.width < 1 || rect.height < 1) return null
  const computedRadius = getComputedStyle(shapeEl).borderRadius
  const inlineRadius = shapeEl instanceof HTMLElement ? shapeEl.style.borderRadius : ''
  const radius = expandRingBorderRadius(computedRadius || inlineRadius, padPx)
  return boxFromRect(rect, padPx, radius)
}
