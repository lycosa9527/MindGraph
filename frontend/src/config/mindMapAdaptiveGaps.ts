/**
 * v2 mind-map vertical gaps from adjacent node shapes.
 * Legacy canvas keeps fixed MINDMAP_SIBLING_GAP / DEFAULT_MINDMAP_BRANCH_GAP.
 */
import {
  mindMapLayoutBranchGap,
  mindMapLayoutSiblingGap,
  readMindMapLayoutForMeasure,
} from '@/config/mindMapLayoutOverrides'
import type { NodeShape } from '@/utils/nodeShapeStyle'

export function isMindMapBoxShape(shape: NodeShape): boolean {
  return shape !== 'underline'
}

/** Edge-to-edge gap between consecutive siblings under the same parent. */
export function mindMapAdaptiveSiblingGap(upperShape: NodeShape, lowerShape: NodeShape): number {
  return mindMapLayoutSiblingGap(upperShape, lowerShape)
}

/** Edge-to-edge gap between adjacent L1 fans (or top-level packs). */
export function mindMapAdaptiveBranchGap(upperShape: NodeShape, lowerShape: NodeShape): number {
  return mindMapLayoutBranchGap(upperShape, lowerShape)
}

/** Sum of pairwise gaps between consecutive shapes (length shapes-1). */
export function sumMindMapPairGaps(
  shapes: readonly NodeShape[],
  gapForPair: (upper: NodeShape, lower: NodeShape) => number
): number {
  if (shapes.length < 2) return 0
  let total = 0
  for (let i = 0; i < shapes.length - 1; i++) {
    const upper = shapes[i]
    const lower = shapes[i + 1]
    if (upper == null || lower == null) continue
    total += gapForPair(upper, lower)
  }
  return total
}

/**
 * Normalize pack gap input: a scalar applies between every adjacent span;
 * an array must be length spans-1 (pad/truncate with box branch default).
 */
export function normalizeMindMapPackGaps(
  spanCount: number,
  crossBranchGap: number | readonly number[],
  fallback = readMindMapLayoutForMeasure().branchGap
): number[] {
  if (spanCount <= 1) return []
  const needed = spanCount - 1
  if (typeof crossBranchGap === 'number') {
    return Array.from({ length: needed }, () => crossBranchGap)
  }
  const out: number[] = []
  for (let i = 0; i < needed; i++) {
    const g = crossBranchGap[i]
    out.push(typeof g === 'number' && Number.isFinite(g) ? g : fallback)
  }
  return out
}
