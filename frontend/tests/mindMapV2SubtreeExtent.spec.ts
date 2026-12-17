import { describe, expect, it } from 'vitest'

import { mindMapAdaptiveSiblingGap } from '@/config/mindMapAdaptiveGaps'
import { mindMapConnectionAnchorY } from '@/config/mindMapGeometry'
import { recalculateMindMapV2ColumnPositions } from '@/stores/diagram/mindMapLayout'
import type { Connection, DiagramNode } from '@/types'
import { resolveMindMapSiblingSubtreeOverlaps } from '@/utils/mindMapSideStacking'
import type { NodeShape } from '@/utils/nodeShapeStyle'

function node(id: string, y: number, height: number, shape: NodeShape, x = 0): DiagramNode {
  return {
    id,
    text: id,
    type: id === 'topic' ? 'topic' : 'branch',
    position: { x, y },
    style: { nodeShape: shape },
    data: { estimatedHeight: height, estimatedWidth: 80 },
  }
}

function heightsOf(nodes: DiagramNode[]): Record<string, number> {
  return Object.fromEntries(nodes.map((n) => [n.id, n.data?.estimatedHeight as number]))
}

function at(nodes: DiagramNode[], id: string): DiagramNode {
  const found = nodes.find((n) => n.id === id)
  if (!found?.position) throw new Error(`expected positioned node ${id}`)
  return found
}

function anchor(nodes: DiagramNode[], id: string, heights: Record<string, number>): number {
  const n = at(nodes, id)
  return mindMapConnectionAnchorY(
    n.position?.y ?? 0,
    heights[id] ?? 0,
    n.style?.nodeShape ?? 'rounded'
  )
}

function layout(nodes: DiagramNode[], connections: Connection[], collapsed = new Set<string>()) {
  const heights = heightsOf(nodes)
  const { nodes: laidOut } = recalculateMindMapV2ColumnPositions(
    nodes,
    120,
    {},
    heights,
    connections,
    collapsed,
    'classic'
  )
  return { laidOut, heights }
}

const connections: Connection[] = [
  { id: 'c0', source: 'topic', target: 'branch-r-1-0' },
  { id: 'c1', source: 'branch-r-1-0', target: 'branch-r-2-0' },
  { id: 'c2', source: 'branch-r-1-0', target: 'branch-r-2-1' },
  { id: 'c3', source: 'branch-r-2-1', target: 'branch-r-3-0' },
]

describe('v2 restack reserves the extent each subtree really occupies', () => {
  it('keeps the fan centred when a tall sole underline child rises above its parent', () => {
    // A wrapped underline child (80) anchored on its 30px parent's mid sticks
    // ~50px above it, into the sibling above.
    const nodes = [
      node('topic', 0, 40, 'rectangle', 400),
      node('branch-r-1-0', 0, 40, 'rounded', 560),
      node('branch-r-2-0', 0, 30, 'rounded', 700),
      node('branch-r-2-1', 40, 30, 'rounded', 700),
      node('branch-r-3-0', 40, 80, 'underline', 820),
    ]
    const { laidOut, heights } = layout(nodes, connections)

    const upperBottom = (at(laidOut, 'branch-r-2-0').position?.y ?? 0) + 30
    const lowerTop = at(laidOut, 'branch-r-3-0').position?.y ?? 0
    expect(lowerTop - upperBottom).toBeCloseTo(mindMapAdaptiveSiblingGap('rounded', 'underline'), 5)

    const fanMid =
      (anchor(laidOut, 'branch-r-2-0', heights) + anchor(laidOut, 'branch-r-2-1', heights)) / 2
    expect(fanMid).toBeCloseTo(anchor(laidOut, 'branch-r-1-0', heights), 5)
  })

  it('sizes the gap from the shape on the subtree edge, not its last leaf', () => {
    // The underline leaf sits inside the oval parent's box, so the oval owns
    // the subtree's top edge and the box-to-box gap applies.
    const nodes = [
      node('topic', 0, 40, 'rectangle', 400),
      node('branch-r-1-0', 0, 40, 'rounded', 560),
      node('branch-r-2-0', 0, 34, 'oval', 700),
      node('branch-r-2-1', 40, 34, 'oval', 700),
      node('branch-r-3-0', 40, 14, 'underline', 820),
    ]
    const { laidOut, heights } = layout(nodes, connections)

    const gap =
      (at(laidOut, 'branch-r-2-1').position?.y ?? 0) -
      ((at(laidOut, 'branch-r-2-0').position?.y ?? 0) + 34)
    expect(gap).toBeCloseTo(mindMapAdaptiveSiblingGap('oval', 'oval'), 5)

    const fanMid =
      (anchor(laidOut, 'branch-r-2-0', heights) + anchor(laidOut, 'branch-r-2-1', heights)) / 2
    expect(fanMid).toBeCloseTo(anchor(laidOut, 'branch-r-1-0', heights), 5)
  })

  it('ignores stale positions of descendants hidden under a collapsed branch', () => {
    const nodes = [
      node('topic', 0, 40, 'rectangle', 400),
      node('branch-r-1-0', 0, 40, 'rounded', 560),
      node('branch-r-2-0', 0, 30, 'rounded', 700),
      node('branch-r-2-1', 40, 30, 'rounded', 700),
      node('branch-r-3-0', 40, 30, 'rounded', 820),
      // Hidden under collapsed branch-r-3-0, left far above the fan.
      node('branch-r-4-0', -400, 300, 'rounded', 940),
    ]
    const { laidOut, heights } = layout(
      nodes,
      [...connections, { id: 'c4', source: 'branch-r-3-0', target: 'branch-r-4-0' }],
      new Set(['branch-r-3-0'])
    )

    const gap =
      (at(laidOut, 'branch-r-2-1').position?.y ?? 0) -
      ((at(laidOut, 'branch-r-2-0').position?.y ?? 0) + 30)
    expect(gap).toBeCloseTo(mindMapAdaptiveSiblingGap('rounded', 'rounded'), 5)

    const fanMid =
      (anchor(laidOut, 'branch-r-2-0', heights) + anchor(laidOut, 'branch-r-2-1', heights)) / 2
    expect(fanMid).toBeCloseTo(anchor(laidOut, 'branch-r-1-0', heights), 5)
  })

  it('still separates a collapsed sibling from the sibling below it', () => {
    const nodes = [
      node('topic', 0, 40, 'rectangle', 400),
      node('branch-r-1-0', 0, 40, 'rounded', 560),
      node('branch-r-2-0', 0, 40, 'rounded', 700),
      node('branch-r-2-1', 20, 40, 'rounded', 700),
      node('branch-r-3-0', 20, 30, 'rounded', 820),
    ]
    const pushed = resolveMindMapSiblingSubtreeOverlaps(
      nodes,
      [
        { id: 'c0', source: 'topic', target: 'branch-r-1-0' },
        { id: 'c1', source: 'branch-r-1-0', target: 'branch-r-2-0' },
        { id: 'c2', source: 'branch-r-1-0', target: 'branch-r-2-1' },
        { id: 'c3', source: 'branch-r-2-0', target: 'branch-r-3-0' },
      ],
      heightsOf(nodes),
      new Set(['branch-r-2-0']),
      'classic'
    )
    expect(at(pushed, 'branch-r-2-1').position?.y).toBeCloseTo(
      40 + mindMapAdaptiveSiblingGap('rounded', 'rounded'),
      5
    )
  })
})
