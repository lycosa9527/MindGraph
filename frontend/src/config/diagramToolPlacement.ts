/**
 * Drag and fit sit just outside the diagram frame so they miss the nodes.
 * The frame already hugs the ink, so each diagram type only picks a side:
 * circle and bubble rings leave the bottom of their square open;
 * double bubble, flow, multi-flow, and bridge are sideways rows, so the
 * buttons go under the row; brace and tree draw a footer along the bottom,
 * so the buttons go above; mind maps grow away from the root, so the buttons
 * stay on the root side; concept maps are loose, so they use the top edge.
 * A side with no slide margin yields to the next open side.
 */
import type { TrainingBox } from '@/types/training'

type ToolSide = 'below' | 'above' | 'left' | 'right'

const SIDE_BY_TYPE: Record<string, ToolSide> = {
  circle_map: 'below',
  bubble_map: 'below',
  double_bubble_map: 'below',
  multi_flow_map: 'below',
  flow_map: 'below',
  bridge_map: 'below',
  brace_map: 'above',
  tree_map: 'above',
  mindmap: 'left',
  mind_map: 'left',
  concept_map: 'above',
}

const NEXT_SIDE: Record<ToolSide, readonly ToolSide[]> = {
  below: ['above', 'right', 'left'],
  above: ['below', 'right', 'left'],
  left: ['right', 'below', 'above'],
  right: ['left', 'below', 'above'],
}

const MIN_ROOM: Record<ToolSide, number> = {
  below: 7,
  above: 7,
  left: 16,
  right: 16,
}

const GAP = 0.8

function room(box: TrainingBox): Record<ToolSide, number> {
  return {
    left: box.x - box.w / 2,
    right: 100 - (box.x + box.w / 2),
    above: box.y - box.h / 2,
    below: 100 - (box.y + box.h / 2),
  }
}

function preferredSide(type: string | null | undefined, box: TrainingBox): ToolSide {
  const space = room(box)
  const first = SIDE_BY_TYPE[type ?? ''] ?? 'below'
  const order = [first, ...NEXT_SIDE[first]]
  const open = order.find((side) => space[side] >= MIN_ROOM[side])
  if (open) return open
  return order.reduce((best, side) => (space[side] > space[best] ? side : best))
}

export function diagramToolStyle(
  type: string | null | undefined,
  box: TrainingBox,
  reserveRight = 0
): Record<string, string> {
  const left = box.x - box.w / 2
  const top = box.y - box.h / 2
  const right = box.x + box.w / 2
  const bottom = box.y + box.h / 2
  const side = preferredSide(type, shiftedBox(box, reserveRight))
  if (side === 'below') {
    return {
      top: `${bottom + GAP}%`,
      right: `${100 - right + reserveRight}%`,
      left: 'auto',
      bottom: 'auto',
    }
  }
  if (side === 'above') {
    return {
      bottom: `${100 - top + GAP}%`,
      right: `${100 - right + reserveRight}%`,
      left: 'auto',
      top: 'auto',
    }
  }
  if (side === 'left') {
    return { right: `${100 - left + GAP}%`, bottom: `${100 - bottom}%`, left: 'auto', top: 'auto' }
  }
  return {
    left: `${right + GAP}%`,
    bottom: `${100 - bottom}%`,
    right: 'auto',
    top: 'auto',
  }
}

function shiftedBox(box: TrainingBox, reserveRight: number): TrainingBox {
  if (!(reserveRight > 0)) return box
  const rightEdge = Math.min(box.x + box.w / 2, 100 - reserveRight)
  const leftEdge = box.x - box.w / 2
  const w = Math.max(1, rightEdge - leftEdge)
  return { ...box, x: leftEdge + w / 2, w }
}
