/**
 * Drop-slot hit testing for hierarchical branch moves.
 *
 * The finger pad is large (about 72 screen px) so a pointer still counts when
 * it is near a node. Underline children sit about 6px apart, so that pad
 * covers the next sibling. Ownership is the node body first: a point on a
 * child is that child's slot, and the pad only fills empty space (the gap
 * above or below, or the space beside a branch).
 */

export type BranchDropSlotType = 'before' | 'after' | 'child'

export interface BranchDropSlot {
  type: BranchDropSlotType
  nodeId: string
}

export interface BranchDropHitBox {
  id: string
  x: number
  y: number
  w: number
  h: number
  axis: 'vertical' | 'horizontal'
}

/** Share of a tall node reserved for the insertion line on each edge. */
const EDGE_RATIO = 0.28
/**
 * Short children (underline rows) keep at least this much of the body as the
 * dashed-box "nest under this node" slot. Taller branch boxes still use
 * EDGE_RATIO, because 28% edges already leave a wider center.
 */
const MIN_CHILD_SPAN = 18

function edgeBand(span: number): number {
  const byRatio = span * EDGE_RATIO
  const roomForChild = (span - MIN_CHILD_SPAN) / 2
  if (roomForChild <= 0) return 0
  return Math.min(byRatio, roomForChild)
}

function containsPoint(box: BranchDropHitBox, x: number, y: number): boolean {
  return x >= box.x && x <= box.x + box.w && y >= box.y && y <= box.y + box.h
}

function containsPadded(box: BranchDropHitBox, x: number, y: number, pad: number): boolean {
  return (
    x >= box.x - pad && x <= box.x + box.w + pad && y >= box.y - pad && y <= box.y + box.h + pad
  )
}

function axisOverflow(value: number, start: number, span: number): number {
  if (value < start) return start - value
  const end = start + span
  if (value > end) return value - end
  return 0
}

/** Distance from the point to the rectangle. Zero when the point is inside. */
function distanceToBox(box: BranchDropHitBox, x: number, y: number): number {
  return Math.hypot(axisOverflow(x, box.x, box.w), axisOverflow(y, box.y, box.h))
}

function classifyOnBox(box: BranchDropHitBox, x: number, y: number): BranchDropSlotType {
  if (box.axis === 'horizontal') {
    const rel = x - box.x
    const edge = edgeBand(box.w)
    if (rel < edge) return 'before'
    if (rel > box.w - edge) return 'after'
    return 'child'
  }
  const rel = y - box.y
  const edge = edgeBand(box.h)
  if (rel < edge) return 'before'
  if (rel > box.h - edge) return 'after'
  return 'child'
}

function smallerBox(candidate: BranchDropHitBox, current: BranchDropHitBox): boolean {
  return candidate.w * candidate.h < current.w * current.h
}

/**
 * Resolve the drop slot under a flow-space pointer.
 * Body hits win over the pad. Among body hits, the smallest node wins.
 * In empty space, the nearest padded node wins.
 */
export function resolveBranchDropHit(
  boxes: readonly BranchDropHitBox[],
  x: number,
  y: number,
  pad: number
): BranchDropSlot | null {
  let body: BranchDropHitBox | null = null
  for (const box of boxes) {
    if (!containsPoint(box, x, y)) continue
    if (!body || smallerBox(box, body)) body = box
  }
  if (body) return { type: classifyOnBox(body, x, y), nodeId: body.id }

  let near: BranchDropHitBox | null = null
  let nearDist = Infinity
  for (const box of boxes) {
    if (!containsPadded(box, x, y, pad)) continue
    const dist = distanceToBox(box, x, y)
    const closer = dist < nearDist - 0.01
    const tiedAndSmaller =
      near !== null && Math.abs(dist - nearDist) <= 0.01 && smallerBox(box, near)
    if (!near || closer || tiedAndSmaller) {
      near = box
      nearDist = dist
    }
  }
  if (!near) return null
  return { type: classifyOnBox(near, x, y), nodeId: near.id }
}
