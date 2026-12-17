/**
 * Live audit: load mind-map specs exported from Postgres, switch all five
 * 导图样式, and verify pairwise adaptive gap math + no overlaps.
 *
 * Fixtures: PG_MINDMAP_STYLE_DIR or ../tmp_pg_mindmaps/*.json
 * Skips when fixtures are absent.
 */
import { describe, expect, it } from 'vitest'

import {
  DEFAULT_MINDMAP_BRANCH_GAP,
  MINDMAP_UNDERLINE_SIBLING_GAP,
} from '@/composables/diagrams/layoutConfig'
import { mindMapAdaptiveBranchGap, mindMapAdaptiveSiblingGap } from '@/config/mindMapAdaptiveGaps'
import { MIND_MAP_DIAGRAM_STYLES, type MindMapDiagramStyleId } from '@/config/mindMapDiagramStyles'
import { recalculateMindMapV2ColumnPositions } from '@/stores/diagram/mindMapLayout'
import type { Connection, DiagramNode } from '@/types'
import { isMindMapL1, mindMapNodeSide } from '@/utils/mindMapLocation'
import { must } from '@/utils/must'
import type { NodeShape } from '@/utils/nodeShapeStyle'

import {
  loadMindMapFixture,
  loadStyledFromSpec,
  mindMapStyleFiles,
} from './helpers/pgMindMapFixtures'

const STYLES = MIND_MAP_DIAGRAM_STYLES.map((s) => s.id) as MindMapDiagramStyleId[]

function nodeHeight(n: DiagramNode): number {
  const h = n.data?.estimatedHeight
  return typeof h === 'number' && h > 0 ? h : 34
}

function nodeShapeOf(n: DiagramNode): NodeShape {
  return (n.style?.nodeShape as NodeShape | undefined) ?? 'rounded'
}

function sideSpan(nodes: DiagramNode[], side: 'l' | 'r'): number {
  const wanted = side === 'l' ? 'left' : 'right'
  let minY = Infinity
  let maxY = -Infinity
  for (const n of nodes) {
    if (!n.position || mindMapNodeSide(n.id, { nodes }) !== wanted) continue
    minY = Math.min(minY, n.position.y)
    maxY = Math.max(maxY, n.position.y + nodeHeight(n))
  }
  if (!Number.isFinite(minY)) return 0
  return maxY - minY
}

function totalSideSpan(nodes: DiagramNode[]): number {
  return sideSpan(nodes, 'r') + sideSpan(nodes, 'l')
}

function buildChildrenMap(connections: Connection[]): Map<string, string[]> {
  const childrenByParent = new Map<string, string[]>()
  for (const c of connections) {
    const list = childrenByParent.get(c.source) ?? []
    list.push(c.target)
    childrenByParent.set(c.source, list)
  }
  return childrenByParent
}

function subtreeBounds(
  rootId: string,
  byId: Map<string, DiagramNode>,
  childrenByParent: Map<string, string[]>
): { top: number; bottom: number } | null {
  const root = byId.get(rootId)
  if (!root?.position) return null
  let top = root.position.y
  let bottom = root.position.y + nodeHeight(root)
  const stack = [...(childrenByParent.get(rootId) ?? [])]
  while (stack.length) {
    const id = must(stack.pop())
    const n = byId.get(id)
    if (!n?.position) continue
    top = Math.min(top, n.position.y)
    bottom = Math.max(bottom, n.position.y + nodeHeight(n))
    for (const kid of childrenByParent.get(id) ?? []) stack.push(kid)
  }
  return { top, bottom }
}

function firstLeafId(rootId: string, childrenByParent: Map<string, string[]>): string {
  let cur = rootId
  for (;;) {
    const kids = childrenByParent.get(cur)
    if (!kids?.length) return cur
    cur = must(kids[0])
  }
}

function lastLeafId(rootId: string, childrenByParent: Map<string, string[]>): string {
  let cur = rootId
  for (;;) {
    const kids = childrenByParent.get(cur)
    if (!kids?.length) return cur
    cur = must(kids[kids.length - 1])
  }
}

/**
 * Same-side sibling columns only:
 * - L2+ under a parent → adaptive sibling gap between consecutive subtree AABBs
 * - L1 under topic (left/right separately) → adaptive branch gap
 * Gap uses last-leaf / first-leaf shapes (matches layout packer).
 */
