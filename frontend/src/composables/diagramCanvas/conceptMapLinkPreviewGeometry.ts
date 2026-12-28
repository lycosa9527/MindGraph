import { Position } from '@vue-flow/core'

export const TOPIC_NODE_WIDTH = 120
export const TOPIC_NODE_HEIGHT = 50
export const CONCEPT_NODE_WIDTH = 120
export const CONCEPT_NODE_HEIGHT = 50
export const LINKING_PHRASE_WIDTH = 80
export const LINKING_PHRASE_HEIGHT = 28
/** Mind map branch-move drop preview sizing (matches topic vs branch defaults). */
export const BRANCH_MOVE_NODE_WIDTH = 120
export const BRANCH_MOVE_NODE_HEIGHT = 50

export const PILL_HALF_WIDTH = 40
export const PILL_HALF_HEIGHT = 18

export function getConceptNodeCenter(node: {
  position?: { x: number; y: number }
  data?: { nodeType?: string }
  type?: string
}): { x: number; y: number } {
  const pos = node.position ?? { x: 0, y: 0 }
  const isLinking = node.type === 'linking_phrase' || node.data?.nodeType === 'linking_phrase'
  const isTopic = node.data?.nodeType === 'topic' || node.type === 'topic' || node.type === 'center'
  const w = isLinking ? LINKING_PHRASE_WIDTH : isTopic ? TOPIC_NODE_WIDTH : CONCEPT_NODE_WIDTH
  const h = isLinking ? LINKING_PHRASE_HEIGHT : isTopic ? TOPIC_NODE_HEIGHT : CONCEPT_NODE_HEIGHT
  return { x: pos.x + w / 2, y: pos.y + h / 2 }
}

export function getPositionsFromAngle(
  dx: number,
  dy: number
): {
  source: (typeof Position)[keyof typeof Position]
  target: (typeof Position)[keyof typeof Position]
} {
  const angle = Math.atan2(dy, dx)
  const deg = (angle * 180) / Math.PI
  if (deg >= -45 && deg < 45) return { source: Position.Right, target: Position.Left }
  if (deg >= 45 && deg < 135) return { source: Position.Bottom, target: Position.Top }
  if (deg >= 135 || deg < -135) return { source: Position.Left, target: Position.Right }
  return { source: Position.Top, target: Position.Bottom }
}

export function getEdgePoint(
  center: { x: number; y: number },
  targetPos: (typeof Position)[keyof typeof Position],
  halfWidth: number,
  halfHeight: number
): { x: number; y: number } {
  switch (targetPos) {
    case Position.Left:
      return { x: center.x - halfWidth, y: center.y }
    case Position.Right:
      return { x: center.x + halfWidth, y: center.y }
    case Position.Top:
      return { x: center.x, y: center.y - halfHeight }
    case Position.Bottom:
      return { x: center.x, y: center.y + halfHeight }
    default:
      return center
  }
}

export function getConceptNodeEdgePoint(
  node: {
    position?: { x: number; y: number }
    data?: { nodeType?: string }
    type?: string
  },
  targetPos: (typeof Position)[keyof typeof Position]
): { x: number; y: number } {
  const center = getConceptNodeCenter(node)
  const isLinking = node.type === 'linking_phrase' || node.data?.nodeType === 'linking_phrase'
  const isTopic = node.data?.nodeType === 'topic' || node.type === 'topic' || node.type === 'center'
  const halfW =
    (isLinking ? LINKING_PHRASE_WIDTH : isTopic ? TOPIC_NODE_WIDTH : CONCEPT_NODE_WIDTH) / 2
  const halfH =
    (isLinking ? LINKING_PHRASE_HEIGHT : isTopic ? TOPIC_NODE_HEIGHT : CONCEPT_NODE_HEIGHT) / 2
  return getEdgePoint(center, targetPos, halfW, halfH)
}

type ConceptLike = {
  position?: { x: number; y: number }
  data?: { nodeType?: string }
  type?: string
}

/**
 * New concept placed on canvas: anchor the new link at the relationship endpoint nearest
 * the new node (so the link is “from” that side of the proposition).
 */
export function pickAnchorNodeIdForRelationshipToNewConcept(
  newConceptNode: ConceptLike,
  endA: string,
  endB: string,
  getNode: (id: string) => ConceptLike | undefined
): string {
  const newCenter = getConceptNodeCenter(newConceptNode)
  const a = getNode(endA)
  const b = getNode(endB)
  if (!a?.position) return endB
  if (!b?.position) return endA
  const cA = getConceptNodeCenter(a)
  const cB = getConceptNodeCenter(b)
  const dA = (cA.x - newCenter.x) ** 2 + (cA.y - newCenter.y) ** 2
  const dB = (cB.x - newCenter.x) ** 2 + (cB.y - newCenter.y) ** 2
  return dA <= dB ? endA : endB
}

/**
 * Drop on an existing node: if it is one end of the relationship, use the other end;
 * otherwise use whichever endpoint is closer to the drop target.
 */
export function pickAnchorNodeIdForRelationshipToExistingNode(
  dropTargetNodeId: string,
  endA: string,
  endB: string,
  getNode: (id: string) => ConceptLike | undefined
): string {
  if (dropTargetNodeId === endA) return endB
  if (dropTargetNodeId === endB) return endA
  const t = getNode(dropTargetNodeId)
  const a = getNode(endA)
  const b = getNode(endB)
  if (!t?.position) return endA
  if (!a?.position) return endB
  if (!b?.position) return endA
  const cT = getConceptNodeCenter(t)
  const cA = getConceptNodeCenter(a)
  const cB = getConceptNodeCenter(b)
  const dA = (cA.x - cT.x) ** 2 + (cA.y - cT.y) ** 2
  const dB = (cB.x - cT.x) ** 2 + (cB.y - cT.y) ** 2
  return dA <= dB ? endA : endB
}
