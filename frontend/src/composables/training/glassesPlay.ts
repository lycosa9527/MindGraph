/**
 * The order nodes enter while a course slide opens.
 * A circle of bubbles is clockwise. A tree map follows its own columns.
 */
import type { DiagramNode } from '@/types'
import {
  TREE_DIMENSION_LABEL_ID,
  TREE_TOPIC_NODE_ID,
  treeMapColumnsOf,
} from '@/utils/treeMapIdentity'

export type ClockPoint = { id: string; x: number; y: number }

export type WindowPoint = { id: string; x: number; y: number }

export type ShownLink = { id: string; source: string; target: string }

/** Angle from the top of the circle, increasing clockwise on a screen. */
export function clockwiseFromTop(points: ClockPoint[], center: ClockPoint): string[] {
  const scored = points.map((point) => {
    const angle = Math.atan2(point.y - center.y, point.x - center.x)
    const fromTop = (angle + Math.PI / 2 + Math.PI * 2) % (Math.PI * 2)
    return { id: point.id, fromTop }
  })
  scored.sort((a, b) => a.fromTop - b.fromTop || a.id.localeCompare(b.id))
  return scored.map((row) => row.id)
}

export type DoubleBubbleRole = 'similarity' | 'leftDiff' | 'rightDiff'

/** Similarities first, then each difference row from the left topic to the right. */
export function doubleBubbleRevealOrder(
  nodes: { id: string; role: DoubleBubbleRole | null; index: number }[]
): { similarities: string[]; differences: string[] } {
  const byRow = (
    left: { id: string; role: DoubleBubbleRole | null; index: number },
    right: { id: string; role: DoubleBubbleRole | null; index: number }
  ) =>
    left.index - right.index ||
    sideRank(left.role) - sideRank(right.role) ||
    left.id.localeCompare(right.id)
  const similarities = nodes
    .filter((node) => node.role === 'similarity')
    .sort(byRow)
    .map((node) => node.id)
  const differences = nodes
    .filter((node) => node.role === 'leftDiff' || node.role === 'rightDiff')
    .sort(byRow)
    .map((node) => node.id)
  return { similarities, differences }
}

export interface TreeRevealGroup {
  categoryId: string
  memberIds: string[]
}

/** Topic and the classifying label, then each category with the members under it. */
export function treeMapRevealPlan(nodes: readonly DiagramNode[]): {
  opening: string[]
  groups: TreeRevealGroup[]
} {
  const opening: string[] = []
  for (const node of nodes) {
    if (!node.id) continue
    const opens =
      node.id === TREE_TOPIC_NODE_ID || node.id === TREE_DIMENSION_LABEL_ID || node.type === 'topic'
    if (opens && !opening.includes(node.id)) opening.push(node.id)
  }
  const groups = treeMapColumnsOf(nodes).flatMap((column) => {
    const categoryId = column.category.id
    if (!categoryId) return []
    return [
      {
        categoryId,
        memberIds: column.leaves.flatMap((leaf) => (leaf.id ? [leaf.id] : [])),
      },
    ]
  })
  return { opening, groups }
}

/**
 * Column order from where the bubbles sit in the window.
 * Null when the two topics are not apart, so the caller keeps the stored roles.
 */
export function doubleBubbleWindowOrder(
  topics: readonly WindowPoint[],
  bubbles: readonly WindowPoint[]
): { similarities: string[]; differences: string[] } | null {
  const placed = [...topics].sort((a, b) => a.x - b.x || a.y - b.y || a.id.localeCompare(b.id))
  if (placed.length < 2) return null
  const left = placed[0]
  const right = placed[placed.length - 1]
  if (!left || !right) return null
  const span = right.x - left.x
  if (span < 24) return null
  const innerLeft = left.x + span * 0.18
  const innerRight = right.x - span * 0.18
  const mid = (left.x + right.x) / 2
  const topicIds = new Set(placed.map((point) => point.id))
  const similarities: WindowPoint[] = []
  const leftDiffs: WindowPoint[] = []
  const rightDiffs: WindowPoint[] = []
  for (const bubble of bubbles) {
    if (topicIds.has(bubble.id)) continue
    if (bubble.x > innerLeft && bubble.x < innerRight) similarities.push(bubble)
    else if (bubble.x < mid) leftDiffs.push(bubble)
    else rightDiffs.push(bubble)
  }
  const byHeight = (a: WindowPoint, b: WindowPoint) => a.y - b.y || a.id.localeCompare(b.id)
  similarities.sort(byHeight)
  leftDiffs.sort(byHeight)
  rightDiffs.sort(byHeight)
  const differences: string[] = []
  const rows = Math.max(leftDiffs.length, rightDiffs.length)
  for (let index = 0; index < rows; index += 1) {
    const leftId = leftDiffs[index]?.id
    const rightId = rightDiffs[index]?.id
    if (leftId) differences.push(leftId)
    if (rightId) differences.push(rightId)
  }
  return {
    similarities: similarities.map((point) => point.id),
    differences,
  }
}

function sideRank(role: DoubleBubbleRole | null): number {
  if (role === 'leftDiff') return 0
  if (role === 'rightDiff') return 1
  return 2
}

/** Lines whose both ends are already on screen. */
export function linesBetweenShown(links: ShownLink[], shown: ReadonlySet<string>): string[] {
  return links
    .filter((link) => shown.has(link.source) && shown.has(link.target))
    .map((link) => link.id)
}