function assertSiblingGapMath(
  nodes: DiagramNode[],
  connections: Connection[],
  label: string
): { pairsChecked: number } {
  const byId = new Map(nodes.map((n) => [n.id, n]))
  const childrenByParent = buildChildrenMap(connections)

  const columns: { kids: string[]; mode: 'sibling' | 'branch'; name: string }[] = []
  const topicKids = childrenByParent.get('topic') ?? []
  columns.push({
    kids: topicKids.filter((id) => mindMapNodeSide(id, { nodes, connections }) === 'left'),
    mode: 'branch',
    name: 'L1-left',
  })
  columns.push({
    kids: topicKids.filter((id) => mindMapNodeSide(id, { nodes, connections }) === 'right'),
    mode: 'branch',
    name: 'L1-right',
  })
  for (const [parentId, kids] of childrenByParent) {
    if (parentId === 'topic' || kids.length < 2) continue
    columns.push({ kids: [...kids], mode: 'sibling', name: parentId })
  }

  let pairsChecked = 0
  for (const col of columns) {
    if (col.kids.length < 2) continue
    // Connection / list order is sibling SoT (matches layout packer).
    const ordered = col.kids
    for (let i = 1; i < ordered.length; i++) {
      const upperId = must(ordered[i - 1])
      const lowerId = must(ordered[i])
      const upperB = subtreeBounds(upperId, byId, childrenByParent)
      const lowerB = subtreeBounds(lowerId, byId, childrenByParent)
      if (!upperB || !lowerB) continue
      const gap = lowerB.top - upperB.bottom
      const upperLeaf = must(byId.get(lastLeafId(upperId, childrenByParent)))
      const lowerLeaf = must(byId.get(firstLeafId(lowerId, childrenByParent)))
      const expected =
        col.mode === 'branch'
          ? mindMapAdaptiveBranchGap(nodeShapeOf(upperLeaf), nodeShapeOf(lowerLeaf))
          : mindMapAdaptiveSiblingGap(nodeShapeOf(upperLeaf), nodeShapeOf(lowerLeaf))
      expect(
        gap,
        `${label}/${col.name}: ${upperId}→${lowerId} gap ${gap} vs ${expected} ` +
          `(${nodeShapeOf(upperLeaf)}/${nodeShapeOf(lowerLeaf)}, ${col.mode})`
      ).toBeCloseTo(expected, 0)
      expect(gap, `${label}/${col.name}: overlap ${upperId}/${lowerId}`).toBeGreaterThanOrEqual(
        -0.5
      )
      pairsChecked += 1
    }
  }
  return { pairsChecked }
}

function heightsFromNodes(nodes: DiagramNode[]): Record<string, number> {
  const out: Record<string, number> = {}
  for (const n of nodes) {
    const h = n.data?.estimatedHeight
    if (typeof h === 'number' && h > 0) out[n.id] = h
  }
  return out
}

describe('PG mind-map adaptive layout audit', () => {
  for (const file of mindMapStyleFiles) {
    it(`${file}: all 5 styles — sibling gap math + underline tighter than formal`, () => {
      const spec = loadMindMapFixture(file)
      const spans: Partial<Record<MindMapDiagramStyleId, number>> = {}
      let totalPairs = 0

      for (const style of STYLES) {
        const loaded = loadStyledFromSpec(spec, style)
        expect(loaded.nodes.length, `${file}/${style} nodes`).toBeGreaterThan(1)
        const { pairsChecked } = assertSiblingGapMath(
          loaded.nodes,
          loaded.connections,
          `${file}/${style}`
        )
        totalPairs += pairsChecked
        spans[style] = totalSideSpan(loaded.nodes)
      }

      console.log(`[audit] ${file} side spans`, spans, `siblingPairs=${totalPairs}`)
      expect(totalPairs, `${file}: expected sibling pairs`).toBeGreaterThan(0)
      expect(must(spans.underline)).toBeLessThan(must(spans.formal))
      // Box-heavy formal should not beat mixed/underline compactness.
      expect(must(spans.classic)).toBeLessThanOrEqual(must(spans.formal))
      expect(must(spans.bubble)).toBeLessThanOrEqual(must(spans.formal))
    })
  }

  it.runIf(mindMapStyleFiles.includes('xiaomi.json'))(
    'xiaomi.json: y-correct from spacious pinned Y compacts underline fans',
    () => {
      const spec = loadMindMapFixture('xiaomi.json')
      const nodes = (spec.nodes as DiagramNode[]).map((n) => ({ ...n }))
      const connections = (spec.connections as Connection[]) ?? []
      expect(nodes.length).toBeGreaterThan(10)

      for (const n of nodes) {
        if (n.position && n.id !== 'topic') {
          n.position = { ...n.position, y: n.position.y * 1.35 }
        }
        n.style = { ...(n.style || {}), nodeShape: 'underline' }
      }

      const heights = heightsFromNodes(nodes)
      const beforeRight = sideSpan(nodes, 'r')

      const { nodes: laidOut } = recalculateMindMapV2ColumnPositions(
        nodes,
        null,
        {},
        heights,
        connections,
        new Set(),
        'underline'
      )

      const afterRight = sideSpan(laidOut, 'r')
      console.log('[audit] xiaomi compact', { beforeRight, afterRight })
      expect(afterRight).toBeLessThan(beforeRight)
      expect(afterRight).toBeLessThan(beforeRight * 0.95)

      assertSiblingGapMath(laidOut, connections, 'xiaomi/compact-underline')

      const l1 = laidOut
        .filter(
          (n) =>
            isMindMapL1(n.id, connections) && mindMapNodeSide(n.id, { nodes: laidOut }) === 'right'
        )
        .sort((a, b) => (a.position?.y ?? 0) - (b.position?.y ?? 0))[0]
      expect(l1).toBeDefined()
      const kids = laidOut
        .filter((n) => connections.some((c) => c.source === must(l1).id && c.target === n.id))
        .sort((a, b) => (a.position?.y ?? 0) - (b.position?.y ?? 0))
      if (kids.length >= 2) {
        const gap =
          must(must(kids[1]).position).y -
          (must(must(kids[0]).position).y + (heights[must(kids[0]).id] ?? 34))
        expect(gap).toBeGreaterThanOrEqual(MINDMAP_UNDERLINE_SIBLING_GAP - 1)
        expect(gap).toBeLessThan(DEFAULT_MINDMAP_BRANCH_GAP)
      }
    }
  )
})
